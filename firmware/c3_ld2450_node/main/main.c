/*
 * RuView LD2450 node - ESP32-C3 SuperMini
 *
 *   HLK-LD2450 (UART1, 256000 8N1)  ->  async parser  ->  RuView packets
 *                                                        |-> USB CDC (always)
 *                                                        `-> UDP :5005 (optional Wi-Fi)
 *
 * Packet types are the upstream RuView ones (see rv_packet.h): 0xC5110002
 * vitals, 0xC5110004 fused vitals (mmWave fields), 0xC5110003 ADR-069 feature
 * vector. No project-specific wire format exists.
 *
 * Concurrency: UART events (ISR -> ring buffer -> event queue) -> parser task ->
 * frame queue -> publisher task. The publisher never blocks on the UART, and the
 * UART task never touches USB, so a slow host cannot stall capture.
 *
 * Wiring (same as the old pass-through bridge):
 *   5V  <-> 5V      (LD2450 draws >200 mA: use VBUS 5V, never 3V3)
 *   GND <-> GND
 *   GPIO1 (C3 RX) <-> LD2450 TX
 *   GPIO0 (C3 TX) <-> LD2450 RX
 *   GPIO8 = onboard blue LED (active low, standard board)
 */

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "driver/uart.h"
#include "driver/usb_serial_jtag.h"
#include "esp_err.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs_flash.h"

#include "ld2450.h"
#include "rv_cfg.h"
#include "rv_led.h"
#include "rv_packet.h"
#include "rv_wifi.h"

static const char *TAG = "rv2450";

#define LD_UART          UART_NUM_1
#define LD_BAUD          256000
#define LD_TX_GPIO       CONFIG_RV_UART_TX_GPIO
#define LD_RX_GPIO       CONFIG_RV_UART_RX_GPIO
#define UART_RING_BYTES  4096
#define UART_EVT_QUEUE   32
#define FRAME_QUEUE_LEN  16
#define USB_TX_TIMEOUT   pdMS_TO_TICKS(20)
#define NO_DATA_MS       2000u

static rv_cfg_t        s_cfg;
static ld2450_parser_t s_parser;
static QueueHandle_t   s_uart_events;
static QueueHandle_t   s_frames;

static volatile uint32_t s_frames_rx;
static volatile uint32_t s_frames_dropped;
static volatile uint32_t s_last_frame_ms;
static volatile uint8_t  s_last_targets;
static volatile uint32_t s_error_until_ms;
static volatile uint32_t s_usb_drops;
static volatile bool     s_rx_overflow;

static inline uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static void txs(const void *buf, size_t len)
{
    const int w = usb_serial_jtag_write_bytes(buf, len, USB_TX_TIMEOUT);
    if (w != (int)len) {
        s_usb_drops++;
    }
}

static void reply(const char *fmt, ...)
{
    char line[160];
    va_list ap;

    va_start(ap, fmt);
    const int n = vsnprintf(line, sizeof(line) - 2, fmt, ap);
    va_end(ap);

    if (n <= 0) {
        return;
    }
    const size_t len = (size_t)((n < (int)sizeof(line) - 2) ? n : (int)sizeof(line) - 2);
    line[len] = '\n';
    txs(line, len + 1);
}

/* ------------------------------------------------------------------ UART -- */

static void on_frame(const ld2450_frame_t *f, void *ctx)
{
    (void)ctx;

    if (xQueueSend(s_frames, f, 0) != pdTRUE) {
        s_frames_dropped++;
    }
    s_frames_rx++;
    s_last_frame_ms = (uint32_t)f->ts_ms;
    s_last_targets = f->n_targets;
}

