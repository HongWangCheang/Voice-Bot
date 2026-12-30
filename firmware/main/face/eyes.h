#pragma once

#include <stdint.h>


namespace face {

    // 颜色
    constexpr uint16_t BACKGROUND = 0x08E4;
    constexpr uint16_t MINT = 0x5F98;
    constexpr uint16_t WHITE = 0xFFFF;

    // 眼睛中心位置
    constexpr int LEFT_X = 44;
    constexpr int RIGHT_X = 115;
    constexpr int EYE_Y = 51;

    // 眼睛刷新区域
    constexpr int EYE_WIDTH = 24;
    constexpr int EYE_HEIGHT = 48;

    struct EyeShape {
        int arch = 0;
        int slant = 0;
        int glint = 0;
    };

    // 计算眼睛区域内一个像素的颜色
    uint16_t eye_pixel(
        int dx,
        int dy,
        int openness,
        const EyeShape& shape = {}
    );


    
}