from collections import deque


class ConversationMemory:

    # 初始化记忆
    def __init__(self, max_turns=10):

        self.history = deque(maxlen=max_turns)


    # 保存一轮完整的对话
    def add(self, user_message, assistant_message):

        self.history.append(
            (user_message, assistant_message)
        )


    # 获取历史对话
    def get_history(self):

        messages = []

        for user, assistant in self.history:

            messages.append({
                "role": "user",
                "content": user
            })

            messages.append({
                "role": "assistant",
                "content": assistant
            })

        return messages


    # 清空记忆
    def clear(self):

        self.history.clear()


    # 获取当前记忆的对话轮数
    def count(self):

        return len(self.history)