#include "bot_state.h"

#include <mutex>

#include "esp_log.h"
#include "esp_timer.h"

namespace bot_state
{
namespace
{
    // ========================================
    // Configuration
    // ========================================

    constexpr char TAG[] = "bot_state";

    // 最长等待 AI 回复 45 秒
    constexpr int64_t THINKING_US = 45'000'000;

    // 错误状态停留 2 秒
    constexpr int64_t ERROR_US = 2'000'000;

    // ========================================
    // Internal state
    // ========================================

    std::mutex stateMutex;

    Snapshot current{State::Idle, Expression::Neutral};

    int64_t deadline = 0;

    esp_timer_handle_t timer = nullptr;

    // ========================================
    // Check state timeout
    // ========================================

    void checkTimeout(void*)
    {
        std::unique_lock<std::mutex> lock(
            stateMutex,
            std::try_to_lock
        );

        if (!lock)
        {
            return;
        }

        if (deadline == 0)
        {
            return;
        }

        if (esp_timer_get_time() < deadline)
        {
            return;
        }

        const State previous = current.state;

        current = {State::Idle, Expression::Neutral};

        deadline = 0;

        lock.unlock();

        ESP_LOGI(
            TAG,
            "%s -> Idle (timeout)",
            name(previous)
        );
    }

} // namespace


// ========================================
// Convert state to readable text
// ========================================

const char* name(State state)
{
    switch (state)
    {
        case State::Idle:
            return "Idle";

        case State::Listening:
            return "Listening";

        case State::Thinking:
            return "Thinking";

        case State::Speaking:
            return "Speaking";

        case State::Error:
            return "Error";
    }

    return "Unknown";
}


// ========================================
// Initialize bot state
// ========================================

esp_err_t init()
{
    std::lock_guard<std::mutex> lock(
        stateMutex
    );

    // 防止重复初始化
    if (timer != nullptr)
    {
        return ESP_OK;
    }

    esp_timer_create_args_t args{};

    args.callback = checkTimeout;
    args.dispatch_method = ESP_TIMER_TASK;
    args.name = "bot_state";
    args.skip_unhandled_events = true;

    esp_err_t err = esp_timer_create(
        &args,
        &timer
    );

    if (err != ESP_OK)
    {
        return err;
    }

    // 每 200ms 检查一次超时状态
    err = esp_timer_start_periodic(
        timer,
        200'000
    );

    if (err != ESP_OK)
    {
        esp_timer_delete(timer);

        timer = nullptr;

        return err;
    }

    ESP_LOGI(
        TAG,
        "Ready: %s",
        name(current.state)
    );

    return ESP_OK;
}


// ========================================
// Get current state
// ========================================

State get()
{
    return snapshot().state;
}

Snapshot snapshot()
{
    std::lock_guard<std::mutex> lock(
        stateMutex
    );

    return current;
}


// ========================================
// Set current state
// ========================================

void set(State next, Expression expression)
{
    State previous;

    {
        std::lock_guard<std::mutex> lock(
            stateMutex
        );

        previous = current.state;

        // 表情只属于当前语音。回到待机、录音、思考或出错时都自动清除。
        current = {
            next,
            next == State::Speaking ? expression : Expression::Neutral
        };

        // ========================================
        // Configure automatic state recovery
        // ========================================

        if (next == State::Thinking)
        {
            deadline =
                esp_timer_get_time() + THINKING_US;
        }
        else if (next == State::Error)
        {
            deadline =
                esp_timer_get_time() + ERROR_US;
        }
        else
        {
            deadline = 0;
        }
    }

    // 只有状态发生变化时才打印日志
    if (previous != next)
    {
        ESP_LOGI(
            TAG,
            "%s -> %s",
            name(previous),
            name(next)
        );
    }
}

} // namespace bot_state