static void uart_rx_task(void *arg)
{
    (void)arg;

    uart_event_t ev;
    static uint8_t buf[1024];

    esp_task_wdt_add(NULL);

    for (;;) {
        if (xQueueReceive(s_uart_events, &ev, pdMS_TO_TICKS(1000)) == pdTRUE) {
            switch (ev.type) {
            case UART_DATA: {
                size_t left = ev.size;
                while (left > 0) {
                    const size_t chunk = left > sizeof(buf) ? sizeof(buf) : left;
                    const int n = uart_read_bytes(LD_UART, buf, chunk, pdMS_TO_TICKS(50));
                    if (n <= 0) {
                        break;
                    }
                    ld2450_parser_feed(&s_parser, buf, (size_t)n, now_ms(), on_frame, NULL);
                    left -= (size_t)n;
                }
                break;
            }
            case UART_FIFO_OVF:
            case UART_BUFFER_FULL:
                s_rx_overflow = true;
                s_error_until_ms = now_ms() + 5000u;
                uart_flush_input(LD_UART);
                xQueueReset(s_uart_events);
                break;
            case UART_PARITY_ERR:
            case UART_FRAME_ERR:
                s_parser.frames_bad++;
                break;
            default:
                break;
            }
            esp_task_wdt_reset();
        }
    }
}

/* ------------------------------------------------------------- publisher -- */

static void update_led(uint32_t now)
{
    if ((int32_t)(s_error_until_ms - now) > 0) {
        rv_led_set(RV_LED_ERROR);
        return;
    }
    if (s_frames_rx == 0 || (now - s_last_frame_ms) > NO_DATA_MS) {
        rv_led_set(RV_LED_NO_DATA);
        return;
    }
    rv_led_set(s_last_targets == 0 ? RV_LED_IDLE
               : s_last_targets == 1 ? RV_LED_TRACK_1
                                     : RV_LED_TRACK_MULTI);
}

static void publisher_task(void *arg)
{
    (void)arg;

    ld2450_frame_t f;
    uint8_t pkt[RV_FUSED_LEN];
    uint16_t feature_seq = 0;
    uint32_t last_vitals = 0;
    bool overflow_reported = false;

    esp_task_wdt_add(NULL);

    for (;;) {
        uint32_t now = now_ms();

        if (xQueueReceive(s_frames, &f, pdMS_TO_TICKS(100)) == pdTRUE) {
            const int64_t ts_us = esp_timer_get_time();
            const bool wifi_up = rv_wifi_ready();
            rv_summary_t summary;

            /* Summarise once per frame; all three builders reuse the result. */
            rv_summarize(&f, &summary);

            size_t n = rv_build_features(pkt, s_cfg.node_id, &f, &summary,
                                         feature_seq++, ts_us);
            txs(pkt, n);
            if (wifi_up) {
                rv_udp_send(pkt, n);
            }

            if ((uint32_t)(now - last_vitals) >= (uint32_t)CONFIG_RV_VITALS_PERIOD_MS) {
                n = rv_build_vitals(pkt, s_cfg.node_id, &f, &summary);
                txs(pkt, n);
                if (wifi_up) {
                    rv_udp_send(pkt, n);
                }

                n = rv_build_fused(pkt, s_cfg.node_id, &f, &summary);
                txs(pkt, n);
                if (wifi_up) {
                    rv_udp_send(pkt, n);
                }
                last_vitals = now;
            }

            if (s_rx_overflow && !overflow_reported) {
                overflow_reported = true;
                s_error_until_ms = now + 5000u;
            }
        }

        update_led(now_ms());
        esp_task_wdt_reset();
    }
}

/* --------------------------------------------------------------- command -- */

static char *arg_after(char *line, const char *prefix)
{
    const size_t plen = strlen(prefix);
    if (strncmp(line, prefix, plen) != 0) {
        return NULL;
    }
    char *p = line + plen;
    while (*p == ' ') {
        p++;
    }
    return p;
}

static void copy_field(char *dst, size_t dst_len, const char *src)
{
    if (!src || !src[0]) {
        reply("# empty value, ignored");
        return;
    }
    strncpy(dst, src, dst_len - 1);
    dst[dst_len - 1] = '\0';
}

