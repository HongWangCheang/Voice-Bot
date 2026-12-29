idf_component_register(
    SRCS
        "main.cpp"

        "botState/bot_state.cpp"

        "devices/display/display.cpp"

        "face/face.cpp"
        "face/eyes.cpp"
        "face/animation.cpp"

        "voice/audio_processor.cpp"
        "voice/recorder.cpp"

        "network/wifi_manager.cpp"
        "network/wifi_speaker.cpp"
        "network/wifi_microphone.cpp"
        "network/wake_word.cpp"

    INCLUDE_DIRS
        "."

    PRIV_REQUIRES
        esp_driver_gpio
        esp_driver_spi
        esp_driver_i2s
        esp_timer
        esp_psram
        esp_partition
        esp_wifi
        esp_event
        esp_netif
        esp_http_server
        nvs_flash
)