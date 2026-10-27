#include "rv_wifi.h"

#include <string.h>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"
#include "lwip/inet.h"
#include "lwip/sockets.h"

static const char *TAG = "rv_wifi";

#define BIT_GOT_IP   BIT0
#define BIT_DISC     BIT1

static EventGroupHandle_t s_events;
static volatile bool s_ready;
static int s_sock = -1;
static struct sockaddr_in s_dst;
static rv_cfg_t s_cfg;

static void on_wifi_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    (void)base;
    (void)data;

    switch (id) {
    case WIFI_EVENT_STA_START:
        esp_wifi_connect();
        break;
    case WIFI_EVENT_STA_DISCONNECTED:
        s_ready = false;
        ESP_LOGW(TAG, "disconnected, reconnecting");
        xEventGroupSetBits(s_events, BIT_DISC);
        xEventGroupClearBits(s_events, BIT_GOT_IP);
        esp_wifi_connect();
        break;
    default:
        break;
    }
}

static void on_ip_event(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    (void)base;

    if (id == IP_EVENT_STA_GOT_IP) {
        const ip_event_got_ip_t *ev = (const ip_event_got_ip_t *)data;
        ESP_LOGI(TAG, "got ip " IPSTR, IP2STR(&ev->ip_info.ip));
        xEventGroupSetBits(s_events, BIT_GOT_IP);
    }
}

static void wifi_task(void *arg)
{
    (void)arg;

    s_events = xEventGroupCreate();

    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_t *sta = esp_netif_create_default_wifi_sta();

    /* Optional static IPv4 (NVS "static_ip"/"netmask"/"gateway"/"dns").
     * Empty static_ip keeps DHCP. Configured before esp_wifi_start() so the
     * first DHCP attempt is suppressed. */
    if (s_cfg.static_ip[0] != '\0') {
        esp_netif_ip_info_t ip = {0};
        if (esp_netif_str_to_ip4(s_cfg.static_ip, &ip.ip) == ESP_OK) {
            if (s_cfg.netmask[0] != '\0') {
                esp_netif_str_to_ip4(s_cfg.netmask, &ip.netmask);
            }
            if (s_cfg.gateway[0] != '\0') {
                esp_netif_str_to_ip4(s_cfg.gateway, &ip.gw);
            }
            esp_netif_dhcpc_stop(sta);
            esp_err_t e = esp_netif_set_ip_info(sta, &ip);
            ESP_LOGI(TAG, "static ip %s/%s gw %s (%s)", s_cfg.static_ip,
                     s_cfg.netmask, s_cfg.gateway, esp_err_to_name(e));
            if (s_cfg.dns[0] != '\0') {
                esp_netif_dns_info_t d = {0};
                d.ip.type = ESP_IPADDR_TYPE_V4;
                if (esp_netif_str_to_ip4(s_cfg.dns, &d.ip.u_addr.ip4) == ESP_OK) {
                    esp_netif_set_dns_info(sta, ESP_NETIF_DNS_MAIN, &d);
                }
            }
        } else {
            ESP_LOGE(TAG, "bad static ip '%s', falling back to DHCP",
                     s_cfg.static_ip);
        }
    }

    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_cfg));

    ESP_ERROR_CHECK(esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                                                        on_wifi_event, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                                                        on_ip_event, NULL, NULL));

    wifi_config_t wc;
    memset(&wc, 0, sizeof(wc));
    strncpy((char *)wc.sta.ssid, s_cfg.ssid, sizeof(wc.sta.ssid) - 1);
    strncpy((char *)wc.sta.password, s_cfg.password, sizeof(wc.sta.password) - 1);
    wc.sta.threshold.authmode = WIFI_AUTH_OPEN;
    wc.sta.pmf_cfg.capable = true;
    wc.sta.pmf_cfg.required = false;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wc));
    ESP_ERROR_CHECK(esp_wifi_set_ps(WIFI_PS_NONE));   /* keep latency low */
    ESP_ERROR_CHECK(esp_wifi_start());

    for (;;) {
        EventBits_t bits = xEventGroupWaitBits(s_events, BIT_GOT_IP, pdFALSE, pdFALSE,
                                               pdMS_TO_TICKS(20000));
        if ((bits & BIT_GOT_IP) == 0) {
            ESP_LOGW(TAG, "no IP yet, retrying connect");
            esp_wifi_connect();
            continue;
        }

        if (s_sock < 0) {
            memset(&s_dst, 0, sizeof(s_dst));
            s_dst.sin_family = AF_INET;
            s_dst.sin_port = htons(s_cfg.target_port);
            if (inet_pton(AF_INET, s_cfg.target_ip, &s_dst.sin_addr) != 1) {
                ESP_LOGE(TAG, "bad target ip '%s'", s_cfg.target_ip);
                vTaskDelay(pdMS_TO_TICKS(5000));
                continue;
            }
            s_sock = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
            if (s_sock < 0) {
                ESP_LOGE(TAG, "socket() failed");
                vTaskDelay(pdMS_TO_TICKS(2000));
                continue;
            }
        }

        s_ready = true;
        ESP_LOGI(TAG, "streaming to %s:%u", s_cfg.target_ip, s_cfg.target_port);

        /* Block until the link drops, then reconnect. */
        xEventGroupWaitBits(s_events, BIT_DISC, pdTRUE, pdFALSE, portMAX_DELAY);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

esp_err_t rv_wifi_start(const rv_cfg_t *cfg)
{
    if (!cfg->wifi_enable || cfg->ssid[0] == '\0') {
        return ESP_ERR_INVALID_STATE;
    }
    s_cfg = *cfg;
    s_ready = false;
    s_sock = -1;

    BaseType_t ok = xTaskCreate(wifi_task, "rv_wifi", 4096, NULL, 5, NULL);
    return ok == pdPASS ? ESP_OK : ESP_ERR_NO_MEM;
}

bool rv_wifi_ready(void)
{
    return s_ready;
}

int rv_udp_send(const void *buf, size_t len)
{
    if (!s_ready || s_sock < 0) {
        return -1;
    }
    return (int)sendto(s_sock, buf, len, 0, (const struct sockaddr *)&s_dst,
                       sizeof(s_dst));
}
