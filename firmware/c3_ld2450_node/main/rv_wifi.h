/*
 * Optional Wi-Fi STA + UDP emitter.
 *
 * Disabled by default: the node streams over USB CDC only. When enabled
 * (NVS wifi_en=1 / CONFIG_RV_WIFI_ENABLE), every RuView packet produced by the
 * publisher task is also sent to target_ip:target_port - the sensing server's
 * default UDP listener is 5005.
 */
#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"
#include "rv_cfg.h"

esp_err_t rv_wifi_start(const rv_cfg_t *cfg);
bool rv_wifi_ready(void);
int rv_udp_send(const void *buf, size_t len);
