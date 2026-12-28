#include <cstdio>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "esp_timer.h"
#include "esp_err.h"

#include "devices/display/display.h"
#include "face/face.h"

#include "network/wifi_manager.h"
#include "network/wifi_credentials.h"
#include "network/wifi_speaker.h"

#include "botState/bot_state.h"
#include "esp_err.h"


// ========================================
// Configuration
// ========================================

// 关闭开机 RGB 测试
constexpr bool kColorTest = false;


// ========================================
// Main Application
// ========================================

extern "C" void app_main(void)
{

    ESP_ERROR_CHECK(bot_state::init());
    
    std::puts("Voice bot is starting...");


    // ========================================
    // 1. Initialize Display
    // ========================================

    if (!bot_display::begin(kColorTest))
    {
        std::puts("[LCD] Initialization failed");
        return;
    }

    std::puts("[LCD] Initialized");


    // ========================================
    // 2. Initialize Wi-Fi
    // ========================================

    const auto wifi_err = wifi_manager::start(
        home_wifi::ssid,
        home_wifi::password
    );

    if (wifi_err != ESP_OK)
    {
        std::printf(
            "[WiFi] Start failed: %s\n",
            esp_err_to_name(wifi_err)
        );
    }


    // ========================================
    // 3. Initialize Wi-Fi Speaker
    // ========================================

    if (wifi_err == ESP_OK)
    {
        const auto speaker_err =
            wifi_speaker::start();

        if (speaker_err != ESP_OK)
        {
            std::printf(
                "[Speaker] Failed: %s\n",
                esp_err_to_name(speaker_err)
            );
        }
        else
        {
            std::puts("[Speaker] Started!");
        }
    }


    // ========================================
    // 4. System Ready
    // ========================================

    std::puts("Mochi Cat is ready!");


    // ========================================
    // 5. Face Animation Loop
    // ========================================

    while (true)
    {
        const int64_t now_ms =
            esp_timer_get_time() / 1000;

        face::update(now_ms);

        vTaskDelay(pdMS_TO_TICKS(20));
    }
}