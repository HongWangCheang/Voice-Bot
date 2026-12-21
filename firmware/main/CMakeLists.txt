idf_component_register(
    SRCS
        "main.cpp"
        "devices/display/display.cpp"

    INCLUDE_DIRS
        "."

    PRIV_REQUIRES
        esp_driver_gpio
        esp_driver_spi
)