#include "display.h"
#include "frame.h"
#include "../board_config.h"

#include "driver/gpio.h"
#include "driver/spi_master.h"

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include <cstdio>
#include <initializer_list>

namespace bot_display {

using namespace screen;

static spi_device_handle_t lcd;

static_assert(x_offset >= 0 && x_offset <= 2);
static_assert(y_offset >= 0 && y_offset <= 4);


// 延时
static void wait_ms(int ms)
{
    vTaskDelay(pdMS_TO_TICKS(ms) + 1);
}


// 设置 GPIO 电平
static void level(int pin, bool on)
{
    if (pin >= 0) {
        ESP_ERROR_CHECK(
            gpio_set_level(gpio_num_t(pin), on)
        );
    }
}


// 设置 GPIO 输出模式
static void output(int pin, bool on)
{
    if (pin < 0) return;

    level(pin, on);

    ESP_ERROR_CHECK(
        gpio_set_direction(
            gpio_num_t(pin),
            GPIO_MODE_OUTPUT
        )
    );
}


// 通过 SPI 发送数据
static void send(
    bool data,
    const void* bytes,
    size_t n
)
{
    level(dc_pin, data);

    spi_transaction_t t{};

    t.length = n * 8;
    t.tx_buffer = bytes;

    ESP_ERROR_CHECK(
        spi_device_polling_transmit(lcd, &t)
    );
}


// 发送屏幕控制命令
static void cmd(
    uint8_t op,
    std::initializer_list<uint8_t> args = {}
)
{
    send(false, &op, 1);

    if (args.size()) {
        send(true, args.begin(), args.size());
    }
}


// 初始化屏幕
static void init()
{
    // 初始化 SPI 总线
    spi_bus_config_t bus{};

    for (auto& p : bus.iocfg)
        p = -1;

    bus.sclk_io_num = clock_pin;
    bus.mosi_io_num = data_pin;
    bus.max_transfer_sz = frame::W * 2;

    ESP_ERROR_CHECK(
        spi_bus_initialize(
            SPI2_HOST,
            &bus,
            SPI_DMA_CH_AUTO
        )
    );

    // 配置 SPI 设备
    spi_device_interface_config_t dev{};

    dev.clock_speed_hz = 8000000;
    dev.spics_io_num = cs_pin;
    dev.mode = 0;
    dev.queue_size = 1;
    dev.flags = SPI_DEVICE_HALFDUPLEX;

    ESP_ERROR_CHECK(
        spi_bus_add_device(
            SPI2_HOST,
            &dev,
            &lcd
        )
    );

    // 初始化背光和控制引脚
    output(backlight_pin, !backlight_high);
    output(dc_pin, true);
    output(reset_pin, false);

    wait_ms(20);

    level(reset_pin, true);

    wait_ms(150);

    // ST7735S 软件复位
    cmd(0x01);
    wait_ms(150);

    // 退出休眠
    cmd(0x11);
    wait_ms(150);

    // 设置 RGB565
    cmd(0x3A, {0x05});

    // 设置横屏方向及颜色顺序
    cmd(0x36, {
        uint8_t(
            (rotate_180 ? 0x60 : 0xA0)
            | (bgr ? 8 : 0)
        )
    });

    // 颜色反转设置
    cmd(invert ? 0x21 : 0x20);

    // 正常显示模式
    cmd(0x13);
    wait_ms(10);

    // 开启显示
    cmd(0x29);
    wait_ms(100);
}


void draw_rect(
    int x,
    int y,
    int w,
    int h,
    Pixel pixel,
    int value
)
{
    // 检查参数，防止越界
    if (!lcd || !pixel ||
        w <= 0 || h <= 0 ||
        w > frame::W || h > frame::H ||
        x < 0 || y < 0 ||
        x > frame::W - w ||
        y > frame::H - h)
    {
        return;
    }

    // 像素缓冲区
    alignas(4) static uint8_t buffer[frame::W * 2];

    // 设置绘制区域的 X 坐标
    cmd(0x2A, {
        0,
        uint8_t(x + x_offset),
        0,
        uint8_t(x + x_offset + w - 1)
    });

    const int rows_per_chunk = frame::W / w;

    for (int top = y;
         top < y + h;
         top += rows_per_chunk)
    {
        const int left = y + h - top;

        const int rows =
            left < rows_per_chunk
            ? left
            : rows_per_chunk;

        int n = 0;

        // 生成像素数据
        for (int j = top; j < top + rows; ++j)
        {
            for (int i = x; i < x + w; ++i)
            {
                const uint16_t c = pixel(i, j, value);

                buffer[n++] = uint8_t(c >> 8);
                buffer[n++] = uint8_t(c);
            }
        }

        // 设置绘制区域的 Y 坐标
        cmd(0x2B, {
            0,
            uint8_t(top + y_offset),
            0,
            uint8_t(top + y_offset + rows - 1)
        });

        // 写入像素
        cmd(0x2C);

        send(true, buffer, n);
    }

    // 完成整屏绘制后开启背光
    if (x == 0 && y == 0 &&
        w == frame::W && h == frame::H)
    {
        level(backlight_pin, backlight_high);
    }
}


// 初始化屏幕
bool begin(bool color_test)
{
    if (!wiring_confirmed)
    {
        std::puts("[LCD] Disabled: check board_config.h");
        return false;
    }

    // 防止重复初始化
    if (lcd)
        return true;

    init();

    // 可选的 RGB 测试
    if (color_test)
    {
        for (auto color : {
            frame::RED,
            frame::GREEN,
            frame::BLUE
        })
        {
            draw_rect(
                0,
                0,
                frame::W,
                frame::H,
                [](int, int, int c) {
                    return uint16_t(c);
                },
                color
            );

            wait_ms(1000);
        }

        draw_rect(
            0,
            0,
            frame::W,
            frame::H,
            frame::pattern,
            0
        );

        wait_ms(5000);
    }

    return true;
}

}  // namespace bot_display