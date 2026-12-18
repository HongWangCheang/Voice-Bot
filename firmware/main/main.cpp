#include <cstdio>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"


extern "C" void app_main(void)
{
    std::puts("Voice bot is starting...");

    while(true)
    {
        std::puts("Voice bot is running!");
        vTaskDelay(pdMS_TO_TICKS(1000));
    }

}