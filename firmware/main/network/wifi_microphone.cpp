#include "wifi_microphone.h"

#include "voice/audio_processor.h"

#include "driver/gpio.h"
#include "driver/i2s_std.h"
#include "esp_log.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>

#include "botState/bot_state.h"

namespace wifi_microphone
{
namespace
{
    // ========================================
    // Microphone configuration
    // ========================================

    constexpr auto DIN = GPIO_NUM_6;
    constexpr auto BCLK = GPIO_NUM_5;
    constexpr auto WS = GPIO_NUM_4;

    constexpr int SAMPLE_RATE = 16000;

    // -1 自动检测，0 左声道，1 右声道
    constexpr int CHANNEL = -1;

    // ========================================
    // Voice Activity Detection configuration
    // ========================================

    constexpr float VAD_START_DB = -45.0f;
    constexpr float VAD_END_DB = -52.0f;

    // 每帧 10ms
    constexpr int VAD_START_FRAMES = 6;     // 60ms
    constexpr int VAD_END_FRAMES = 80;      // 800ms
    constexpr int VAD_WAIT_FRAMES = 400;    // 4秒

    constexpr int WARMUP_FRAMES = 30;
    constexpr int BLOCK_FRAMES = 5;

    constexpr const char* TAG = "mochi_mic";

    // ========================================
    // Capture microphone audio
    // ========================================

    esp_err_t capture(
        httpd_req_t* req,
        i2s_chan_handle_t rx,
        int seconds,
        bool& started
    )
    {
        static voice::StereoFrame raw;
        static voice::PcmFrame block[BLOCK_FRAMES];
        static voice::AudioProcessor filter;

        filter.reset();

        // 检查是否启用 VAD
        char mode[2]{};

        const bool vad =
            httpd_req_get_hdr_value_str(
                req,
                "X-VAD",
                mode,
                sizeof(mode)
            ) == ESP_OK && mode[0] == '1';

        if (vad)
        {
            httpd_resp_set_hdr(
                req,
                "X-VAD",
                "1"
            );
        }

        int loud = 0;
        int quiet = 0;
        int pending = 0;

        int energy[2]{};
        int channel = 0;

        ESP_LOGI(
            TAG,
            "Recording started, VAD=%s",
            vad ? "ON" : "OFF"
        );

        // 每帧 10ms
        for (
            int i = -WARMUP_FRAMES;
            i < seconds * 100;
            ++i
        )
        {
            size_t used = 0;

            // ========================================
            // Read I2S audio
            // ========================================

            while (used < sizeof(raw))
            {
                size_t got = 0;

                auto err = i2s_channel_read(
                    rx,
                    reinterpret_cast<char*>(raw) + used,
                    sizeof(raw) - used,
                    &got,
                    500
                );

                if (err != ESP_OK)
                {
                    return err;
                }

                if (
                    got == 0 ||
                    got > sizeof(raw) - used
                )
                {
                    return ESP_ERR_INVALID_SIZE;
                }

                used += got;
            }

            // ========================================
            // Microphone warmup
            // ========================================

            if (i < -10)
            {
                continue;
            }

            // 自动检测左右声道
            if (i < 0)
            {
                for (const auto& pair : raw)
                {
                    for (int c = 0; c < 2; ++c)
                    {
                        energy[c] +=
                            std::abs(int(pair[c] >> 16));
                    }
                }

                continue;
            }

            // ========================================
            // Select microphone channel
            // ========================================

            if (i == 0)
            {
                channel = CHANNEL < 0
                    ? (energy[1] > energy[0])
                    : CHANNEL;

                ESP_LOGI(
                    TAG,
                    "Channel=%d, maximum=%d seconds",
                    channel,
                    seconds
                );

                if (vad)
                {
                    ESP_LOGI(TAG, "Waiting for speech...");
                }
            }

            if (channel == 1)
            {
                for (auto& pair : raw)
                {
                    std::swap(pair[0], pair[1]);
                }
            }

            // ========================================
            // Audio processing
            // ========================================

            const auto level = filter.process(
                raw,
                block[pending]
            );

            // ========================================
            // Detect speech start
            // ========================================

            if (vad && !started)
            {
                if (level.dbfs >= VAD_START_DB)
                {
                    ++loud;
                }
                else
                {
                    loud = 0;
                }

                // 连续检测到 60ms 声音才开始录音
                if (loud < VAD_START_FRAMES)
                {
                    // 等待 4 秒没有声音，取消录音
                    if (i + 1 >= VAD_WAIT_FRAMES)
                    {
                        ESP_LOGI(
                            TAG,
                            "No speech detected"
                        );

                        return ESP_OK;
                    }

                    continue;
                }

                ESP_LOGI(
                    TAG,
                    "Speech detected: %.1f dB",
                    level.dbfs
                );

                // ========================================
                // Pre-roll buffer
                // ========================================

                // 保留最近 150ms 的声音
                // 避免第一个字被截掉

                static voice::PreRoll head;

                const int count =
                    filter.copy_recent(head);

                started = true;

                auto err = httpd_resp_send_chunk(
                    req,
                    reinterpret_cast<const char*>(head),
                    count * sizeof(head[0])
                );

                if (err != ESP_OK)
                {
                    return err;
                }

                continue;
            }

            // ========================================
            // Detect speech end
            // ========================================

            if (level.dbfs <= VAD_END_DB)
            {
                ++quiet;
            }
            else
            {
                quiet = 0;
            }

            // 连续安静 800ms，结束录音

            const bool silence_detected =
                vad && quiet >= VAD_END_FRAMES;

            const bool timeout =
                i + 1 == seconds * 100;

            const bool done =
                silence_detected || timeout;

            ++pending;

            // ========================================
            // Send PCM audio over Wi-Fi
            // ========================================

            // 每 50ms 发送一次
            // 最后一块不足 50ms 时也需要发送

            if (pending == BLOCK_FRAMES || done)
            {
                started = true;

                auto err = httpd_resp_send_chunk(
                    req,
                    reinterpret_cast<const char*>(block),
                    pending * sizeof(block[0])
                );

                if (err != ESP_OK)
                {
                    return err;
                }

                pending = 0;
            }

            if (done)
            {
                if (silence_detected)
                {
                    ESP_LOGI(
                        TAG,
                        "Speech finished"
                    );
                }
                else
                {
                    ESP_LOGI(
                        TAG,
                        "Maximum recording time reached"
                    );
                }

                break;
            }
        }

        return ESP_OK;
    }

} // namespace


// ========================================
// POST /record
// ========================================

esp_err_t record(
    httpd_req_t* req,
    const char* key
)
{
    char token[64]{};
    char duration[2]{};

    // ========================================
    // Authentication
    // ========================================

    if (
        !key ||
        std::strlen(key) < 16 ||
        httpd_req_get_hdr_value_str(
            req,
            "X-Mochi-Key",
            token,
            sizeof(token)
        ) != ESP_OK ||
        std::strcmp(key, token) != 0
    )
    {
        return httpd_resp_send_err(
            req,
            HTTPD_403_FORBIDDEN,
            "Bad key"
        );
    }

    // ========================================
    // Validate recording duration
    // ========================================

    if (
        req->content_len != 0 ||
        httpd_req_get_hdr_value_str(
            req,
            "X-Seconds",
            duration,
            sizeof(duration)
        ) != ESP_OK ||
        duration[0] < '1' ||
        duration[0] > '9'
    )
    {
        return httpd_resp_send_err(
            req,
            HTTPD_400_BAD_REQUEST,
            "Use 1-9 seconds"
        );
    }

    const int seconds = duration[0] - '0';

    // ========================================
    // Create I2S microphone channel
    // ========================================

    bot_state::set(bot_state::State::Listening);

    i2s_chan_handle_t rx = nullptr;

    i2s_chan_config_t ch =
        I2S_CHANNEL_DEFAULT_CONFIG(
            I2S_NUM_1,
            I2S_ROLE_MASTER
        );

    ch.dma_frame_num = 160;
    ch.dma_desc_num = 10;

    auto err = i2s_new_channel(
        &ch,
        nullptr,
        &rx
    );

    // ========================================
    // I2S configuration
    // ========================================

    i2s_std_config_t fmt{};

    fmt.clk_cfg =
        I2S_STD_CLK_DEFAULT_CONFIG(
            SAMPLE_RATE
        );

    fmt.slot_cfg =
        I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_32BIT,
            I2S_SLOT_MODE_STEREO
        );

