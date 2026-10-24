idf_component_register(
    SRCS "main.c" "ld2450.c" "rv_packet.c" "rv_led.c" "rv_cfg.c" "rv_wifi.c"
    INCLUDE_DIRS "."
    REQUIRES driver esp_driver_uart esp_driver_usb_serial_jtag nvs_flash
             esp_wifi esp_event esp_netif lwip esp_timer
)
