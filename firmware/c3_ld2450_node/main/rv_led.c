#include "rv_led.h"

#include "driver/gpio.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define LED_TICK_MS 10

typedef struct {
    const uint16_t *steps;   /* alternating on/off, milliseconds */
    uint8_t len;
} led_pattern_t;

/* Durations are in ms; entries alternate ON, OFF, ON, OFF ... */
static const uint16_t P_BOOT[]      = {140, 140, 140, 140, 140, 700};
static const uint16_t P_NO_DATA[]   = {400, 400};
static const uint16_t P_IDLE[]      = {40, 1960};
static const uint16_t P_TRACK_1[]   = {50, 150, 50, 750};
static const uint16_t P_TRACK_MULTI[] = {50, 120, 50, 120, 50, 530};
static const uint16_t P_ERROR[]     = {100, 100};

static const led_pattern_t s_patterns[] = {
    [RV_LED_BOOT]        = {P_BOOT, sizeof(P_BOOT) / sizeof(P_BOOT[0])},
    [RV_LED_NO_DATA]     = {P_NO_DATA, sizeof(P_NO_DATA) / sizeof(P_NO_DATA[0])},
    [RV_LED_IDLE]        = {P_IDLE, sizeof(P_IDLE) / sizeof(P_IDLE[0])},
    [RV_LED_TRACK_1]     = {P_TRACK_1, sizeof(P_TRACK_1) / sizeof(P_TRACK_1[0])},
    [RV_LED_TRACK_MULTI] = {P_TRACK_MULTI, sizeof(P_TRACK_MULTI) / sizeof(P_TRACK_MULTI[0])},
    [RV_LED_ERROR]       = {P_ERROR, sizeof(P_ERROR) / sizeof(P_ERROR[0])},
};

static int s_gpio;
static int s_on_level;
static volatile rv_led_state_t s_state = RV_LED_BOOT;
static volatile bool s_boot_pending = true;

static void led_write(bool on)
{
    gpio_set_level(s_gpio, on ? s_on_level : !s_on_level);
}

/* Sleep in LED_TICK_MS slices so a state change takes effect immediately. */
static void led_sleep(uint32_t ms)
{
    while (ms > 0) {
        const uint32_t chunk = (ms > LED_TICK_MS) ? LED_TICK_MS : ms;
        vTaskDelay(pdMS_TO_TICKS(chunk));
        ms -= chunk;
    }
}

static void led_task(void *arg)
{
    (void)arg;

    for (;;) {
        if (s_boot_pending) {
            s_boot_pending = false;
            const led_pattern_t *p = &s_patterns[RV_LED_BOOT];
            for (uint8_t i = 0; i < p->len; i++) {
                led_write((i & 1u) == 0);
                led_sleep(p->steps[i]);
            }
            led_write(false);
            continue;
        }

        const rv_led_state_t state = s_state;
        const led_pattern_t *p = &s_patterns[state];
        for (uint8_t i = 0; i < p->len; i++) {
            led_write((i & 1u) == 0);
            led_sleep(p->steps[i]);
            if (state != s_state) {
                break;
            }
        }
    }
}

void rv_led_start(int gpio, bool active_low)
{
    s_gpio = gpio;
    s_on_level = active_low ? 0 : 1;

    gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << gpio,
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    gpio_config(&cfg);
    led_write(false);

    xTaskCreate(led_task, "rv_led", 2048, NULL, 4, NULL);
}

void rv_led_set(rv_led_state_t state)
{
    s_state = state;
}
