from openai import OpenAI
from getpass import getpass

from app.conversation.personality import PERSONALITY


# ========================================
# API Key
# ========================================

api_key = getpass("Enter your OpenAI API Key: ")


# ========================================
# OpenAI Client
# ========================================

client = OpenAI(api_key=api_key)


# ========================================
# Chat with LLM
# ========================================

def chat(message):

    response = client.responses.create(

        model="gpt-6-luna",

        instructions=PERSONALITY,

        input=message,

        reasoning={
            "effort": "none"
        },

        store=False
    )

    return response.output_text


# ========================================
# Terminal Test
# ========================================

if __name__ == "__main__":

    print("Mochi Cat is ready!")

    while True:

        message = input("You: ")

        if message == "exit":
            break

        if not message.strip():
            continue

        reply = chat(message)

        print("Mochi Cat:", reply)