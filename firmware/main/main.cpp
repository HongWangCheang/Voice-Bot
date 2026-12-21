#include <cstdio>
#include <stdint.h>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "esp_timer.h"

#include "devices/display/display.h"
#include "face/face.h"

constexpr bool kColorTest = false;

extern "C" void app_main(void)
{
    std::puts("Voice bot is starting...");

    if (!bot_display::begin(kColorTest))
    {
        return;
    }

    while (true)
    {
        // 获取当前时间，转换为毫秒
        const int64_t now_ms =
            esp_timer_get_time() / 1000;

        // 更新猫脸
        face::update(now_ms);

        // 每隔约 10 毫秒检查一次动画状态
        vTaskDelay(
            pdMS_TO_TICKS(10) > 0
            ? pdMS_TO_TICKS(10)
            : 1
        );
    }
}