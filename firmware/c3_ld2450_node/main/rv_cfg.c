#include "rv_cfg.h"

#include <string.h>

#include "nvs.h"

#define K_SSID        "ssid"
#define K_PASS        "password"
#define K_IP          "target_ip"
#define K_PORT        "target_port"
#define K_NODE        "node_id"
#define K_WIFI_EN     "wifi_en"
#define K_STATIC_IP   "static_ip"
#define K_NETMASK     "netmask"
#define K_GATEWAY     "gateway"
#define K_DNS         "dns"

static void copy_str(char *dst, size_t dst_len, const char *src)
{
    if (dst_len == 0) {
        return;
    }
    strncpy(dst, src ? src : "", dst_len - 1);
    dst[dst_len - 1] = '\0';
}

static void load_defaults(rv_cfg_t *cfg)
{
    memset(cfg, 0, sizeof(*cfg));
    copy_str(cfg->ssid, sizeof(cfg->ssid), CONFIG_RV_WIFI_SSID);
    copy_str(cfg->password, sizeof(cfg->password), CONFIG_RV_WIFI_PASSWORD);
    copy_str(cfg->target_ip, sizeof(cfg->target_ip), CONFIG_RV_TARGET_IP);
    cfg->target_port = (uint16_t)CONFIG_RV_TARGET_PORT;
    cfg->node_id = (uint8_t)CONFIG_RV_NODE_ID;
    cfg->wifi_enable = false;
#if CONFIG_RV_WIFI_ENABLE
    cfg->wifi_enable = true;
#endif
}

esp_err_t rv_cfg_load(rv_cfg_t *cfg)
{
    load_defaults(cfg);

    nvs_handle_t h;
    esp_err_t err = nvs_open(RV_CFG_NAMESPACE, NVS_READONLY, &h);
    if (err != ESP_OK) {
        return err;   /* namespace absent -> defaults are fine */
    }

    size_t len = sizeof(cfg->ssid);
    nvs_get_str(h, K_SSID, cfg->ssid, &len);

    len = sizeof(cfg->password);
    nvs_get_str(h, K_PASS, cfg->password, &len);

    len = sizeof(cfg->target_ip);
    nvs_get_str(h, K_IP, cfg->target_ip, &len);

    len = sizeof(cfg->static_ip);
    nvs_get_str(h, K_STATIC_IP, cfg->static_ip, &len);

    len = sizeof(cfg->netmask);
    nvs_get_str(h, K_NETMASK, cfg->netmask, &len);

    len = sizeof(cfg->gateway);
    nvs_get_str(h, K_GATEWAY, cfg->gateway, &len);

    len = sizeof(cfg->dns);
    nvs_get_str(h, K_DNS, cfg->dns, &len);

    nvs_get_u16(h, K_PORT, &cfg->target_port);
    nvs_get_u8(h, K_NODE, &cfg->node_id);

    uint8_t wifi_en = 0;
    if (nvs_get_u8(h, K_WIFI_EN, &wifi_en) == ESP_OK) {
        cfg->wifi_enable = (wifi_en != 0);
    }

    nvs_close(h);
    return ESP_OK;
}

esp_err_t rv_cfg_save(const rv_cfg_t *cfg)
{
    nvs_handle_t h;
    esp_err_t err = nvs_open(RV_CFG_NAMESPACE, NVS_READWRITE, &h);
    if (err != ESP_OK) {
        return err;
    }

    err = nvs_set_str(h, K_SSID, cfg->ssid);
    if (err == ESP_OK) err = nvs_set_str(h, K_PASS, cfg->password);
    if (err == ESP_OK) err = nvs_set_str(h, K_IP, cfg->target_ip);
    if (err == ESP_OK) err = nvs_set_u16(h, K_PORT, cfg->target_port);
    if (err == ESP_OK) err = nvs_set_u8(h, K_NODE, cfg->node_id);
    if (err == ESP_OK) err = nvs_set_u8(h, K_WIFI_EN, cfg->wifi_enable ? 1 : 0);
    if (err == ESP_OK) err = nvs_set_str(h, K_STATIC_IP, cfg->static_ip);
    if (err == ESP_OK) err = nvs_set_str(h, K_NETMASK, cfg->netmask);
    if (err == ESP_OK) err = nvs_set_str(h, K_GATEWAY, cfg->gateway);
    if (err == ESP_OK) err = nvs_set_str(h, K_DNS, cfg->dns);
    if (err == ESP_OK) err = nvs_commit(h);

    nvs_close(h);
    return err;
}

esp_err_t rv_cfg_reset(void)
{
    nvs_handle_t h;
    esp_err_t err = nvs_open(RV_CFG_NAMESPACE, NVS_READWRITE, &h);
    if (err != ESP_OK) {
        return err;
    }

    err = nvs_erase_key(h, K_SSID);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_PASS);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_IP);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_PORT);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_NODE);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_WIFI_EN);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_STATIC_IP);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_NETMASK);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_GATEWAY);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_erase_key(h, K_DNS);
    if (err == ESP_ERR_NVS_NOT_FOUND) err = ESP_OK;
    if (err == ESP_OK) err = nvs_commit(h);

    nvs_close(h);
    return err;
}
