#pragma once

#include "esp_http_server.h"

namespace wifi_microphone
{
    esp_err_t record(
        httpd_req_t* req,
        const char* key
    );
}