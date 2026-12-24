#include "recorder.h"

#include <algorithm>
#include <iterator>

namespace voice {

Recorder::Recorder(
    int16_t* buffer,
    size_t capacity,
    Channel channel
)
    : processor_(channel),
      buffer_(buffer),
      capacity_(capacity)
{
    reset();
}

void Recorder::reset()
{
    processor_.reset();

    used_ = 0;

    state_ = buffer_ &&
             capacity_ >= std::size(opening_)
        ? RecordState::Waiting
        : RecordState::Invalid;
}

RecordState Recorder::push(const StereoFrame& raw)
{
    // 录音完成后保护已有数据
    if (state_ != RecordState::Waiting &&
        state_ != RecordState::Recording)
    {
        return state_;
    }

    PcmFrame pcm;

    // 调用上一阶段的音频处理模块
    const auto level = processor_.process(raw, pcm);

    // 等待声音
    if (state_ == RecordState::Waiting)
    {
        if (level.event != Event::Start)
        {
            return state_;
        }

        // 保存最近 150ms 的声音
        // 其中已经包含当前帧
        used_ = processor_.copy_recent(opening_);

        std::copy_n(
            opening_,
            used_,
            buffer_
        );

        state_ = RecordState::Recording;
    }
    else
    {
        // 计算剩余可写入的空间
        const size_t n = std::min(
            std::size(pcm),
            capacity_ - used_
        );

        // 保存当前音频帧
        std::copy_n(
            pcm,
            n,
            buffer_ + used_
        );

        used_ += n;

        // 检测声音结束
        if (level.event == Event::End &&
            n == std::size(pcm))
        {
            state_ = RecordState::Ready;
        }
    }

    // 防止录音超出缓冲区
    if (used_ == capacity_ &&
        state_ == RecordState::Recording)
    {
        state_ = RecordState::Full;
    }

    return state_;
}

}