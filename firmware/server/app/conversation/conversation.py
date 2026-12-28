from time import sleep

from app.speech.speech_to_text import listen
from app.speech.text_to_speech import speak


# ========================================
# Conversation Configuration
# ========================================

LISTEN_SECONDS = 9

AFTER_PLAYBACK_SECONDS = 0.3

# 每次等待约 4 秒
# 3 次约为 12 秒
FOLLOW_UP_ATTEMPTS = 3


# ========================================
# Stop Phrases
# ========================================

STOP_PHRASES = {
    "结束对话",
    "退出对话",
    "停止对话",
    "结束聊天",
    "结束连续对话",
    "退出连续对话",
    "先这样吧",
    "先聊到这里",
    "不聊了",
    "先不聊了",
    "先这样",
    "再见",
    "拜拜",
}


def is_stop_phrase(text):

    # 只匹配整句，避免把“我还不想结束对话”当成退出指令
    phrase = "".join(
        c for c in text if c.isalnum()
    )

    phrase = (
        phrase
        .removeprefix("糯米猫")
        .removesuffix("糯米猫")
    )

    return phrase in STOP_PHRASES


# ========================================
# Continuous Conversation
# ========================================

def run_conversation(
    client,
    chat,
    voice_enabled=True
):

    if not voice_enabled:

        print(
            "当前已静音，请先输入 /unmute，再输入 /chat。"
        )

        return

    print(
        "连续对话已开启。说“结束对话”或按 Ctrl+C 退出。"
    )

    # 第一次保持原来的等待时间
    attempts_left = 1

    try:

        while True:

            print(
                "[Chat] 请说话…",
                flush=True
            )

            message = (
                listen(
                    client,
                    seconds=LISTEN_SECONDS
                ) or ""
            ).strip()

            # ========================================
            # Wait for Speech
            # ========================================

            if not message:

                attempts_left -= 1

                if attempts_left <= 0:

                    print(
                        "[Chat] 没有听到新的内容，"
                        "已结束连续对话。"
                    )

                    return

                print(
                    "[Chat] 还在等你说下一句…",
                    flush=True
                )

                continue

            print("You:", message)

            # ========================================
            # Generate AI Response
            # ========================================

            # 复用原来的 chat，记忆只更新一次
            stopping = is_stop_phrase(message)

            reply = (
                "好，待会儿见。"
                if stopping
                else chat(message)
            )

            if not reply or not reply.strip():

                print(
                    "[Chat] 没有收到回复，"
                    "已结束连续对话。"
                )

                return

            print("Mochi Cat:", reply)

            # ========================================
            # Voice Output
            # ========================================

            try:

                speak(client, reply)

            except Exception as error:

                print(
                    "朗读失败，已结束连续对话：",
                    error
                )

                return

            # ========================================
            # End Conversation
            # ========================================

            if stopping:

                return

            # 每次回答完，都重新给你三次等待机会
            attempts_left = FOLLOW_UP_ATTEMPTS

            # 等 ESP32 播放完毕，再给扬声器留一点消音时间
            sleep(AFTER_PLAYBACK_SECONDS)

    except KeyboardInterrupt:

        print("\n[Chat] 已结束连续对话。")