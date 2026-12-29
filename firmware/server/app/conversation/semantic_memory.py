"""为普通聊天补充语义检索线索。只从已保存的原文中选取记忆。"""

import re

from app.conversation.automatic_memory import OPT_OUT, PRIVATE, extract_fact
from app.conversation.memory_search import normalize


# 从用户的意图关联到记忆中可能出现的事物，常见场景无需调用模型。
INTENT_PATTERNS = (
    (r"提提?神|醒脑|保持清醒|赶走困意|\b(?:pick[ -]me[ -]up|stay awake|caffeine)\b",
     r"咖啡|美式|拿铁|冷萃|摩卡|卡布奇诺|浓缩|浓茶|红茶|绿茶|抹茶|\b(?:coffee|americano|latte|espresso|tea)\b"),
    (r"喝点?什么|买点喝的|想喝点|解渴|口渴|\b(?:thirsty|something to drink)\b",
     r"喝|饮料|咖啡|美式|拿铁|果汁|气泡水|奶茶|豆浆|\b(?:drink|coffee|juice|tea)\b"),
    (r"吃点?什么|点什么外卖|想点外卖|肚子饿|\b(?:hungry|what to eat)\b",
     r"爱吃|喜欢吃|不吃|忌口|口味|过敏|早餐|午餐|晚餐|外卖|\b(?:eat|food|breakfast|lunch|dinner)\b"),
    (r"锻炼|运动|健身|活动一下|活动身体|\b(?:exercise|work ?out|fitness)\b",
     r"健身|跑步|游泳|骑行|瑜伽|力量训练|打球|篮球|羽毛球|网球|足球|\b(?:gym|running|jogging|swimming|cycling|yoga)\b"),
    (r"听点什么|听歌|放首歌|放点音乐|歌单|\b(?:playlist|music)\b",
     r"爱听|喜欢听|歌曲|歌手|音乐|乐队|摇滚|爵士|民谣|\b(?:music|listen|band|jazz|rock)\b"),
    (r"看部电影|看什么电影|追剧|片单|\b(?:movie|film|what to watch)\b",
     r"电影|电视剧|动漫|动画片|纪录片|科幻片|喜剧|\b(?:movie|film|anime|documentary)\b"),
    (r"读点什么|想看书|书单|阅读推荐|\b(?:what to read|book recommendation)\b",
     r"喜欢读|看书|读书|阅读|小说|作家|\b(?:books?|novels?|reading)\b"),
    (r"失眠|睡不着|早点休息|作息|熬夜|\b(?:insomnia|bedtime|can't sleep)\b",
     r"入睡|睡觉|睡前|起床|熬夜|作息|\b(?:sleep|bedtime|wake up)\b"),
)
INTENTS = tuple((re.compile(cue), re.compile(topic)) for cue, topic in INTENT_PATTERNS)

RECALL_CUE = re.compile(
    r"还记得|我(?:的|想|要|该|能|平时|以前|之前|准备|打算|适合|喜欢|通常|一般|经常)|"
    r"想(?:找|去|买|选|学|试|换|做)|打算|给我|帮我|推荐|建议|适合我|有什么安排|"
    r"怎么选|选哪个|去哪|带什么|买什么|适合什么|"
    r"\b(?:my|for me|should i|can i|i want|i need|i usually|recommend|suggest|remember)\b"
)
GENERIC = {
    "喜欢", "偏好", "习惯", "个人", "用户", "什么", "之前", "经常", "推荐", "安排",
    "记忆", "信息", "like", "love", "prefer", "my", "usually", "user", "favorite",
}


def needs_expansion(query):
    text = normalize(query).strip()
    return (
        3 <= len(text) <= 240
        and not text.startswith("/")
        and not PRIVATE.search(text)
        and not OPT_OUT.search(text)
        and bool(RECALL_CUE.search(text))
        and not extract_fact(query)
    )


def parse_hints(output):
    # 模型只能给出短语。限制数量和字符，按字面匹配，不执行模型生成的表达式。
    hints = []
    for value in re.split(r"[\n,，、;；]", normalize(output)):
        term = value.strip(" \t.。\"'")
        if term in GENERIC or term in hints or term.isdigit():
            continue
        if not re.fullmatch(r"[\u3400-\u9fffa-z0-9][\u3400-\u9fffa-z0-9 +#-]{1,23}", term):
            continue
        hints.append(term)
        if len(hints) == 6:
            break
    return hints


def semantic_bonus(query, hints=()):
    text = normalize(query)
    if text.startswith("/") or OPT_OUT.search(text) or PRIVATE.search(text):
        return None
    topics = [topic for cue, topic in INTENTS if cue.search(text)]
    terms = [
        re.compile(r"(?<![a-z0-9])" + re.escape(term) + r"(?![a-z0-9])")
        if term.isascii() else re.compile(re.escape(term))
        for term in hints
    ]
    if not topics and not terms:
        return None

    def score(content, category):
        if PRIVATE.search(content) or category == "个人资料":
            return 0
        matches = sum(bool(topic.search(content)) for topic in topics)
        matches += sum(bool(term.search(content)) for term in terms)
        if not matches:
            return 0
        return 2 * min(matches, 3) + int(category in ("偏好", "习惯"))

    return score
