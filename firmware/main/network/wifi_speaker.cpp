#include "wifi_speaker.h"
#include "wifi_microphone.h"
#include "mic_key.h"

#include "driver/i2s_std.h"
#include "esp_http_server.h"
#include "esp_log.h"

#include <algorithm>
#include <cstdint>
#include <cstring>

#include "botState/bot_state.h"

#include "wake_word.h"

namespace wifi_speaker {

namespace {

// ========================================
// Configuration
// ========================================

constexpr char KEY[] = "mochi-desk-01";

constexpr int RATE = 24000;

constexpr int VOLUME = 50;

i2s_chan_handle_t tx = nullptr;

httpd_handle_t server = nullptr;

bot_state::Expression playback_expression(httpd_req_t* req)
{
    using Expression = bot_state::Expression;

    char value[16]{};
    if (httpd_req_get_hdr_value_str(
            req, "X-Mochi-Expression", value, sizeof(value)
        ) != ESP_OK)
    {
        return Expression::Neutral;
    }

    struct Mapping
    {
        const char* code;
        Expression expression;
    };
    static constexpr Mapping expressions[] = {
        {"neutral",   Expression::Neutral},
        {"happy",     Expression::Happy},
        {"comfort",   Expression::Comfort},
        {"soothe",    Expression::Soothe},
        {"calm",      Expression::Calm},
        {"encourage", Expression::Encourage},
        {"sleepy",    Expression::Sleepy},
        {"warm",      Expression::Warm},
    };

    for (const auto& entry : expressions)
    {
        if (std::strcmp(value, entry.code) == 0)
        {
            return entry.expression;
        }
    }
    return Expression::Neutral;
}


// ========================================
// Receive and Play Audio
// ========================================

esp_err_t stream(httpd_req_t* req)
{
    static int16_t mono[480];

    static int16_t stereo[960];

    size_t left = req->content_len;

    // 最后补充静音，避免声音结尾被截断
    int tail = 4;

    while (left || tail > 0)
    {
        size_t bytes = std::min(
            left,
            sizeof(mono)
        );

        size_t got = 0;

        // 接收完整的音频块
        while (got < bytes)
        {
            int n = httpd_req_recv(
                req,
                reinterpret_cast<char*>(mono) + got,
                bytes - got
            );

            if (n <= 0)
            {
                return ESP_FAIL;
            }

            got += n;
        }

        left -= bytes;

        if (bytes == 0)
        {
            --tail;
        }

        std::memset(
            stereo,
            0,
            sizeof(stereo)
        );

        // 单声道转换为双声道
        for (size_t i = 0; i < bytes / 2; ++i)
        {
            int16_t v = mono[i] * VOLUME / 100;

            stereo[2 * i] = v;
            stereo[2 * i + 1] = v;
        }

        size_t sent = 0;

        // 发送音频到扬声器
        auto err = i2s_channel_write(
            tx,
            stereo,
            sizeof(stereo),
            &sent,
            1000
        );

        if (err != ESP_OK ||
            sent != sizeof(stereo))
        {
            return ESP_FAIL;
        }
    }

    return ESP_OK;
}


// ========================================
// HTTP Audio Endpoint
// POST /play
// ========================================

esp_err_t play(httpd_req_t* req)
{
    char key[64]{};

    // 检查请求密钥
    if (
        httpd_req_get_hdr_value_str(
            req,
            "X-Mochi-Key",
            key,
            sizeof(key)
        ) != ESP_OK ||

        std::strcmp(key, KEY) != 0
    )
    {
        httpd_resp_send_err(
            req,
            HTTPD_403_FORBIDDEN,
            "Bad key"
        );

        return ESP_FAIL;
    }

    size_t n = req->content_len;

    // 最长允许 60 秒音频
    if (!n || n % 2 || n > RATE * 2 * 60)
    {
        httpd_resp_send_err(
            req,
            HTTPD_400_BAD_REQUEST,
            "Invalid PCM length"
        );

        return ESP_FAIL;
    }


    // ========================================
    // Wake Word Audio Control
    // ========================================

    if (!wake_word::allow_audio(req))
    {
        return ESP_FAIL;
    }


    ESP_LOGI(
        "mochi_audio",
        "Playing %u bytes",
        (unsigned)n
    );


    // 进入说话状态

    bot_state::set(
        bot_state::State::Speaking,
        playback_expression(req)
    );

    auto err = i2s_channel_enable(tx);

    if (err == ESP_OK)
    {
        // 播放音频
        err = stream(req);

        // 关闭扬声器
        auto stopped = i2s_channel_disable(tx);

        if (err == ESP_OK)
        {
            err = stopped;
        }
    }

    if (err != ESP_OK)
    {
        bot_state::set(
            bot_state::State::Error
        );

        ESP_LOGE(
            "mochi_audio",
            "Playback failed: %s",
            esp_err_to_name(err)
        );

        httpd_resp_send_err(
            req,
            HTTPD_500_INTERNAL_SERVER_ERROR,
            "Playback failed"
        );

        return ESP_FAIL;
    }

    const auto sent = httpd_resp_sendstr(
        req,
        "OK"
    );

    if (sent != ESP_OK)
    {
        bot_state::set(
            bot_state::State::Error
        );

        return sent;
    }

    bot_state::set(
        bot_state::State::Idle
    );

    return ESP_OK;
}


// ========================================
// Health Check
// GET /health
// ========================================

esp_err_t health(httpd_req_t* req)
{
    return httpd_resp_sendstr(
        req,
        "mochi-pcm24"
    );
}

}


// ========================================
// Initialize Wi-Fi Speaker
// ========================================

esp_err_t start()
{
    // 防止重复启动
    if (server)
    {
        return ESP_OK;
    }

    auto stateErr = bot_state::init();

    if (stateErr != ESP_OK)
    {
        return stateErr;
    }


    // ========================================
    // Create I2S Channel
    // ========================================

    i2s_chan_config_t ch =
        I2S_CHANNEL_DEFAULT_CONFIG(
            I2S_NUM_0,
            I2S_ROLE_MASTER
        );

    ch.dma_frame_num = 240;
    ch.dma_desc_num = 6;
    ch.auto_clear_after_cb = true;

    auto err = i2s_new_channel(
        &ch,
        &tx,
        nullptr
    );

    if (err != ESP_OK)
    {
        bot_state::set(
            bot_state::State::Error
        );

        return err;
    }


    // ========================================
    // Audio Format Configuration
    // ========================================

    i2s_std_config_t fmt{};

    fmt.clk_cfg =
        I2S_STD_CLK_DEFAULT_CONFIG(RATE);

    fmt.slot_cfg =
        I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_16BIT,
            I2S_SLOT_MODE_STEREO
        );


