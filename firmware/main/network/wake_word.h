#pragma once

#include "esp_http_server.h"

namespace wake_word {

esp_err_t attach(
    httpd_handle_t server,
    const char* key
);

bool allow_audio(
    httpd_req_t* req
);

}