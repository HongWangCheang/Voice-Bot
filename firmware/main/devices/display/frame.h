#pragma once

#include <stdint.h>

namespace frame {

    constexpr int W = 160;
    constexpr int H = 128;

    constexpr uint16_t RED   = 0xF800;
    constexpr uint16_t GREEN = 0x07E0;
    constexpr uint16_t BLUE  = 0x001F;
    constexpr uint16_t WHITE = 0xFFFF;

    inline uint16_t pattern(int x, int y, int)
    {
        if (x == 0 || y == 0 ||
            x == W-1 || y == H-1)
            return WHITE;

        if (x < 12 && y < 12)
            return 0xFFE0;

        if (x >= W-12 && y >= H-12)
            return 0x07FF;

        if (y < 20 || y >= H-20)
            return 0;

        return x < 53 ? RED :
              (x < 107 ? GREEN : BLUE);
    }

}