    // ========================================
    // Speaker GPIO Configuration
    // ========================================

    fmt.gpio_cfg.mclk = I2S_GPIO_UNUSED;
    fmt.gpio_cfg.bclk = GPIO_NUM_15;
    fmt.gpio_cfg.ws = GPIO_NUM_16;
    fmt.gpio_cfg.dout = GPIO_NUM_7;
    fmt.gpio_cfg.din = I2S_GPIO_UNUSED;

    err = i2s_channel_init_std_mode(
        tx,
        &fmt
    );


    // ========================================
    // Create HTTP Server
    // ========================================

    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();

    cfg.server_port = 8080;
    cfg.stack_size = 6144;
    cfg.max_uri_handlers = 12;

    if (err == ESP_OK)
    {
        err = httpd_start(
            &server,
            &cfg
        );
    }


    // ========================================
    // Register Health Endpoint
    // GET /health
    // ========================================

    httpd_uri_t route{};

    route.uri = "/health";
    route.method = HTTP_GET;
    route.handler = health;

    if (err == ESP_OK)
    {
        err = httpd_register_uri_handler(
            server,
            &route
        );

        ESP_LOGI(
            "mochi_audio",
            "GET /health: %s",
            esp_err_to_name(err)
        );
    }


    // ========================================
    // Register Speaker Endpoint
    // POST /play
    // ========================================

    route.uri = "/play";
    route.method = HTTP_POST;
    route.handler = play;

    if (err == ESP_OK)
    {
        err = httpd_register_uri_handler(
            server,
            &route
        );

        ESP_LOGI(
            "mochi_audio",
            "POST /play: %s",
            esp_err_to_name(err)
        );
    }


    // ========================================
    // Register Microphone Endpoint
    // POST /record
    // ========================================

    if (err == ESP_OK)
    {
        route.uri = "/record";

        route.method = HTTP_POST;

        route.handler = [](httpd_req_t* req) -> esp_err_t
        {
            // 检查语音唤醒是否允许录音
            if (!wake_word::allow_audio(req))
            {
                return ESP_FAIL;
            }

            return wifi_microphone::record(
                req,
                MIC_KEY
            );
        };

        err = httpd_register_uri_handler(
            server,
            &route
        );

        ESP_LOGI(
            "mochi_mic",
            "POST /record: %s",
            esp_err_to_name(err)
        );
    }


    // ========================================
    // Register Wake Word Endpoint
    // ========================================

    if (err == ESP_OK)
    {
        err = wake_word::attach(
            server,
            MIC_KEY
        );

        ESP_LOGI(
            "mochi_wake",
            "Wake Word attach: %s",
            esp_err_to_name(err)
        );
    }


    // ========================================
    // Error Handling
    // ========================================

    if (err != ESP_OK)
    {
        bot_state::set(
            bot_state::State::Error
        );

        ESP_LOGE(
            "mochi_audio",
            "Audio server initialization failed: %s",
            esp_err_to_name(err)
        );

        if (server)
        {
            httpd_stop(server);
        }

        server = nullptr;

        i2s_del_channel(tx);

        tx = nullptr;

        return err;
    }


    // ========================================
    // Server Ready
    // ========================================

    ESP_LOGI(
        "mochi_audio",
        "Ready on port 8080"
    );

    return ESP_OK;
}

}