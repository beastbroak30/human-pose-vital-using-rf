/*
 * Node configuration, stored in NVS under the same namespace and key names as
 * the upstream RuView esp32-csi-node firmware ("csi_cfg": ssid, password,
 * target_ip, target_port, node_id) plus our "wifi_en" switch.
 */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "esp_err.h"

#define RV_CFG_NAMESPACE "csi_cfg"

typedef struct {
    char     ssid[33];
    char     password[65];
    char     target_ip[16];
    uint16_t target_port;
    uint8_t  node_id;
    bool     wifi_enable;
    /* Optional static IPv4. Empty static_ip = DHCP (default). */
    char     static_ip[16];
    char     netmask[16];
    char     gateway[16];
    char     dns[16];
} rv_cfg_t;

/* Fills *cfg with NVS values, falling back to the Kconfig defaults. */
esp_err_t rv_cfg_load(rv_cfg_t *cfg);

/* Persists the whole struct. */
esp_err_t rv_cfg_save(const rv_cfg_t *cfg);

/* Wipes our keys (does not erase other namespaces). */
esp_err_t rv_cfg_reset(void);
