#pragma once

#include <stdint.h>

namespace frame {

    constexpr int W = 160;
    constexpr int H = 128;

    constexpr uint16_t RED   = 0xF800;
    constexpr uint16_t GREEN = 0x07E0;
    constexpr uint16_t BLUE  = 0x001F;
    constexpr uint16_t WHITE = 0xFFFF;
    constexpr uint16_t MINT  = 0x5F98;
    constexpr uint16_t PINK  = 0xFC70;

    
    inline uint16_t pattern(int x, int y)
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

    
    inline uint16_t face(int x, int y)
    {
        
        int u = x < 80 ? x : 159 - x;

        auto sq = [](int a) {
            return a * a;
        };

        
        if (sq(u-40) + sq(y-40) <= 25)
            return WHITE;

        
        if (4*sq(u-44) + sq(y-51) <= 484)
            return MINT;

        
        if (sq(u-29) + 6*sq(y-83) <= 196)
            return PINK;

        
        if (sq(u-79) + 2*sq(y-69) <= 22)
            return PINK;

        
        int d = sq(u-71) + sq(y-76);

        if (y >= 76 && d >= 49 && d <= 100)
            return MINT;

        
        return 0x08E4;
    }
}