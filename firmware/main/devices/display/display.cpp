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

using namespace bot_display;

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


// 绘制一整帧画面
template<class Pixel>
static void draw(Pixel pixel)
{
    // 每次保存一行像素
    alignas(4) static uint8_t row[frame::W * 2];

    // 设置列范围
    cmd(0x2A, {
        0,
        uint8_t(x_offset),
        0,
        uint8_t(x_offset + frame::W - 1)
    });

    for (int y = 0; y < frame::H; ++y) {

        for (int x = 0; x < frame::W; ++x) {

            uint16_t c = pixel(x, y);

            row[2*x] = c >> 8;
            row[2*x+1] = c & 0xFF;
        }

        uint8_t line = y + y_offset;

        // 设置当前行
        cmd(0x2B, {
            0, line, 0, line
        });

        // 开始写入像素
        cmd(0x2C);

        send(true, row, sizeof(row));
    }
}


// 屏幕测试入口
void run_test()
{
    if (!wiring_confirmed) {

        std::puts(
            "[LCD] Disabled: check board_config.h"
        );

        return;
    }

    init();

    // 依次显示红绿蓝
    for (auto color : {
        frame::RED,
        frame::GREEN,
        frame::BLUE
    }) {

        draw([color](int, int) {
            return color;
        });

        level(backlight_pin, backlight_high);

        wait_ms(1000);
    }

    // 显示测试图案
    draw(frame::pattern);

    wait_ms(5000);

    // 显示糯米猫表情
    draw(frame::face);

    std::puts("[LCD] Face sent");
}

}