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

    // 初始化状态管理器
    esp_err_t init();

    // 获取机器人当前状态
    State get();

    // 设置机器人状态
    void set(State next);

    // 获取状态名称
    const char* name(State state);

} // namespace bot_state