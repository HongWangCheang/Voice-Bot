#pragma once

#include <stdint.h>

namespace bot_display {

    bool begin(bool color_test);

    using Pixel = uint16_t (*)(int x, int y, int value);

    bool begin(bool color_test);

    void draw_rect(
        int x,
        int y,
        int w,
        int h,
        Pixel pixel,
        int value
    );

    #pragma once
}