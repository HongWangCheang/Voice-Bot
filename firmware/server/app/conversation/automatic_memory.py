"""只从这一轮用户自己的陈述里挑选一条值得询问的长期记忆。"""

import re
from datetime import date, timedelta

from app.conversation.memory_search import normalize


OPT_OUT = re.compile(
    r"(?:别|不必|不要|不需要|不用|不想|不许|禁止).{0,8}(?:记|存|记录)|"
    r"保密|隐私|不留记录|(?:don't|do not|never) (?:save|store|record|remember)"
)
# 跳过提问、引述、假设、临时情况和脱离上下文就无法理解的指代。
SKIP = re.compile(
    r"[?？“”「」『』\"\x60]|(?<!\d):|记住|记忆|记下|忘记|这句话|"
    r"假如|假设|要是|如果|举例|比如|例如|可能|也许|大概|不一定|开玩笑|"
    r"今天|明天|昨天|这几天|这两天|这次|刚才|刚刚|暂时|最近|今晚|现在想|"
    r"这个|那个|这件|那件|这段|你说的|但是|不过|其实不|并不|不再|是不是|为什么|怎么|什么|哪些|哪里|吗|呢|"
    r"\b(if|maybe|suppose|example|today|yesterday|tomorrow|recently|remember|forget)\b"
)
PRIVATE = re.compile(
    r"密码|口令|验证码|密钥|私钥|身份证|护照|银行卡|信用卡|手机号|电话|邮箱|地址|住址|"
    r"病历|诊断|用药|账号|账户|api[ _-]?key|password|passcode|token|secret|"
    r"@|https?://|sk-[a-z0-9]|(?:\d[ -]?){7,}"
)
INTRO = re.compile(
    r"^(?:(?:你好小猫|糯米猫|小郑|小猫|对了|其实|顺便说一下|跟你说一下|跟你说|嗯|"
    r"by the way\b|actually\b)[,，、 ]*)+", re.I
)

# 正向匹配稳定的个人资料、偏好、习惯、周期安排和长期项目。
STATEMENTS = (
    r"我(?:的)?(?:名字叫|名字是|生日是|专业是|职业是|目标是|梦想是|兴趣是|爱好是).+",
    r"我叫(?!你|他|她|了|个|外卖|车)(?:[\u4e00-\u9fff]{1,4}|[a-z][a-z -]*)",
    r"我(?:是一名|学的是).+",
    r"我(?:平时|一直|通常|一般|特别|非常|比较|很|更|最|也)?(?:喜欢|不喜欢|爱吃|爱喝|爱听|偏好|讨厌|习惯).+",
    r"我(?:通常|经常|平时|一般|一直)(?:会|都|要|早|晚|去|跑|吃|喝|看|听|骑|读|练|做).+",
    r"我(?:从?下(?:周|星期|礼拜)开始|以后|平时|通常|一般|的课程)?每个?(?:天|日|晚|早|周|星期|礼拜|月|年).+",
    r"每(?:天|晚|周|星期|礼拜).{0,10}我(?:会|都|要).+",
    r"我(?:的)?.{1,12}(?:课|会议|训练|例会)(?:安排)?在?每(?:周|星期|礼拜).+",
    r"我(?:正在|一直在|在)(?:开发.+|制作.+|研究.+|做.{0,12}(?:项目|机器人|应用|网站).*)",
    r"我的(?:项目|毕业设计|研究方向|课题)(?:是|叫).+",
    r"my (?:name|birthday|major|goal|favou?rite \w+) is .+",
    r"i (?:like|love|prefer|usually|always) .+",
    r"i .{1,36} every (?:day|morning|evening|week|monday|tuesday|wednesday|thursday|friday|saturday|sunday)",
)
STATEMENT = re.compile("|".join(STATEMENTS), re.I)


def extract_fact(message):
    text = message.strip()
    if not text or len(text) > 240 or text.startswith("/"):
        return None

    normalized = normalize(text).replace("’", "'")
    if OPT_OUT.search(normalized) or PRIVATE.search(normalized) or SKIP.search(normalized):
        return None

    text = INTRO.sub("", text)
    text = re.sub(r"^(从?下(?:周|星期|礼拜)开始)[，, ]*我(?=每)", r"我\1", text)
    text = re.sub(r"(下(?:周|星期|礼拜)开始)[，, ]+(?=每)", r"\1", text)
    facts = []
    for part in re.split(r"[。！!；;\n，]|[.,] +", text):
        part = part.strip(" \t,.。")
        if len(part) > 80 or not STATEMENT.fullmatch(part):
            continue
        if part.endswith(("吧", "的话", "怎么办", "行不行", "好不好")):
            continue
        facts.append(part)

    if len(facts) != 1:
        return None
    return facts[0]


def anchor_schedule(fact):
    # 把“下周”换成第一次活动的日期，重启后仍能正确理解开始时间。
    match = re.match(r"我(?:从)?下(?:周|星期|礼拜)开始(每个?(?:周|星期|礼拜)([一二三四五六日天]))", fact)
    if not match:
        return fact
    today = date.today()
    weekday = "一二三四五六日".index(match[2].replace("天", "日"))
    start = today + timedelta(days=7 - today.weekday() + weekday)
    return f"我从{start.year}年{start.month}月{start.day}日起" + fact[match.start(1):]


def comparison_key(text):
    text = normalize(text).strip(" ,.，。!！").replace("每个周", "每周")
    text = re.sub(r"^我(?:平时|一般|通常)(?=喜欢|爱喝|爱吃)", "我", text)
    text = re.sub(r"^我(?:从)?(?:下周开始|\d+年\d+月\d+日起)(?=每周)", "我", text)
    return re.sub(r"\s+", "", text)


def suggest_fact(message, history, saved):
    fact = extract_fact(message)
    if not fact:
        return None
    key = comparison_key(fact)
    if any(comparison_key(item.content) == key for item in saved):
        return None
    # 使用已有的短期对话做去重，不另存用户拒绝过的内容。
    for turn in history:
        if turn["role"] == "user":
            previous = extract_fact(turn["content"])
            if previous and comparison_key(previous) == key:
                return None
    return anchor_schedule(fact)