static void handle_line(char *line)
{
    while (*line == ' ' || *line == '\t') {
        line++;
    }
    size_t len = strlen(line);
    while (len > 0 && (line[len - 1] == '\r' || line[len - 1] == ' ')) {
        line[--len] = '\0';
    }
    if (len == 0) {
        return;
    }

    if (!strcmp(line, "help")) {
        reply("# commands: stats | cfg show | cfg set ssid <v> | cfg set pass <v>");
        reply("#           cfg set ip <v> | cfg set port <n> | cfg set node <n>");
        reply("#           cfg set mode dhcp|static | cfg set staticip <v>");
        reply("#           cfg set netmask <v> | cfg set gw <v> | cfg set dns <v>");
        reply("#           cfg wifi on|off | cfg save | cfg reset | reboot");
        return;
    }
    if (!strcmp(line, "stats")) {
        reply("# frames=%lu dropped=%lu resync=%lu bad=%lu usb_drops=%lu wifi=%d ovf=%d",
              (unsigned long)s_frames_rx, (unsigned long)s_frames_dropped,
              (unsigned long)s_parser.resyncs, (unsigned long)s_parser.frames_bad,
              (unsigned long)s_usb_drops, rv_wifi_ready() ? 1 : 0,
              s_rx_overflow ? 1 : 0);
        return;
    }
    if (!strcmp(line, "reboot")) {
        reply("# rebooting");
        vTaskDelay(pdMS_TO_TICKS(100));
        esp_restart();
        return;
    }
    if (!strcmp(line, "cfg show")) {
        reply("# node=%u ssid=%s ip=%s port=%u wifi=%d",
              s_cfg.node_id, s_cfg.ssid, s_cfg.target_ip, s_cfg.target_port,
              s_cfg.wifi_enable ? 1 : 0);
        reply("# net=%s static=%s mask=%s gw=%s dns=%s",
              s_cfg.static_ip[0] ? "static" : "dhcp", s_cfg.static_ip,
              s_cfg.netmask, s_cfg.gateway, s_cfg.dns);
        return;
    }

    char *v;
    if ((v = arg_after(line, "cfg set ssid")) != NULL) {
        copy_field(s_cfg.ssid, sizeof(s_cfg.ssid), v);
        reply("# ssid=%s (not saved)", s_cfg.ssid);
        return;
    }
    if ((v = arg_after(line, "cfg set pass")) != NULL) {
        copy_field(s_cfg.password, sizeof(s_cfg.password), v);
        reply("# password updated (not saved)");
        return;
    }
    if ((v = arg_after(line, "cfg set ip")) != NULL) {
        copy_field(s_cfg.target_ip, sizeof(s_cfg.target_ip), v);
        reply("# target_ip=%s (not saved)", s_cfg.target_ip);
        return;
    }
    if ((v = arg_after(line, "cfg set port")) != NULL) {
        const int port = atoi(v);
        if (port < 1024 || port > 65535) {
            reply("# port out of range");
            return;
        }
        s_cfg.target_port = (uint16_t)port;
        reply("# target_port=%u (not saved)", s_cfg.target_port);
        return;
    }
    if ((v = arg_after(line, "cfg set node")) != NULL) {
        const int node = atoi(v);
        if (node < 0 || node > 255) {
            reply("# node out of range");
            return;
        }
        s_cfg.node_id = (uint8_t)node;
        reply("# node_id=%u (not saved)", s_cfg.node_id);
        return;
    }
    if ((v = arg_after(line, "cfg set mode")) != NULL) {
        if (!strcmp(v, "dhcp")) {
            s_cfg.static_ip[0] = '\0';
            reply("# net=dhcp (not saved)");
        } else if (!strcmp(v, "static")) {
            reply("# net=static: set staticip/netmask/gw, then save");
        } else {
            reply("# use: cfg set mode dhcp|static");
        }
        return;
    }
    if ((v = arg_after(line, "cfg set staticip")) != NULL) {
        copy_field(s_cfg.static_ip, sizeof(s_cfg.static_ip), v);
        reply("# static_ip=%s (not saved)", s_cfg.static_ip);
        return;
    }
    if ((v = arg_after(line, "cfg set netmask")) != NULL) {
        copy_field(s_cfg.netmask, sizeof(s_cfg.netmask), v);
        reply("# netmask=%s (not saved)", s_cfg.netmask);
        return;
    }
    if ((v = arg_after(line, "cfg set gw")) != NULL) {
        copy_field(s_cfg.gateway, sizeof(s_cfg.gateway), v);
        reply("# gateway=%s (not saved)", s_cfg.gateway);
        return;
    }
    if ((v = arg_after(line, "cfg set dns")) != NULL) {
        copy_field(s_cfg.dns, sizeof(s_cfg.dns), v);
        reply("# dns=%s (not saved)", s_cfg.dns);
        return;
    }
    if ((v = arg_after(line, "cfg wifi")) != NULL) {
        if (!strcmp(v, "on")) {
            s_cfg.wifi_enable = true;
            reply("# wifi enabled (not saved, reboot to apply)");
        } else if (!strcmp(v, "off")) {
            s_cfg.wifi_enable = false;
            reply("# wifi disabled (not saved)");
        } else {
            reply("# use: cfg wifi on|off");
        }
        return;
    }
    if (!strcmp(line, "cfg save")) {
        reply(rv_cfg_save(&s_cfg) == ESP_OK ? "# saved" : "# save failed");
        return;
    }
    if (!strcmp(line, "cfg reset")) {
        rv_cfg_reset();
        rv_cfg_load(&s_cfg);
        reply("# config reset to defaults (not saved)");
        return;
    }

    reply("# unknown command: %s", line);
}

