#pragma once

#include <stdint.h>

namespace voice {

constexpr int sample_rate = 16000;
constexpr int frame_samples = sample_rate / 100;

// 每帧 10ms
using StereoFrame = int32_t[frame_samples][2];
using PcmFrame = int16_t[frame_samples];

// 缓存最近 150ms
using PreRoll = int16_t[frame_samples * 15];

enum class Channel {
    Left,
    Right
};

enum class Event {
    None,
    Start,
    End
};

struct Level {
    float dbfs;
    bool active;
    Event event;
};

class AudioProcessor {
public:
    explicit AudioProcessor(
        Channel channel = Channel::Left
    ) : channel_(channel) {}

    Level process(
        const StereoFrame& raw,
        PcmFrame& pcm
    );

    int copy_recent(PreRoll& out) const;

    void reset();

private:
    Channel channel_;

    float last_in_ = 0;
    float last_out_ = 0;

    bool active_ = false;
    int streak_ = 0;

    PreRoll history_{};

    int next_ = 0;
    int used_ = 0;
};

}