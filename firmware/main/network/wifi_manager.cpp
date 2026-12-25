#include "wifi_manager.h"

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "esp_wifi_default.h"
#include "nvs_flash.h"

#include <atomic>
#include <cstring>

namespace wifi_manager {

namespace {

// 日志名称
constexpr char TAG[] = "mochi_wifi";

// 断线后等待 5 秒，单位为微秒
constexpr uint64_t RETRY_US = 5'000'000;

// 当前连接状态
std::atomic<bool> connected{false};

// 网络接口
esp_netif_t* station = nullptr;

// 重连定时器
esp_timer_handle_t retry_timer = nullptr;

// 事件监听器
esp_event_handler_instance_t wifi_handler = nullptr;
esp_event_handler_instance_t ip_handler = nullptr;


// ========================================
// 安排重新连接
// ========================================

void retry_later()
{
    connected.store(false);

    ESP_LOGW(TAG, "Retrying in 5 seconds...");

    const esp_err_t err = esp_timer_start_once(
        retry_timer,
        RETRY_US
    );

    // 定时器已经启动时，无需重复启动
    if (err != ESP_OK &&
        err != ESP_ERR_INVALID_STATE)
    {
        ESP_LOGE(
            TAG,
            "Timer error: %s",
            esp_err_to_name(err)
        );
    }
}


// ========================================
// 连接 Wi-Fi
// ========================================

void connect_now(void*)
{
    if (connected.load())
    {
        return;
    }

    ESP_LOGI(TAG, "Connecting...");

    const esp_err_t err = esp_wifi_connect();

    if (err != ESP_OK)
    {
        ESP_LOGW(
            TAG,
            "Connection failed: %s",
            esp_err_to_name(err)
        );

        retry_later();
    }
}


// ========================================
// 处理 Wi-Fi 和 IP 事件
// ========================================

void on_event(
    void*,
    esp_event_base_t base,
    int32_t id,
    void* data
)
{
    if (base == WIFI_EVENT)
    {
        switch (id)
        {
            // Wi-Fi 启动
            case WIFI_EVENT_STA_START:
            {
                ESP_LOGI(TAG, "Wi-Fi started");

                connect_now(nullptr);
                break;
            }

            // 已连接路由器，等待 IP
            case WIFI_EVENT_STA_CONNECTED:
            {
                esp_timer_stop(retry_timer);

                ESP_LOGI(TAG, "Waiting for IPv4...");
                break;
            }

            // Wi-Fi 断开连接
            case WIFI_EVENT_STA_DISCONNECTED:
            {
                const auto* info =
                    static_cast<
                        const wifi_event_sta_disconnected_t*
                    >(data);

                if (info)
                {
                    ESP_LOGW(
                        TAG,
                        "Disconnected, reason=%d",
                        static_cast<int>(info->reason)
                    );
                }

                retry_later();
                break;
            }

            // Wi-Fi 停止
            case WIFI_EVENT_STA_STOP:
            {
                connected.store(false);

                esp_timer_stop(retry_timer);
                break;
            }

            default:
                break;
        }
    }

    else if (base == IP_EVENT)
    {
        // 成功获取 IP 地址
        if (id == IP_EVENT_STA_GOT_IP)
        {
            const auto* event =
                static_cast<const ip_event_got_ip_t*>(
                    data
                );

            if (!event || event->esp_netif != station)
            {
                return;
            }

            connected.store(true);

            esp_timer_stop(retry_timer);

            ESP_LOGI(
                TAG,
                "Got IP: " IPSTR,
                IP2STR(&event->ip_info.ip)
            );
        }

        // IP 地址失效
        else if (id == IP_EVENT_STA_LOST_IP)
        {
            connected.store(false);

            ESP_LOGW(TAG, "Lost IP address");
        }
    }
}

} // namespace


// ========================================
// 初始化并启动 Wi-Fi
// ========================================

esp_err_t start(
    const char* ssid,
    const char* password
)
{
    // 检查参数
    if (!ssid || !password || ssid[0] == '\0')
    {
        return ESP_ERR_INVALID_ARG;
    }

    // 防止重复初始化
    if (station != nullptr)
    {
        return ESP_ERR_INVALID_STATE;
    }

    wifi_config_t config{};

    const size_t ssid_len = std::strlen(ssid);
    const size_t password_len = std::strlen(password);

    // 检查名称和密码长度
    if (ssid_len > sizeof(config.sta.ssid) ||
        password_len > sizeof(config.sta.password))
    {
        return ESP_ERR_INVALID_SIZE;
    }

    // 写入 Wi-Fi 名称
    std::memcpy(
        config.sta.ssid,
        ssid,
        ssid_len
    );

    // 写入 Wi-Fi 密码
    std::memcpy(
        config.sta.password,
        password,
        password_len
    );

    // 初始化 NVS
    esp_err_t err = nvs_flash_init();

    if (err != ESP_OK)
    {
        ESP_LOGE(
            TAG,
            "NVS init failed: %s",
            esp_err_to_name(err)
        );

        return err;
    }

    // 初始化网络接口
    err = esp_netif_init();

    if (err != ESP_OK)
    {
        return err;
    }

    // 创建默认事件循环
    err = esp_event_loop_create_default();

    if (err != ESP_OK &&
        err != ESP_ERR_INVALID_STATE)
    {
        return err;
    }

    // 创建 Wi-Fi Station 接口
    station = esp_netif_create_default_wifi_sta();

    if (!station)
    {
        return ESP_ERR_NO_MEM;
    }

    // 初始化 Wi-Fi 驱动
    wifi_init_config_t init_config =
        WIFI_INIT_CONFIG_DEFAULT();

    err = esp_wifi_init(&init_config);

    if (err != ESP_OK)
    {
        esp_netif_destroy_default_wifi(station);
        station = nullptr;

        return err;
    }

    // 创建重连定时器
    esp_timer_create_args_t timer_args{};

    timer_args.callback = connect_now;
    timer_args.name = "wifi_retry";

    err = esp_timer_create(
        &timer_args,
        &retry_timer
    );

    // 注册 Wi-Fi 事件
    if (err == ESP_OK)
    {
        err = esp_event_handler_instance_register(
            WIFI_EVENT,
            ESP_EVENT_ANY_ID,
            on_event,
            nullptr,
            &wifi_handler
        );
    }

    // 注册 IP 事件
    if (err == ESP_OK)
    {
        err = esp_event_handler_instance_register(
            IP_EVENT,
            ESP_EVENT_ANY_ID,
            on_event,
            nullptr,
            &ip_handler
        );
    }

    // Wi-Fi 驱动配置保存在 RAM
    if (err == ESP_OK)
    {
        err = esp_wifi_set_storage(
            WIFI_STORAGE_RAM
        );
    }

    // 设置为客户端模式
    if (err == ESP_OK)
    {
        err = esp_wifi_set_mode(WIFI_MODE_STA);
    }

    // 加载 Wi-Fi 配置
    if (err == ESP_OK)
    {
        err = esp_wifi_set_config(
            WIFI_IF_STA,
            &config
        );
    }

    // 启动 Wi-Fi
    if (err == ESP_OK)
    {
        err = esp_wifi_start();
    }

    // 初始化失败时释放资源
    if (err != ESP_OK)
    {
        if (ip_handler)
        {
            esp_event_handler_instance_unregister(
                IP_EVENT,
                ESP_EVENT_ANY_ID,
                ip_handler
            );

            ip_handler = nullptr;
        }

        if (wifi_handler)
        {
            esp_event_handler_instance_unregister(
                WIFI_EVENT,
                ESP_EVENT_ANY_ID,
                wifi_handler
            );

            wifi_handler = nullptr;
        }

        if (retry_timer)
        {
            esp_timer_stop(retry_timer);
            esp_timer_delete(retry_timer);

            retry_timer = nullptr;
        }

        esp_wifi_deinit();

        esp_netif_destroy_default_wifi(station);

        station = nullptr;
        connected.store(false);

        return err;
    }

    return ESP_OK;
}


// ========================================
// 查询是否已经获得 IP 地址
// ========================================

bool is_connected()
{
    return connected.load();
}

} // namespace wifi_manager