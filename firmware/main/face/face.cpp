#include "face.h"
#include "animation.h"
#include "eyes.h"

#include "devices/display/display.h"
#include "devices/display/frame.h"
#include "botState/bot_state.h"

#include "esp_random.h"

#include <cstdio>


namespace face {

namespace motion {

    int blend(
        int from,
        int to,
        int64_t elapsed
    );

    int thinking_x(int64_t elapsed);

    int speaking_open(int64_t elapsed);

}

namespace {

using State = bot_state::State;

// ==============================
// 颜色配置
// ==============================

constexpr uint16_t PINK = 0xFC70;


// ==============================
// 眼睛移动配置
// ==============================

// 左右移动距离，单位为像素
constexpr int LOOK_PX = 6;

// 视线移动时间，单位为毫秒
constexpr int MOVE_MS = 180;

// 看向一侧的停留时间
constexpr int HOLD_MS = 680;

// 眼睛刷新区域宽度
constexpr int PATCH_W =
    EYE_WIDTH + 2 * (LOOK_PX + 2);

constexpr int PATCH_H =
    EYE_HEIGHT + 14;


// 平方函数
constexpr int sq(int n)
{
    return n * n;
}


// 检查参数是否合法
static_assert(
    LOOK_PX > 0 &&
    LOOK_PX <= 12 &&
    MOVE_MS > 0 &&
    HOLD_MS >= 0
);


// 当前眼睛的水平偏移量
int gaze_x = 0;

int gaze_y = 0;

int eye_extra = 0;

int tilt = 0;

int mouth_open = 0;


// ==============================
// 计算眼睛移动位置
// ==============================

int look_offset(int64_t now_ms)
{
    // 开机 900ms 后第一次移动
    static int64_t start = now_ms + 900;

    // -1 向左，1 向右
    static int direction = -1;

    // 是否第一次移动
    static bool first = true;

    // 当前动作已经经过的时间
    const int64_t t = now_ms - start;

    // 还没到移动时间
    if (t < 0)
    {
        return 0;
    }

    // 完整动作时间
    // 移动 + 停留 + 返回
    constexpr int total =
        2 * MOVE_MS + HOLD_MS;


    // 当前动作结束
    if (t >= total)
    {
        // 安排下一次移动时间
        start = now_ms +
            (first
                ? 1200
                : 2000 + esp_random() % 3001);

        // 第二次固定向右
        // 后续随机选择左右方向
        direction = first
            ? 1
            : ((esp_random() & 1) ? 1 : -1);

        first = false;

        return 0;
    }


    // 计算当前动画阶段
    const int phase =
        int(t < MOVE_MS ? t : total - t);


    // 眼睛停留在目标位置
    if (phase >= MOVE_MS)
    {
        return direction * LOOK_PX;
    }


    // 计算动画进度
    const int p = 100 * phase / MOVE_MS;


    // Smoothstep 缓动函数
    // 让移动过程更加自然
    const int eased =
        p * p * (300 - 2 * p);


    // 返回最终水平偏移量
    return direction *
        ((LOOK_PX * eased + 500000) / 1000000);
}


int eye_coord(
    int value,
    int radius
)
{
    if (eye_extra == 0)
    {
        return value;
    }

    const int size =
        radius + eye_extra;

    const int round_by =
        value < 0
            ? -size / 2
            : size / 2;

    return (
        value * radius + round_by
    ) / size;
}


// ==============================
// 绘制猫脸
// ==============================

uint16_t pixel(
    int x,
    int y,
    int openness
)
{
    // 判断当前像素属于左半边还是右半边
    const bool left = x < frame::W / 2;


    // 计算移动后的眼睛中心
    const int center =
        (left ? LEFT_X : RIGHT_X) + gaze_x;


    // 相对于眼睛中心的位置
    const int dx =
        left ? x - center : center - x;

    const int dy =
        y - EYE_Y - gaze_y +
        (left ? tilt : -tilt);


    // 绘制眼睛
    if (
        dx >= -11 - eye_extra &&
        dx <= 11 + eye_extra &&
        dy >= -22 - eye_extra &&
        dy <= 22 + eye_extra
    )
    {
        if (!left && tilt > 0)
        {
            openness =
                openness * (100 - 12 * tilt) / 100;
        }

        return eye_pixel(
            eye_coord(dx, 11),
            eye_coord(dy, 22),
            openness
        );
    }


    // 保持其他五官固定
    const int u =
        left ? x : frame::W - 1 - x;


    // 绘制腮红
    if (sq(u - 29) + 6 * sq(y - 83) <= 196)
    {
        return PINK;
    }


    // 绘制鼻子
    if (sq(u - 79) + 2 * sq(y - 69) <= 22)
    {
        return PINK;
    }


    // 绘制嘴巴
    const int d =
        sq(u - 71) + sq(y - 76);

    if (y >= 76 && d >= 49 && d <= 100)
    {
        return MINT;
    }


    if (mouth_open > 0 && y >= 83)
    {
        const int mx =
            frame::W / 2 - 1 - u;

        const int my =
            y - 83;

        const int h =
            mouth_open + 2;

        if (
            sq(mx) * sq(h) +
            49 * sq(my) <= 49 * sq(h)
        )
        {
            if (
                sq(mx) * sq(h - 2) +
                25 * sq(my) >= 25 * sq(h - 2)
            )
            {
                return MINT;
            }

            if (
                mouth_open >= 4 &&
                sq(mx) + 3 * sq(my - h + 2) <= 16
            )
            {
                return PINK;
            }
        }
    }


    // 背景颜色
    return BACKGROUND;
}

} // namespace


// ==============================
// 更新猫脸动画
// ==============================

void update(int64_t now_ms)
{
    // 创建眨眼控制对象
    static Blink blink;

    // 保存上一帧的睁眼程度
    static int previous = -1;


    static State last = State::Idle;

    static int64_t entered = 0;

    static int from_x = 0;
    static int from_y = 0;

    static int from_extra = 0;
    static int from_tilt = 0;


    const State state = bot_state::get();


    if (state != last || now_ms < entered)
    {
        last = state;

        entered = now_ms;

        from_x = gaze_x;
        from_y = gaze_y;

        from_extra = eye_extra;
        from_tilt = tilt;
    }


    const int64_t elapsed =
        now_ms - entered;


    // 获取当前睁眼程度
    const int current =
        blink.openness(now_ms);


    // 获取当前眼睛偏移位置
    int target_x = 0;
    int target_y = 0;

    int target_extra = 0;
    int target_tilt = 0;

    int next_mouth = 0;


    switch (state)
    {
        case State::Idle:
        {
            target_x = look_offset(now_ms);

            break;
        }

        case State::Listening:
        {
            target_extra = 2;

            break;
        }

        case State::Thinking:
        {
            target_x =
                motion::thinking_x(elapsed);

            target_y = -5;

            break;
        }

        case State::Speaking:
        {
            next_mouth =
                motion::speaking_open(elapsed);

            break;
        }

        case State::Error:
        {
            target_x = -2;

            target_tilt = 3;

            break;
        }
    }


    const int next_x =
        motion::blend(
            from_x,
            target_x,
            elapsed
        );

    const int next_y =
        motion::blend(
            from_y,
            target_y,
            elapsed
        );

    const int extra =
        motion::blend(
            from_extra,
            target_extra,
            elapsed
        );

    const int next_tilt =
        motion::blend(
            from_tilt,
            target_tilt,
            elapsed
        );


    const bool eyes_changed =
        current != previous ||
        next_x != gaze_x ||
        next_y != gaze_y ||
        extra != eye_extra ||
        next_tilt != tilt;


    const bool mouth_changed =
        next_mouth != mouth_open;


    // 如果眼睛没有移动，也没有眨眼
    // 就不需要刷新屏幕
    if (!eyes_changed && !mouth_changed)
    {
        return;
    }


    // 更新眼睛位置
    gaze_x = next_x;

    gaze_y = next_y;

    eye_extra = extra;

    tilt = next_tilt;

    mouth_open = next_mouth;


    // 第一次启动时绘制完整猫脸
    if (previous < 0)
    {
        bot_display::draw_rect(
            0,
            0,
            frame::W,
            frame::H,
            pixel,
            current
        );

        std::puts(
            "[face] Mochi Cat ready - gaze v1"
        );
    }

    // 后续只刷新眼睛区域
    else if (eyes_changed)
    {
        // 计算刷新区域顶部位置
        const int top =
            EYE_Y - PATCH_H / 2;


        // 刷新左眼
        bot_display::draw_rect(
            LEFT_X - PATCH_W / 2,
            top,
            PATCH_W,
            PATCH_H,
            pixel,
            current
        );


        // 刷新右眼
        bot_display::draw_rect(
            RIGHT_X - PATCH_W / 2,
            top,
            PATCH_W,
            PATCH_H,
            pixel,
            current
        );


        // 完全闭眼时输出日志
        if (current == 0 && previous != 0)
        {
            std::puts("[face] blink");
        }
    }


    if (previous >= 0 && mouth_changed)
    {
        bot_display::draw_rect(
            frame::W / 2 - 8,
            83,
            16,
            11,
            pixel,
            current
        );
    }


    // 保存当前帧状态
    previous = current;
}

} // namespace face