static void cmd_task(void *arg)
{
    (void)arg;

    static char line[160];
    size_t len = 0;
    uint8_t buf[64];

    for (;;) {
        const int n = usb_serial_jtag_read_bytes(buf, sizeof(buf), pdMS_TO_TICKS(200));
        for (int i = 0; i < n; i++) {
            const char c = (char)buf[i];
            if (c == '\n' || c == '\r') {
                line[len] = '\0';
                if (len > 0) {
                    handle_line(line);
                }
                len = 0;
            } else if (len < sizeof(line) - 1) {
                line[len++] = c;
            } else {
                len = 0;   /* overlong line: drop it */
            }
        }
    }
}

/* ------------------------------------------------------------------ init -- */

static void uart_init(void)
{
    uart_config_t cfg = {
        .baud_rate = LD_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };

    ESP_ERROR_CHECK(uart_driver_install(LD_UART, UART_RING_BYTES, 0,
                                        UART_EVT_QUEUE, &s_uart_events, 0));
    ESP_ERROR_CHECK(uart_param_config(LD_UART, &cfg));
    ESP_ERROR_CHECK(uart_set_pin(LD_UART, LD_TX_GPIO, LD_RX_GPIO,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));
    ESP_ERROR_CHECK(uart_flush_input(LD_UART));
}

static void usb_init(void)
{
    usb_serial_jtag_driver_config_t cfg = {
        .tx_buffer_size = 4096,
        .rx_buffer_size = 1024,
    };
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&cfg));
}

void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    rv_cfg_load(&s_cfg);
    ld2450_parser_reset(&s_parser);

    rv_led_start(CONFIG_RV_LED_GPIO, CONFIG_RV_LED_ACTIVE_LOW != 0);

    uart_init();
    usb_init();

    s_frames = xQueueCreate(FRAME_QUEUE_LEN, sizeof(ld2450_frame_t));
    if (!s_frames) {
        ESP_LOGE(TAG, "no frame queue");
        abort();
    }

    xTaskCreate(uart_rx_task, "ld_uart", 4096, NULL, 12, NULL);
    xTaskCreate(publisher_task, "rv_pub", 4096, NULL, 9, NULL);
    xTaskCreate(cmd_task, "rv_cmd", 4096, NULL, 3, NULL);

    if (s_cfg.wifi_enable) {
        rv_wifi_start(&s_cfg);
    }

    ESP_LOGI(TAG, "LD2450 node up: node=%u uart=%d wifi=%d",
             s_cfg.node_id, LD_BAUD, s_cfg.wifi_enable ? 1 : 0);

    reply("# rv-ld2450 node=%u baud=%d wifi=%d", s_cfg.node_id, LD_BAUD,
          s_cfg.wifi_enable ? 1 : 0);
}
