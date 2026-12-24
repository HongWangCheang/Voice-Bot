#pragma once

#include "audio_processor.h"
#include <stddef.h>

namespace voice {

enum class RecordState {
    Waiting,      // 等待声音
    Recording,    // 正在录音
    Ready,        // 录音完成
    Full,         // 缓冲区已满
    Invalid       // 缓冲区无效
};

class Recorder {
public:

    Recorder(
        int16_t* buffer,
        size_t capacity,
        Channel channel = Channel::Left
    );

    RecordState push(const StereoFrame& raw);

    RecordState state() const {
        return state_;
    }

    const int16_t* data() const {
        return buffer_;
    }

    size_t samples() const {
        return used_;
    }

    void reset();

private:

    AudioProcessor processor_;

    PreRoll opening_{};

    int16_t* buffer_;

    size_t capacity_;

    size_t used_ = 0;

    RecordState state_ = RecordState::Invalid;
};

}