#include "audio_processor.h"

#include <algorithm>
#include <cmath>
#include <type_traits>

namespace voice {

namespace {

constexpr float start_db = -45.0f;
constexpr float end_db = -52.0f;

constexpr int capacity = std::extent_v<PreRoll>;

}

Level AudioProcessor::process(
    const StereoFrame& raw,
    PcmFrame& pcm
) {
    const int ch = channel_ == Channel::Left ? 0 : 1;

    float power = 0;

    for (int i = 0; i < frame_samples; ++i) {

        // 转换为 PCM16 幅度
        const float x = raw[i][ch] / 65536.0f;

        // 高通滤波，减少直流偏移
        const float y = x - last_in_
                        + 0.97f * last_out_;

        last_in_ = x;
        last_out_ = y;

        // 防止音频数值溢出
        pcm[i] = static_cast<int16_t>(
            std::lround(
                std::clamp(y, -32768.0f, 32767.0f)
            )
        );

        const float s = pcm[i] / 32768.0f;

        power += s * s;
    }

    // 保存最近的音频
    std::copy_n(
        pcm,
        frame_samples,
        history_ + next_
    );

    next_ = (next_ + frame_samples) % capacity;

    used_ = std::min(
        used_ + frame_samples,
        capacity
    );

    // 计算音量 dBFS
    const float db = 10.0f * std::log10(
        std::max(
            power / frame_samples,
            1e-10f
        )
    );

    // 判断声音是否达到门限
    const bool crossed = active_
        ? db <= end_db
        : db >= start_db;

    streak_ = crossed ? streak_ + 1 : 0;

    Event event = Event::None;

    // 连续有声 30ms 开始
    // 连续安静 400ms 结束
    if (streak_ >= (active_ ? 40 : 3)) {

        active_ = !active_;

        streak_ = 0;

        event = active_
            ? Event::Start
            : Event::End;
    }

    return {db, active_, event};
}

int AudioProcessor::copy_recent(
    PreRoll& out
) const {

    const int first =
        (next_ + capacity - used_) % capacity;

    const int n =
        std::min(used_, capacity - first);

    std::copy_n(history_ + first, n, out);

    std::copy_n(history_, used_ - n, out + n);

    return used_;
}

void AudioProcessor::reset() {

    last_in_ = 0;
    last_out_ = 0;

    active_ = false;

    streak_ = 0;
    next_ = 0;
    used_ = 0;
}

}