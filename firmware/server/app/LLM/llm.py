from openai import OpenAI, OpenAIError
from getpass import getpass
from http.client import HTTPException

from app.conversation.personality import PERSONALITY
from app.conversation.memory import ConversationMemory
from app.conversation.conversation import run_conversation

from app.speech.speech_to_text import listen
from app.speech.text_to_speech import speak

from app.conversation.conversation import (
    run_conversation,
    run_wake_mode
)


# ========================================
# API Key
# ========================================

api_key = getpass("Enter your OpenAI API Key: ")


# ========================================
# OpenAI Client
# ========================================

client = OpenAI(api_key=api_key)


# ========================================
# Conversation Memory
# ========================================

memory = ConversationMemory(max_turns=10)


# ========================================
# Chat with LLM
# ========================================

def chat(message):

    messages = list(memory.get_history())

    messages.append({
        "role": "user",
        "content": message
    })

    response = client.responses.create(

        model="gpt-6-luna",

        instructions=PERSONALITY,

        input=messages,

        reasoning={
            "effort": "none"
        },

        store=False
    )

    reply = response.output_text.strip()

    if response.status != "completed" or not reply:
        raise RuntimeError("Incomplete response")

    memory.add(message, reply)

    return reply


# ========================================
# Terminal Test
# ========================================

if __name__ == "__main__":

    voice_enabled = True

    print("Mochi Cat is ready!")
    print("糯米猫使用 AI 合成语音。")

    print("/voice  - Voice input")
    print("/chat   - Continuous voice chat")
    print("/wake   - Wake word mode")
    print("/mute   - Disable voice output")
    print("/unmute - Enable voice output")
    print("/memory - Check memory")
    print("/reset  - Clear memory")
    print("/exit   - Exit")

    while True:

        message = input("\nYou: ").strip()

        # Ignore empty messages
        if not message:
            continue

        # Exit
        if message in ("exit", "/exit"):
            break

        # ========================================
        # Voice Output Control
        # ========================================

        if message in ("/mute", "/unmute"):

            voice_enabled = message == "/unmute"

            if voice_enabled:
                print("Voice enabled.")
            else:
                print("Voice disabled.")

            continue

        # ========================================
        # Clear Memory
        # ========================================

        if message == "/reset":

            memory.clear()

            print("Memory cleared.")

            continue

        # ========================================
        # Check Memory
        # ========================================

        if message == "/memory":

            print("Memory count:", memory.count())

            for item in memory.get_history():

                print(
                    item["role"],
                    ":",
                    item["content"]
                )

            continue

        try:

            # ========================================
            # Voice Input
            # ========================================

            if message == "/wake":

                run_wake_mode(
                    client,
                    chat,
                    voice_enabled
                )

                continue

            if message == "/chat":

                run_conversation(
                    client,
                    chat,
                    voice_enabled
                )

                continue

            if message == "/voice":

                message = listen(
                    client,
                    seconds=5
                )

                if not message:

                    print("没有识别到文字，请重新输入 /voice")

                    continue

                print("You:", message)

            # ========================================
            # Generate AI Response
            # ========================================

            reply = chat(message)

            print("Mochi Cat:", reply)

            # ========================================
            # Voice Output
            # ========================================

            if voice_enabled:

                try:

                    speak(client, reply)

                except Exception as error:

                    print(
                        "朗读失败，文字回复已保留：",
                        error
                    )

        except (
            OpenAIError,
            HTTPException,
            OSError,
            RuntimeError,
            ValueError
        ) as error:

            print("处理失败：", error)