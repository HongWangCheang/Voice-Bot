from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from time import sleep

from app.speech.text_to_speech import ESP_IP, ESP_PORT


# ========================================
# Wake Word Configuration
# ========================================

KEY_FILE = (
    Path(__file__).resolve().parents[2]
    / ".mic_key"
)


# ========================================
# Check Wake Word Status
# ========================================

def poll(conn, key, action):

    conn.request(
        "POST",
        "/wake",
        body=b"",
        headers={
            "X-Mochi-Key": key,
            "X-Wake": action,
        }
    )

    response = conn.getresponse()

    body = response.read(96)

    if response.status == 403:

        raise RuntimeError(
            "请核对 server/.mic_key 与固件的 MIC_KEY。"
        )

    if response.status == 404:

        raise RuntimeError(
            "ESP32 没有 /wake 接口，请检查固件和 IP。"
        )

    if response.status != 200:

        raise RuntimeError(
            f"唤醒接口 HTTP {response.status}，"
            "请检查 ESP32 日志。"
        )

    return body


# ========================================
# Wait for Wake Word
# ========================================

def wait_for_wake(*, on_idle=None):

    key = KEY_FILE.read_text(
        encoding="utf-8"
    ).strip()

    if not key:

        raise RuntimeError(
            "server/.mic_key 为空。"
        )

    print(
        "[Wake] 等待“你好小猫”，"
        "按 Ctrl+C 退出。"
    )

    try:

        with closing(
            HTTPConnection(
                ESP_IP,
                ESP_PORT,
                timeout=6
            )
        ) as conn:

            def pause_for_reminder():
                # 板端释放麦克风之前会拒绝 /play，必须等到 OFF。
                try:
                    for _ in range(3):
                        state = poll(conn, key, "stop")
                        if state == b"OFF":
                            return
                        if state != b"STOPPING":
                            break
                        sleep(0.1)
                    raise RuntimeError("未能暂停唤醒监听。")
                finally:
                    # 播报期间旧连接可能已超时。下一次 poll 重新连接并恢复监听。
                    conn.close()

            while True:

                status = poll(
                    conn,
                    key,
                    "poll"
                )

                if status == b"WAKE":

                    return

                if status != b"WAIT":

                    raise RuntimeError(
                        "唤醒接口返回了未知状态。"
                    )

                if on_idle is not None:
                    on_idle(before_play=pause_for_reminder)

                sleep(0.35)

    except KeyboardInterrupt:

        try:

            with closing(
                HTTPConnection(
                    ESP_IP,
                    ESP_PORT,
                    timeout=1
                )
            ) as conn:

                if poll(conn, key, "stop") != b"OFF":

                    print(
                        "[Wake] 麦克风正在停止，请稍等。"
                    )

        except (
            HTTPException,
            OSError,
            RuntimeError
        ):

            print(
                "[Wake] 未收到停止确认，"
                "等待板端自动停止。"
            )

        raise