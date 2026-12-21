idf_component_register(
    SRCS
        "main.cpp"
        "devices/display/display.cpp"
        "face/face.cpp"
        "face/eyes.cpp"
        "face/animation.cpp"

    INCLUDE_DIRS
        "."

    PRIV_REQUIRES
        esp_driver_gpio
        esp_driver_spi
        esp_timer
        esp_hw_support
)
