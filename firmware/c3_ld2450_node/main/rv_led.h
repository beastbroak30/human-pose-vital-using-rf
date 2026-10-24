/*
 * Status indication on the single onboard LED (GPIO8, active low on the
 * standard black ESP32-C3 SuperMini).
 *
 * The board has no RGB LED, so state is expressed as blink codes:
 *
 *   BOOT          two short flashes then a pause        (startup)
 *   NO_DATA       1 Hz square wave                      (radar silent)
 *   IDLE          one 40 ms tick every 2 s              (stream ok, no targets)
 *   TRACK_1       double blink every 1 s                (1 target)
 *   TRACK_MULTI   triple blink every 1 s                (2-3 targets)
 *   ERROR         fast 10 Hz blink                      (UART overrun/resync storm)
 *
 * If a WS2812 (red "SuperMini Plus" or an external strip) is fitted later,
 * only this file needs replacing - the rest of the firmware is unchanged.
 */
#pragma once

#include <stdbool.h>

typedef enum {
    RV_LED_BOOT = 0,
    RV_LED_NO_DATA,
    RV_LED_IDLE,
    RV_LED_TRACK_1,
    RV_LED_TRACK_MULTI,
    RV_LED_ERROR,
} rv_led_state_t;

void rv_led_start(int gpio, bool active_low);
void rv_led_set(rv_led_state_t state);
