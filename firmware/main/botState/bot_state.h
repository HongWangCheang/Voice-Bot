#pragma once

#include <cstdint>

#include "esp_err.h"

namespace bot_state
{
    // ========================================
    // Bot states
    // ========================================

    enum class State : std::uint8_t
    {
        Idle,
        Listening,
        Thinking,
        Speaking,
        Error
    };

    enum class Expression : std::uint8_t
    {
        Neutral,
        Happy,
        Comfort,
        Soothe,
        Calm,
        Encourage,
        Sleepy,
        Warm
    };

    struct Snapshot
    {
        State state;
        Expression expression;
    };

    // 初始化状态管理器
    esp_err_t init();

    // 获取机器人当前状态
    State get();

    // 在同一次加锁中读取状态和表情，供显示任务逐帧使用。
    Snapshot snapshot();

    // 设置机器人状态
    void set(State next, Expression expression = Expression::Neutral);

    // 获取状态名称
    const char* name(State state);

} // namespace bot_state