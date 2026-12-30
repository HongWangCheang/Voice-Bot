#include "eyes.h"

namespace face {

    uint16_t eye_pixel(
        int dx,
        int dy,
        int openness,
        const EyeShape& shape
    )
    {
        // dx 和 dy 是相对于眼睛中心的坐标
        const int xx = dx * dx;

        // 闭眼时的弧线
        const int lid = 4 + xx / 21
            + shape.arch * (xx - 100) / 100
            + shape.slant * dx / 11;

        // 上眼皮
        const int top =
            lid - 1 - 34 * openness / 100;

        // 下眼皮
        const int bottom =
            lid + 1 + 23 * openness / 100;

        // 超出眼皮范围，显示背景色
        if (dy < top || dy > bottom)
        {
            return BACKGROUND;
        }

        // 完全闭眼
        if (openness <= 4)
        {
            return xx <= 100
                ? MINT
                : BACKGROUND;
        }

        // 绘制椭圆形眼睛
        if (4 * xx + dy * dy > 484)
        {
            return BACKGROUND;
        }

        // 绘制白色高光
        const int radius = 5 - shape.arch / 3;
        const int highlight_y = dy + 11 - shape.arch / 2;
        if ((dx + 4) * (dx + 4) +
            highlight_y * highlight_y <= radius * radius)
        {
            return WHITE;
        }

        if (shape.glint > 0 &&
            (dx - 3) * (dx - 3) + (dy + 4) * (dy + 4)
                <= shape.glint * shape.glint)
        {
            return WHITE;
        }

        return MINT;
    }

}