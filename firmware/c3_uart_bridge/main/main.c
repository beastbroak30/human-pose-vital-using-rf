/*
 * c3_uart_bridge - ESP32-C3 SuperMini as a USB<->UART pass-through adapter
 *
 * Purpose: let the Windows PC tool ICLM_MTT.exe talk to the HLK-LD2450 radar
 * as if the C3 were a USB-TTL (FTDI-style) adapter.
 *
 *   USB CDC (native USB-Serial/JTAG)  <->  UART1 @ 256000 8N1 -> LD2450
 *
 * Wiring (C3 SuperMini  <->  HLK-LD2450):
 *   5V  <-> 5V      (LD2450 needs >200 mA; feed from USB 5V, NEVER the 3V3 pin)
 *   GND <-> GND
 *   GPIO1 (C3 RX) <-> LD2450 TX
 *   GPIO0 (C3 TX) <-> LD2450 RX
 *   (GPIO2/8/9 are strapping pins — deliberately avoided)
 *
 * Note: the UART side is locked at 256000 (LD2450 protocol default, V1.03).
 * The USB CDC side is baud-agnostic, so whatever baud the PC tool opens
 * (e.g. 115200/256000) bridging still works.
 */

#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/uart.h"
#include "driver/gpio.h"
#include "driver/usb_serial_jtag.h"
#include "esp_err.h"

#define BRIDGE_UART      UART_NUM_1
#define BRIDGE_BAUD      256000
#define BRIDGE_TXD_PIN   GPIO_NUM_0   /* C3 TX -> LD2450 RX */
#define BRIDGE_RXD_PIN   GPIO_NUM_1   /* C3 RX <- LD2450 TX */
#define BRIDGE_BUF       1024

void app_main(void)
{
    uart_config_t uart_cfg = {
        .baud_rate  = BRIDGE_BAUD,
        .data_bits  = UART_DATA_8_BITS,
        .parity     = UART_PARITY_DISABLE,
        .stop_bits  = UART_STOP_BITS_1,
        .flow_ctrl  = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,   /* 80 MHz APB: exact 256000 division */
    };
    ESP_ERROR_CHECK(uart_driver_install(BRIDGE_UART, BRIDGE_BUF * 2, BRIDGE_BUF * 2, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(BRIDGE_UART, &uart_cfg));
    ESP_ERROR_CHECK(uart_set_pin(BRIDGE_UART, BRIDGE_TXD_PIN, BRIDGE_RXD_PIN,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));

    usb_serial_jtag_driver_config_t usj_cfg = {
        .rx_buffer_size = 4096,
        .tx_buffer_size = 4096,
    };
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usj_cfg));

    static uint8_t buf[BRIDGE_BUF];
    for (;;) {
        /* PC -> radar (tool commands: detect/config frames FD FC FB FA ...) */
        int n = usb_serial_jtag_read_bytes(buf, BRIDGE_BUF, pdMS_TO_TICKS(5));
        if (n > 0) {
            uart_write_bytes(BRIDGE_UART, buf, n);
        }
        /* radar -> PC (data frames AA FF 03 00 .. 55 CC @ ~10 fps) */
        n = uart_read_bytes(BRIDGE_UART, buf, BRIDGE_BUF, pdMS_TO_TICKS(5));
        if (n > 0) {
            usb_serial_jtag_write_bytes(buf, n, pdMS_TO_TICKS(100));
        }
    }
}
