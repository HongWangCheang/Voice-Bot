#include "animation.h"
#include "esp_random.h"


namespace face {

namespace {

    // 第一次眨眼时间
    constexpr int FIRST_BLINK = 1800;

    // 闭眼过程
    constexpr int CLOSE_MS = 90;

    // 保持闭眼
    constexpr int HOLD_MS = 40;

    // 睁眼过程
    constexpr int OPEN_MS = 150;

    // 两次眨眼之间的等待时间
    constexpr int MIN_PAUSE = 2000;
    constexpr int MAX_PAUSE = 5000;

    static_assert(
        CLOSE_MS > 0 &&
        OPEN_MS > 0 &&
        HOLD_MS >= 0
    );

    static_assert(
        MIN_PAUSE > 0 &&
        MAX_PAUSE >= MIN_PAUSE
    );

    // 缓动函数，让眼皮移动更加自然
    int ease(int64_t elapsed, int duration)
    {
        const int t =
            int(elapsed * 100 / duration);

        return (
            t * t * (300 - 2 * t) + 5000
        ) / 10000;
    }

}


// 计算当前眼睛的睁开程度
int Blink::openness(int64_t now_ms)
{
    // 第一次启动
    if (next_ms_ < 0)
    {
        next_ms_ = now_ms + FIRST_BLINK;
    }

    const int64_t t = now_ms - next_ms_;

    // 等待下一次眨眼
    if (t < 0)
    {
        return 100;
    }

    // 阶段一：闭眼
    if (t < CLOSE_MS)
    {
        return 100 - ease(t, CLOSE_MS);
    }

    // 阶段二：保持闭眼
    if (t < CLOSE_MS + HOLD_MS)
    {
        return 0;
    }

    // 阶段三：睁眼
    if (t < CLOSE_MS + HOLD_MS + OPEN_MS)
    {
        return ease(
            t - CLOSE_MS - HOLD_MS,
            OPEN_MS
        );
    }

    // 随机安排下一次眨眼时间
    next_ms_ =
        now_ms +
        MIN_PAUSE +
        esp_random() %
        (MAX_PAUSE - MIN_PAUSE + 1);

    return 100;
}

}