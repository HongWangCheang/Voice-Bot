#include "wake_word.h"

#include "voice/audio_processor.h"
#include "driver/gpio.h"
#include "driver/i2s_std.h"
#include "esp_log.h"
#include "esp_partition.h"
#include "esp_psram.h"
#include "esp_timer.h"
#include "esp_mn_models.h"
#include "esp_mn_speech_commands.h"
#include "model_path.h"

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdlib>
#include <cstring>


namespace wake_word {

namespace {

constexpr char TAG[] = "mochi_wake";

constexpr int RATE = 16000;

constexpr uint32_t LEASE_MS = 3500;

constexpr int WAKE_COMMAND_ID = 1;
constexpr int DETECTION_TIMEOUT_MS = 60000;


enum Phase
{
    Off,
    Listening,
    Hit,
    Failed,
    Stopping
};


std::atomic<Phase> phase{Off};

std::atomic<uint32_t> last_poll{0};


const esp_mn_iface_t* net = nullptr;

model_iface_data_t* ctx = nullptr;

int frames = 0;

alignas(16) int16_t mono[1024];


// ========================================
// Time
// ========================================

uint32_t now_ms()
{
    return uint32_t(
        esp_timer_get_time() / 1000
    );
}


bool expired()
{
    const uint32_t last = last_poll.load();

    return now_ms() - last >= LEASE_MS;
}


// ========================================
// Load MultiNet Model
// ========================================

bool load_model()
{
    if (ctx)
    {
        return true;
    }

    const auto* part =
        esp_partition_find_first(
            ESP_PARTITION_TYPE_DATA,
            ESP_PARTITION_SUBTYPE_ANY,
            "model"
        );

    uint32_t count = 0;

    if (
        !part ||
        !esp_psram_is_initialized() ||
        esp_partition_read(
            part,
            0,
            &count,
            sizeof(count)
        ) != ESP_OK ||
        count == 0 ||
        count > 64
    )
    {
        ESP_LOGE(
            TAG,
            "Check PSRAM and full model flash"
        );

        return false;
    }

    static auto* models =
        esp_srmodel_init("model");

    char* name = models
        ? esp_srmodel_filter(
            models,
            ESP_MN_PREFIX,
            "mn6_cn"
        )
        : nullptr;

    net = name
        ? esp_mn_handle_from_name(name)
        : nullptr;

    if (
        !net ||
        !(ctx = net->create(name, DETECTION_TIMEOUT_MS))
    )
    {
        ESP_LOGE(
            TAG,
            "Cannot load mn6_cn"
        );

        return false;
    }

    frames = net->get_samp_chunksize(ctx);

    if (
        net->get_samp_rate(ctx) != RATE ||
        frames <= 0 ||
        frames > 1024
    )
    {
        net->destroy(ctx);

        ctx = nullptr;

        return false;
    }

    if (esp_mn_commands_alloc(net, ctx) != ESP_OK)
    {
        net->destroy(ctx);
        ctx = nullptr;
        return false;
    }

    if (
        esp_mn_commands_add(
            WAKE_COMMAND_ID,
            "ni hao xiao mao"
        ) != ESP_OK ||
        esp_mn_commands_update() != nullptr
    )
    {
        ESP_LOGE(TAG, "Cannot register 你好小猫");
        esp_mn_commands_free();
        net->destroy(ctx);
        ctx = nullptr;
        return false;
    }

    ESP_LOGI(
        TAG,
        "Loaded %s, %d samples",
        name,
        frames
    );

    return true;
}


// ========================================
// Initialize Microphone
// ========================================

esp_err_t open_rx(i2s_chan_handle_t& rx)
{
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

    if (err != ESP_OK)
    {
        return err;
    }

    i2s_std_config_t fmt{};

    fmt.clk_cfg =
        I2S_STD_CLK_DEFAULT_CONFIG(RATE);

    fmt.slot_cfg =
        I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(
            I2S_DATA_BIT_WIDTH_32BIT,
            I2S_SLOT_MODE_STEREO
        );

    fmt.gpio_cfg.mclk = I2S_GPIO_UNUSED;
    fmt.gpio_cfg.bclk = GPIO_NUM_5;
    fmt.gpio_cfg.ws = GPIO_NUM_4;
    fmt.gpio_cfg.din = GPIO_NUM_6;
    fmt.gpio_cfg.dout = I2S_GPIO_UNUSED;

    err = i2s_channel_init_std_mode(
        rx,
        &fmt
    );

    if (err == ESP_OK)
    {
        err = gpio_set_pull_mode(
            GPIO_NUM_6,
            GPIO_PULLDOWN_ONLY
        );
    }

    return err;
}


// ========================================
// Wake Word Detection
// ========================================

Phase detect(i2s_chan_handle_t rx)
{
    static voice::StereoFrame raw;

    static voice::PcmFrame block;

    static voice::AudioProcessor filter;

    filter.reset();

    if (net->clean)
    {
        net->clean(ctx);
    }

    int energy[2]{};

    int used = 0;

    int warmup = 30;

    while (
        phase.load() == Listening &&
        !expired()
    )
    {
        size_t filled = 0;

        while (filled < sizeof(raw))
        {
            size_t got = 0;

            const size_t left =
                sizeof(raw) - filled;

            auto err = i2s_channel_read(
                rx,
                reinterpret_cast<char*>(&raw)
                    + filled,
                left,
                &got,
                400
            );

            if (
                err != ESP_OK ||
                !got ||
                got > left
            )
            {
                return Failed;
            }

            filled += got;
        }

        // 前 200 ms 预热，后 100 ms 判断麦克风声道
        if (warmup > 0)
        {
            if (warmup <= 10)
            {
                for (const auto& pair : raw)
                {
                    for (int c = 0; c < 2; ++c)
                    {
                        energy[c] +=
                            std::abs(
                                int(pair[c] >> 16)
                            );
                    }
                }
            }

            if (--warmup == 0)
            {
                ESP_LOGI(
                    TAG,
                    "Waiting: 你好小猫"
                );
            }

            continue;
        }

        if (energy[1] > energy[0])
        {
            for (auto& pair : raw)
            {
                std::swap(
                    pair[0],
                    pair[1]
                );
            }
        }

        // 复用录音滤波器，把 10 ms 音频拼成 MultiNet 要求的长度
        (void)filter.process(raw, block);

        for (auto sample : block)
        {
            mono[used++] = sample;

            if (used == frames)
            {
                used = 0;

                const auto state = net->detect(ctx, mono);

                if (state == ESP_MN_STATE_DETECTED)
                {
                    const auto* result = net->get_results(ctx);

                    if (
                        result && result->num > 0 &&
                        result->command_id[0] == WAKE_COMMAND_ID
                    )
                    {
                        return Hit;
                    }
                }

                if (
                    state == ESP_MN_STATE_DETECTED ||
                    state == ESP_MN_STATE_TIMEOUT
                )
                {
                    net->clean(ctx);
                }
            }
        }
    }

    return Off;
}


// ========================================
// Wake Word Task
// ========================================

void worker(void*)
{
    Phase result = Failed;

    i2s_chan_handle_t rx = nullptr;

    if (load_model())
    {
        auto err = open_rx(rx);

        if (err == ESP_OK)
        {
            err = i2s_channel_enable(rx);
        }

        if (err == ESP_OK)
        {
            result = detect(rx);

            err = i2s_channel_disable(rx);
        }

        if (
            rx &&
            i2s_del_channel(rx) != ESP_OK
        )
        {
            err = ESP_FAIL;
        }

        if (err != ESP_OK)
        {
            ESP_LOGE(
                TAG,
                "I2S: %s",
                esp_err_to_name(err)
            );

            result = Failed;
        }
    }

    // 必须先释放麦克风，再允许 /record 或 /play
    if (result == Failed)
    {
        ESP_LOGE(
            TAG,
            "Wake detection failed"
        );
    }

    if (expired())
    {
        result = Off;
    }

    Phase expected = Listening;

    if (
        !phase.compare_exchange_strong(
            expected,
            result
        )
    )
    {
        phase.store(Off);
    }

    vTaskDelete(nullptr);
}


// ========================================
// HTTP Wake Endpoint
// POST /wake
// ========================================

esp_err_t handle(httpd_req_t* req)
{
    char key[64]{};

    char action[12]{};

    if (
        httpd_req_get_hdr_value_str(
            req,
            "X-Mochi-Key",
            key,
            sizeof(key)
        ) != ESP_OK ||

        std::strcmp(
            key,
            static_cast<const char*>(req->user_ctx)
        ) != 0
    )
    {
        return httpd_resp_send_err(
            req,
            HTTPD_403_FORBIDDEN,
            "Bad key"
        );
    }

    if (
        req->content_len ||
        httpd_req_get_hdr_value_str(
            req,
            "X-Wake",
            action,
            sizeof(action)
        ) != ESP_OK
    )
    {
        return httpd_resp_send_err(
            req,
            HTTPD_400_BAD_REQUEST,
            "Bad request"
        );
    }

    if (!std::strcmp(action, "stop"))
    {
        Phase expected = Listening;

        if (
            !phase.compare_exchange_strong(
                expected,
                Stopping
            ) &&
            expected != Stopping
        )
        {
            phase.store(Off);
        }

        for (
            int i = 0;
            i < 60 && phase.load() == Stopping;
            ++i
        )
        {
            vTaskDelay(pdMS_TO_TICKS(10));
        }

        return httpd_resp_sendstr(
            req,
            phase.load() == Off
                ? "OFF"
                : "STOPPING"
        );
    }

    if (std::strcmp(action, "poll"))
    {
        return httpd_resp_send_err(
            req,
            HTTPD_400_BAD_REQUEST,
            "Bad action"
        );
    }

    const Phase state = phase.load();

    if (state == Hit || state == Failed)
    {
        phase.store(Off);

        if (state == Failed)
        {
            return httpd_resp_send_err(
                req,
                HTTPD_500_INTERNAL_SERVER_ERROR,
                "Wake failed"
            );
        }

        if (!expired())
        {
            return httpd_resp_sendstr(
                req,
                "WAKE"
            );
        }
    }

    last_poll.store(now_ms());

    if (phase.load() == Off)
    {
        phase.store(Listening);

        if (
            xTaskCreate(
                worker,
                "mochi_wake",
                12288,
                nullptr,
                4,
                nullptr
            ) != pdPASS
        )
        {
            phase.store(Off);

            return httpd_resp_send_err(
                req,
                HTTPD_500_INTERNAL_SERVER_ERROR,
                "No task memory"
            );
        }
    }

    return httpd_resp_sendstr(req, "WAIT");
}

} // namespace


// ========================================
// Register Wake Endpoint
// ========================================

esp_err_t attach(
    httpd_handle_t server,
    const char* key
)
{
    if (
        !key ||
        std::strlen(key) < 16 ||
        std::strlen(key) >= 64
    )
    {
        return ESP_ERR_INVALID_ARG;
    }

    httpd_uri_t route{};

    route.uri = "/wake";
    route.method = HTTP_POST;
    route.handler = handle;

    route.user_ctx = const_cast<char*>(key);

    return httpd_register_uri_handler(
        server,
        &route
    );
}


// ========================================
// Audio Resource Control
// ========================================

bool allow_audio(httpd_req_t* req)
{
    const Phase state = phase.load();

    if (
        state != Listening &&
        state != Stopping
    )
    {
        return true;
    }

    httpd_resp_set_status(
        req,
        "409 Conflict"
    );

    httpd_resp_sendstr(
        req,
        "Wake listener active"
    );

    return false;
}

} // namespace wake_word