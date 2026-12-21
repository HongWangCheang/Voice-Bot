#pragma once

namespace screen {

    constexpr bool wiring_confirmed = true;

    constexpr int clock_pin = 21;       
    constexpr int data_pin = 47;        
    constexpr int reset_pin = 45;       
    constexpr int dc_pin = 40;          
    constexpr int cs_pin = 41;          
    constexpr int backlight_pin = 42;

    constexpr bool backlight_high = true;


    constexpr bool rotate_180 = false;
    constexpr bool bgr = false;
    constexpr bool invert = false;

    constexpr int x_offset = 0;
    constexpr int y_offset = 0;
}