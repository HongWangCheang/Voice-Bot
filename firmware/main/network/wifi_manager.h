#pragma once

#include "esp_err.h"

namespace wifi_manager {

// 启动 Wi-Fi
esp_err_t start(
    const char* ssid,
    const char* password
);

// 检查是否已经获得 IP 地址
bool is_connected();

}