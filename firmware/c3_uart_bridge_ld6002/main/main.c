/* c3_uart_bridge_ld6002 - FTDI-EMULATION BUILD
 *
 * The C3 acts as a plain USB-UART adapter ("FTDI mode") for the HLK-LD6002,
 * so the module's native PC software (RadarGui.exe) can drive it directly:
 *
 *   PC (RadarGui.exe) <--native USB-CDC--> ESP32-C3 <--UART1 @ 115200--> LD6002
 *
 * Pure two-way passthrough, NO filtering, NO auto-baud gating, NO delock
 * watchdog: every byte the PC sends goes to the radar, every byte the radar
 * sends goes to the PC. The CDC carries radar bytes ONLY (console forced to
 * UART0 on GPIO20/21, log level NONE) - to RadarGui.exe the COM port looks
 * like a real FTDI/CP210x dongle.
 *
 * Wiring (C3 SuperMini):
 *   GPIO0 = C3 TX  ->  LD6002 RX0 (pin 8)
 *   GPIO1 = C3 RX  <-  LD6002 TX0 (pin 7)
 *   LD6002 3V3 (pin 1) -> external >=1 A 3.3 V rail (NEVER C3 3V3, NEVER 5V)
 *   LD6002 GND (pin 2) -> common GND
 *   LD6002 P19 (pin 3) -> GND (Boot1 low = run from internal flash)
 */

#include <stdint.h>
#include <stddef.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_err.h"
#include "driver/uart.h"
#include "driver/usb_serial_jtag.h"

#define BRIDGE_UART       UART_NUM_1
#define BRIDGE_TXD        1          /* C3 TX pin = GPIO1 (swapped roles test) */
#define BRIDGE_RXD        0          /* C3 RX pin = GPIO0 (swapped roles test) */
#define RADAR_BAUD        115200    /* VERIFIED on this unit: 115200 8N1 */
#define UART_SCLK_DEFAULT 0

void app_main(void)
{
    /* native USB-Serial/JTAG CDC for the PC side ("FTDI socket") */
    usb_serial_jtag_driver_config_t usj_cfg = {
        .rx_buffer_size = 4096,
        .tx_buffer_size = 4096,
    };
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usj_cfg));

    /* radar side: UART1 @ fixed 115200 8N1 */
    uart_config_t ucfg = {
        .baud_rate  = RADAR_BAUD,
        .data_bits  = UART_DATA_8_BITS,
        .parity     = UART_PARITY_DISABLE,
        .stop_bits  = UART_STOP_BITS_1,
        .flow_ctrl  = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    ESP_ERROR_CHECK(uart_driver_install(BRIDGE_UART, 4096, 0, 0, NULL, 0));
    ESP_ERROR_CHECK(uart_param_config(BRIDGE_UART, &ucfg));
    ESP_ERROR_CHECK(uart_set_pin(BRIDGE_UART, BRIDGE_TXD, BRIDGE_RXD,
                                 UART_PIN_NO_CHANGE, UART_PIN_NO_CHANGE));

    static uint8_t buf[1024];

    for (;;) {
        /* radar -> PC */
        int n = uart_read_bytes(BRIDGE_UART, buf, sizeof(buf),
                                pdMS_TO_TICKS(10));
        if (n > 0) {
            usb_serial_jtag_write_bytes(buf, (uint32_t)n, pdMS_TO_TICKS(50));
        }
        /* PC -> radar (RadarGui Detect/Start frames go through untouched) */
        int m = usb_serial_jtag_read_bytes(buf, sizeof(buf), pdMS_TO_TICKS(5));
        if (m > 0) {
            uart_write_bytes(BRIDGE_UART, buf, (uint32_t)m);
        }
    }
}
