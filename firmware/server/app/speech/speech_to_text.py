import io
import wave

from array import array
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path

from app.speech.text_to_speech import ESP_IP, ESP_PORT


# ==========================================
# Configuration
# ==========================================

SAMPLE_RATE = 16000
SAMPLE_WIDTH = 2
CHANNELS = 1

DEFAULT_RECORD_SECONDS = 5
MAX_RECORD_SECONDS = 9

VAD_ENABLED = True

STT_MODEL = "gpt-transcribe"

MIC_KEY_PATH = (
    Path(__file__).resolve().parents[2] / ".mic_key"
)


# ==========================================
# ESP32 Microphone
# ==========================================

def record_pcm(
    seconds=DEFAULT_RECORD_SECONDS,
    vad=False
):
    """从 ESP32 麦克风获取 PCM 音频数据。"""

    if (
        type(seconds) is not int
        or not 1 <= seconds <= MAX_RECORD_SECONDS
    ):
        raise ValueError(
            "录音时间必须是 1 到 9 秒"
        )

    maximum_bytes = (
        SAMPLE_RATE
        * SAMPLE_WIDTH
        * CHANNELS
        * seconds
    )

    print("[Microphone] Connecting to ESP32...")

    try:
        # 读取麦克风连接密钥
        key = MIC_KEY_PATH.read_text().strip()

        headers = {
            "X-Mochi-Key": key,
            "X-Seconds": str(seconds),
        }

        # 开启自动语音检测
        if vad:
            headers["X-VAD"] = "1"

        with closing(
            HTTPConnection(
                ESP_IP,
                ESP_PORT,
                timeout=seconds + 7
            )
        ) as connection:

            connection.request(
                "POST",
                "/record",
                body=b"",
                headers=headers,
            )

            if vad:
                print("[VAD] 自动语音检测已请求")
                print(
                    "[Microphone] 请等半秒后说话...",
                    flush=True
                )
            else:
                print(
                    f"[Microphone] 固定录音 {seconds} 秒",
                    flush=True
                )

            with connection.getresponse() as response:

                # 检查 HTTP 状态码
                if response.status != 200:

                    detail = response.read(128).decode(
                        errors="replace"
                    ).strip()

                    raise RuntimeError(
                        f"ESP32 HTTP {response.status} "
                        f"{detail}"
                    )

                # 确认 ESP32 已经支持 VAD
                if vad and (
                    response.getheader("X-VAD") != "1"
                    or not response.chunked
                ):
                    raise RuntimeError(
                        "ESP32 未确认 VAD 支持，请检查固件版本"
                    )

                # 接收 PCM 数据
                pcm = response.read(
                    maximum_bytes + 1
                )

    except FileNotFoundError as exc:
        raise RuntimeError(
            "找不到 server/.mic_key"
        ) from exc

    except (OSError, HTTPException) as exc:
        raise RuntimeError(
            f"ESP32 录音连接失败：{exc}"
        ) from exc

    # ==========================================
    # No speech detected
    # ==========================================

    if vad and not pcm:
        print("[VAD] 没有检测到说话")
        print("[VAD] 已取消本次语音识别")

        return b""

    # ==========================================
    # Validate PCM data
    # ==========================================

    if len(pcm) > maximum_bytes:
        raise RuntimeError(
            "收到的音频超过最大录音长度"
        )

    # 每个 10ms 音频帧为 320 字节
    if len(pcm) % 320 != 0:
        raise RuntimeError(
            f"音频数据不完整，共 {len(pcm)} 字节"
        )

    if not vad and len(pcm) != maximum_bytes:
        raise RuntimeError(
            f"固定录音长度异常，"
            f"收到 {len(pcm)} 字节，"
            f"预期 {maximum_bytes} 字节"
        )

    if not any(pcm):
        raise RuntimeError(
            "麦克风数据全为 0，请检查麦克风"
        )

    # ==========================================
    # Audio information
    # ==========================================

    duration = len(pcm) / (
        SAMPLE_RATE
        * SAMPLE_WIDTH
        * CHANNELS
    )

    samples = array("h", pcm)

    peak = max(
        map(abs, samples),
        default=0
    )

    print("[Microphone] Recording finished")
    print(f"[Microphone] Duration: {duration:.2f}s")
    print(f"[Microphone] Size: {len(pcm)} bytes")
    print(f"[Microphone] Peak: {peak}")

    return pcm


# ==========================================
# PCM to WAV
# ==========================================

def pcm_to_wav(
    pcm: bytes,
    sample_rate=SAMPLE_RATE
) -> bytes:
    """将 PCM 音频转换成 WAV 格式。"""

    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as wav_file:

        wav_file.setnchannels(CHANNELS)

        wav_file.setsampwidth(SAMPLE_WIDTH)

        wav_file.setframerate(sample_rate)

        wav_file.writeframes(pcm)

    return buffer.getvalue()


# ==========================================
# OpenAI Speech to Text
# ==========================================

def transcribe_pcm(
    client,
    pcm: bytes,
    sample_rate=SAMPLE_RATE
):
    """使用 OpenAI 将 PCM 音频转换成文字。"""

    if not pcm:
        return ""

    print("[STT] 正在识别语音...")

    wav_data = pcm_to_wav(
        pcm,
        sample_rate
    )

    result = client.audio.transcriptions.create(
        model=STT_MODEL,

        file=(
            "voice.wav",
            wav_data,
            "audio/wav"
        ),

        extra_body={
            "languages": [
                "zh",
                "en"
            ],

            "keywords": [
                "糯米猫",
                "Mochi Cat",
                "ESP32",
                "OpenAI"
            ]
        },

        timeout=30
    )

    text = (result.text or "").strip()

    if not text:
        print("[STT] 没有识别到有效文字")
        return ""

    print("[STT] 语音识别完成")

    return text


# ==========================================
# Main voice input
# ==========================================

def listen(
    client,
    seconds=DEFAULT_RECORD_SECONDS
):
    """录音、自动检测语音结束、转换文字。"""

    pcm = record_pcm(
        seconds=seconds,
        vad=VAD_ENABLED
    )

    if not pcm:
        return ""

    text = transcribe_pcm(
        client,
        pcm,
        SAMPLE_RATE
    )

    return text


# ==========================================
# Local microphone test
# ==========================================

if __name__ == "__main__":

    print("================================")
    print("   Mochi Cat Microphone Test")
    print("================================")

    try:
        audio = record_pcm(
            seconds=9,
            vad=True
        )

        if audio:
            print("[TEST] 麦克风录音成功")
        else:
            print("[TEST] 没有检测到说话")

    except (RuntimeError, ValueError) as error:
        print(f"[ERROR] {error}")