    fmt.gpio_cfg.mclk = I2S_GPIO_UNUSED;
    fmt.gpio_cfg.bclk = BCLK;
    fmt.gpio_cfg.ws = WS;
    fmt.gpio_cfg.din = DIN;
    fmt.gpio_cfg.dout = I2S_GPIO_UNUSED;

    bool started = false;

    // ========================================
    // Initialize microphone
    // ========================================

    if (err == ESP_OK)
    {
        err = i2s_channel_init_std_mode(
            rx,
            &fmt
        );
    }

    if (err == ESP_OK)
    {
        err = gpio_set_pull_mode(
            DIN,
            GPIO_PULLDOWN_ONLY
        );
    }

    if (err == ESP_OK)
    {
        err = i2s_channel_enable(rx);
    }

    // ========================================
    // Start recording
    // ========================================

    if (err == ESP_OK)
    {
        httpd_resp_set_type(
            req,
            "application/octet-stream"
        );

        httpd_resp_set_hdr(
            req,
            "Cache-Control",
            "no-store"
        );

        err = capture(
            req,
            rx,
            seconds,
            started
        );

        // 关闭麦克风
        auto stopped = i2s_channel_disable(rx);

        if (err == ESP_OK)
        {
            err = stopped;
        }
    }

    // ========================================
    // Release I2S resources
    // ========================================

    if (rx)
    {
        auto removed = i2s_del_channel(rx);

        if (err == ESP_OK)
        {
            err = removed;
        }
    }

    // ========================================
    // Error handling
    // ========================================

    if (err != ESP_OK)
    {
        ESP_LOGE(
            TAG,
            "Recording failed: %s",
            esp_err_to_name(err)
        );

        ESP_LOGE(
            TAG,
            "Recording failed: %s",
            esp_err_to_name(err)
        );

        if (!started)
        {
            httpd_resp_send_err(
                req,
                HTTPD_500_INTERNAL_SERVER_ERROR,
                "Microphone failed"
            );
        }

        return ESP_FAIL;
    }

    ESP_LOGI(TAG, "Recording stopped");

    // 完成音频传输
    const auto sent = httpd_resp_send_chunk(
        req,
        nullptr,
        0
    );

    if (sent != ESP_OK)
    {
        bot_state::set(
            bot_state::State::Error
        );

        return sent;
    }

    // ========================================
    // Update bot state
    // ========================================

    if (started)
    {
        // 已经收到有效录音，等待 AI 回复
        bot_state::set(
            bot_state::State::Thinking
        );
    }
    else
    {
        // VAD 没有检测到说话
        bot_state::set(
            bot_state::State::Idle
        );
    }

    return ESP_OK;
}

} // namespace wifi_microphone