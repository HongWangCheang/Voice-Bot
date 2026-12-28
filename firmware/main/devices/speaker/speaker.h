#pragma once

#include <stddef.h>
#include <stdint.h>

#include "esp_err.h"


namespace speaker {

    // 音频采样率
    constexpr int sample_rate = 16000;

    // 初始化扬声器
    esp_err_t init();

    // 设置音量，范围 0～100
    void set_volume(int percent);

    // 播放 PCM 音频数据
    esp_err_t play(
        const int16_t* pcm,
        size_t count
    );

    // 停止播放
    void stop();

    // 异步播放提示音
    esp_err_t chime_async();

}