#pragma once

#include <stdint.h>

namespace face {

    class Blink {

    public:

        // 计算当前眼睛的张开程度
        int openness(int64_t now_ms);

    private:

        // 下一次眨眼的时间
        int64_t next_ms_ = -1;

    };

}