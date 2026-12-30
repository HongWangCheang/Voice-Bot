from time import sleep

from app.speech.speech_to_text import listen
from app.speech.text_to_speech import speak
from app.speech.wake_word import wait_for_wake


LISTEN_SECONDS = 9

AFTER_PLAYBACK_SECONDS = 0.3


STOP_PHRASES = {
    "结束对话", "退出对话", "停止对话", "结束聊天",
    "结束连续对话", "退出连续对话", "先这样吧", "先聊到这里",
    "不聊了", "先不聊了", "先这样", "再见", "拜拜",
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


def run_conversation(
    client,
    chat,
    voice_enabled=True,
    on_end=None,
    *,
    speak_reply=None,
    on_idle=None
):

    if not voice_enabled:

        print(
            "当前已静音，请先输入 /unmute，再输入 /chat。"
        )

        return False

    print(
        "连续对话已开启。"
        "说“结束对话”或按 Ctrl+C 退出。"
    )

    try:

        while True:

            if on_idle is not None:
                on_idle()

            print("[Chat] 请说话…")

            message = (
                listen(
                    client,
                    seconds=LISTEN_SECONDS
                ) or ""
            ).strip()

            if not message:

                print(
                    "[Chat] 没听清，已结束连续对话。"
                )

                return True

            print("You:", message)

            # 复用原来的 chat，记忆只更新一次
            stopping = is_stop_phrase(message)

            reply = (
                "好，待会儿见。"
                if stopping
                else chat(message)
            )

            if not reply or not reply.strip():

                print(
                    "[Chat] 没有收到回复，已结束连续对话。"
                )

                return False

            print("Mochi Cat:", reply)

            try:

                # 告别语使用默认语气，不继承上一轮的情绪。
                speaker = speak if stopping or speak_reply is None else speak_reply
                speaker(client, reply)

            except Exception as error:

                print(
                    "朗读失败，已结束连续对话：",
                    error
                )

                return False

            if stopping:

                return True

            # 等 ESP32 播放完毕，再给扬声器留一点消音时间
            sleep(AFTER_PLAYBACK_SECONDS)

    except KeyboardInterrupt:

        print("\n[Chat] 已结束连续对话。")

        return False

    finally:

        if on_end is not None:
            on_end()


# ========================================
# Wake Word Mode
# ========================================

def run_wake_mode(
    client,
    chat,
    voice_enabled=True,
    on_end=None,
    *,
    speak_reply=None,
    on_idle=None
):

    if not voice_enabled:

        print(
            "请先输入 /unmute，再输入 /wake。"
        )

        return

    try:

        while True:

            wait_for_wake(on_idle=on_idle)

            print("[Wake] 已唤醒。")

            try:

                speak(client, "我在呀。")

            except Exception as error:

                print(
                    "唤醒回应播放失败：",
                    error
                )

                return

            sleep(AFTER_PLAYBACK_SECONDS)

            if not run_conversation(
                client,
                chat,
                voice_enabled,
                on_end=on_end,
                speak_reply=speak_reply,
                on_idle=on_idle
            ):

                return

            sleep(AFTER_PLAYBACK_SECONDS)

    except KeyboardInterrupt:

        print("\n[Wake] 已退出语音唤醒。")