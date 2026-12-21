#include "face.h"
#include "animation.h"
#include "eyes.h"
#include "devices/display/display.h"
#include "devices/display/frame.h"
#include <cstdio>

namespace face {

namespace {

constexpr uint16_t PINK = 0xFC70;

constexpr int sq(int n)
{
    return n * n;
}


// 计算一个像素的颜色
uint16_t pixel(int x, int y, int openness)
{
    // 左右镜像
    const int u =
        x < frame::W / 2
        ? x
        : frame::W - 1 - x;

    const int dx = u - LEFT_X;
    const int dy = y - EYE_Y;

    // 绘制眼睛
    if (dx >= -11 && dx <= 11 &&
        dy >= -22 && dy <= 22)
    {
        return eye_pixel(dx, dy, openness);
    }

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
    const int d = sq(u - 71) + sq(y - 76);

    if (y >= 76 && d >= 49 && d <= 100)
    {
        return MINT;
    }

    return BACKGROUND;
}

} // namespace


// 更新猫脸
void update(int64_t now_ms)
{
    static Blink blink;

    static int previous = -1;

    const int current = blink.openness(now_ms);

    // 如果没有变化，就不刷新
    if (current == previous)
    {
        return;
    }

    // 第一次启动时绘制整张脸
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

        std::puts("[face] Mochi Cat ready");
    }
    else
    {
        // 只刷新眼睛区域
        const int top =
            EYE_Y - EYE_HEIGHT / 2;

        // 左眼
        bot_display::draw_rect(
            LEFT_X - EYE_WIDTH / 2,
            top,
            EYE_WIDTH,
            EYE_HEIGHT,
            pixel,
            current
        );

        // 右眼
        bot_display::draw_rect(
            RIGHT_X - EYE_WIDTH / 2,
            top,
            EYE_WIDTH,
            EYE_HEIGHT,
            pixel,
            current
        );

        // 输出眨眼日志
        if (current == 0)
        {
            std::puts("[face] blink");
        }
    }

    previous = current;
}

} // namespace face