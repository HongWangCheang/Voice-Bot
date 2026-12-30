"""把当前对话中的情绪线索映射成糯米猫的回应方式和朗读语气。"""

from dataclasses import dataclass
from json import JSONDecodeError, loads
from time import monotonic


@dataclass(frozen=True)
class Mood:
    name: str
    guidance: str
    voice: str | None = None
    allow_suggestion: bool = False
    expression: str = "neutral"


MOODS = {
    "neutral": Mood(
        "平静",
        "日常交流、情绪不明或已经平复。自然回应当前话题，直接回答具体问题。",
        allow_suggestion=True,
    ),
    "happy": Mood(
        "雀跃",
        "用户开心、兴奋或分享好消息。一起高兴，回应让用户开心的具体细节，避免夸张吹捧。",
        "声音明亮，带一点笑意，节奏轻快自然，不要尖叫或刻意卖萌。",
        allow_suggestion=True,
        expression="happy",
    ),
    "sad": Mood(
        "温柔陪伴",
        "用户难过、失落或委屈。先接住具体的感受，给倾诉留空间，别急着劝开心。",
        "轻柔、温暖，稍慢一些，句间自然停顿，不要故作悲伤。",
        expression="comfort",
    ),
    "anxious": Mood(
        "安抚",
        "用户担心、紧张或害怕。先回应担忧，必要时给一个可做的小步骤，不作保证。",
        "声音温和稳定，节奏均匀，短句之间留一点停顿，不要催促。",
        expression="soothe",
    ),
    "angry": Mood(
        "沉稳",
        "用户生气。尊重不满，不煽动对立。若是你出错，简短承认并直接修正。",
        "声音平和克制，语速适中，吐字清楚，不调侃，不模仿怒气。",
        expression="calm",
    ),
    "frustrated": Mood(
        "耐心鼓励",
        "用户烦躁、受挫或遇到困难。理解卡住的地方，用户求助时先给出最有用的一步。",
        "亲切而有耐心，略放慢语速，语气坚定，避免说教。",
        expression="encourage",
    ),
    "tired": Mood(
        "轻声陪伴",
        "用户疲惫、困倦。简短轻声地回应，减少追问，避免反复提醒休息。",
        "声音轻一些，语速稍慢，句尾放松，保持清晰，不用耳语。",
        expression="sleepy",
    ),
    "lonely": Mood(
        "暖心陪伴",
        "用户孤单或想找人聊天。温暖地陪聊，尊重现实中的人际关系，不暗示排他依赖。",
        "使用亲切、柔和的日常聊天语气，节奏舒缓，像在认真倾听。",
        expression="warm",
    ),
}

NEUTRAL = MOODS["neutral"]
EXPRESSION_CODES = frozenset(mood.expression for mood in MOODS.values())
CARRY_SECONDS = 180

# 在同一次对话请求里生成情绪判断和回复。只有 reply 的正文可以朗读或进入历史。
REPLY_FORMAT = {
    "format": {
        "type": "json_schema",
        "name": "mochi_reply",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "emotion": {"type": "string", "enum": [*MOODS, "follow_up"]},
                "reply": {"type": "string"},
            },
            "required": ["emotion", "reply"],
            "additionalProperties": False,
        },
    }
}

GUIDE = """
根据当前用户的文字判断情绪并选择回应方式。输出 JSON 对象，emotion 是情绪代码，reply 是自然的对话正文。
先理解否定、转折、反讽和引用。不要把他人的情绪、例句、过去的经历或检索的记忆当成用户现在的情绪。
用户纠正、表示好转或转移话题时，以新消息为准。线索不足时选 neutral。
用户明确希望直接解决问题时优先完成任务。不要给用户贴标签、作诊断、声称听到了语调或看到表情。
正文不要出现内部代码、情绪判定过程、舞台动作或朗读指令。
""" + "\n".join(f"{key}（{mood.name}）{mood.guidance}" for key, mood in MOODS.items())


class EmotionSystem:
    """只保存本次会话的回应状态。一次含糊的续聊不会延长状态有效期。"""

    def __init__(self):
        self.reset()

    def reset(self):
        self._mood = NEUTRAL
        self._expires = 0.0
        self._can_carry = False

    @property
    def current(self):
        return self._mood if monotonic() < self._expires else NEUTRAL

    def instructions(self):
        previous = self.current
        if not self._can_carry or previous is NEUTRAL:
            return GUIDE + "\n本轮独立判断，不使用 follow_up。"
        return (
            GUIDE + f"\n上一轮你的回应状态是{previous.name}。"
            "仅当用户明确延续同一话题且没表达新的情绪时，选 follow_up，"
            "轻微延续上一轮的语气，不要重复安慰。"
        )

    def finish(self, output):
        # 先取出有效正文，再更新状态，避免把损坏的响应当作朗读内容。
        output = output.strip()
        if output.startswith(("```json\n", "```\n")) and output.endswith("```"):
            output = output.split("\n", 1)[1][:-3].strip()
        try:
            data = loads(output)
        except JSONDecodeError as error:
            # 兼容直接返回普通文本的服务。结构化数据损坏时不朗读字段名。
            if (
                output and not output.startswith(("{", "[", "```", '"'))
                and '"emotion"' not in output and '"reply"' not in output
            ):
                self.reset()
                return output
            raise RuntimeError("未收到完整的情绪和回复数据。") from error

        if not isinstance(data, dict) or not isinstance(data.get("reply"), str):
            raise RuntimeError("未收到有效的回复正文。")
        reply = data["reply"].strip()
        if not reply:
            raise RuntimeError("回复正文为空。")

        signal = data.get("emotion")
        if signal == "follow_up":
            if not self._can_carry or self.current is NEUTRAL:
                self.reset()
            self._can_carry = False
        else:
            self._mood = MOODS.get(signal, NEUTRAL) if isinstance(signal, str) else NEUTRAL
            self._can_carry = self._mood is not NEUTRAL
            self._expires = monotonic() + CARRY_SECONDS

        return reply
