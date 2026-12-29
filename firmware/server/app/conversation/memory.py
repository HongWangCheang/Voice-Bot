import re
from collections import deque

from app.conversation.automatic_memory import comparison_key


def fact_text(text):
    text = re.sub(r"[\s，。！？,.!?]", "", comparison_key(text))
    # 回复常把「我每周…」转述成「你每周…」。
    return re.sub(r"^[我你]的?(?=.{3})", "", text)


class ConversationMemory:

    # 初始化记忆
    def __init__(self, max_turns=10):

        self.history = deque(maxlen=max_turns)


    # 保存一轮完整的对话
    def add(self, user_message, assistant_message, memory_ids=()):

        self.history.append(
            (user_message, assistant_message, tuple(memory_ids))
        )


    # 获取历史对话
    def get_history(self):

        messages = []

        for user, assistant, _ in self.history:

            messages.append({
                "role": "user",
                "content": user
            })

            messages.append({
                "role": "assistant",
                "content": assistant
            })

        return messages


    def discard(self, item):
        # 清理用过旧事实的问答，也覆盖保存前用户刚说过的原句。
        old_text = fact_text(item.content) or item.content
        self.history = deque(
            (
                (user, reply, ids) for user, reply, ids in self.history
                if item.id not in ids
                and old_text not in fact_text(user)
                and old_text not in fact_text(reply)
            ),
            maxlen=self.history.maxlen
        )


    # 清空记忆
    def clear(self):

        self.history.clear()


    # 获取当前记忆的对话轮数
    def count(self):

        return len(self.history)