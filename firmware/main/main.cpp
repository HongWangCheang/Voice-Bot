#include <cstdio>

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "devices/display/display.h"

extern "C" void app_main(void)
{
    std::puts("Voice bot is starting...");

    std::puts("Starting display test...");

    bot_display::run_test();

    while (true)
    {
        std::puts("Voice bot is running!");

        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}