"""本地记忆分类与检索。中文按相邻字匹配，英文按单词匹配。"""

import re
import unicodedata


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"星期|礼拜", "周", text).replace("周天", "周日")


CATEGORY_PATTERNS = {
    "个人资料": r"我叫|叫我|名字|姓名|生日|出生|年龄|岁了|住在|家在|专业是|职业是|我是一名|我学的是|my name|birthday",
    "偏好": r"喜欢|爱吃|爱喝|爱听|讨厌|不爱|偏好|最爱|过敏|忌口|\b(like|prefer|favou?rite|love|hate)\b",
    "日程": r"周[一二三四五六日]|课程|课表|上课|有.{0,8}课|会议|预约|考试|截止|日程|安排|月\d+日|\b(class|meeting|exam|schedule)\b",
    "习惯": r"习惯|每天|每日|每晚|每早|经常|通常|平时|一般会|总是|起床|睡觉|\b(daily|usually|habit)\b",
    "项目": r"项目|开发|机器人|作品|课题|目标|计划|正在做|\b(project|goal|robot)\b",
}


def classify(text):
    text = normalize(text)
    for category, pattern in CATEGORY_PATTERNS.items():
        if re.search(pattern, text):
            return category
    return "其他"


# 让问法和保存时不同的常用词也能相互匹配。
TOPICS = (
    r"我叫|叫我|名字|姓名|称呼|my name",
    r"生日|出生日期|birthday",
    r"几岁|年龄|多大了|岁了",
    r"住在|家在|住哪|哪里住|住的地方|居住",
    r"咖啡|拿铁|美式|卡布奇诺|摩卡|冷萃|coffee|latte|espresso",
    r"颜色|[红黄蓝绿紫粉橙黑白灰]色",
    r"睡觉|入睡|睡眠|睡前|几点睡",
    r"起床|几点起|醒来",
)
BROAD_QUESTIONS = {
    "个人资料": r"个人资料|我的信息|我是谁",
    "偏好": r"有什么偏好|我的偏好|喜欢什么[呢啊呀吗]?$|我有什么爱好",
    "习惯": r"哪些习惯|什么习惯|我的习惯|生活习惯",
    "日程": r"什么安排|什么日程|我的日程|我的安排",
    "项目": r"什么项目|哪些项目|我的项目|我的目标|在开发什么|在做什么项目",
}
STOP_WORDS = re.compile(
    r"告诉过?你|之前|以前|现在|最近|今天|平时|记得|记住|帮忙|请问|什么|哪些|怎么|"
    r"最?喜欢|偏好|更爱|这件事|那件事|那条|这条|那个|这个|想要|多少|知道|一下|"
    r"[你我他的了吗呢啊呀是有在要想再很更最也都和把对]|"
    r"\b(i|my|a|an|you|to|is|do|what|the|that|like|prefer|and|for|how)\b"
)
WEEKDAY = re.compile(r"周[一二三四五六日]")


def keywords(text):
    words = set()
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", STOP_WORDS.sub(" ", text)):
        if part.isascii() or len(part) == 1:
            if len(part) > 1 or part in "茶猫狗书":
                words.add(part)
        else:
            words.update(part[i:i + 2] for i in range(len(part) - 1))
    return words


def relevance(query, *, semantic=None):
    """每个问题只解析一次。返回 0 的记录不会进入模型上下文。"""
    query = normalize(query).strip(" ，。!！?？")
    terms = keywords(query)
    days = set(WEEKDAY.findall(query))
    topics = [pattern for pattern in TOPICS if re.search(pattern, query)]
    categories = {key for key, pattern in BROAD_QUESTIONS.items() if re.search(pattern, query)}
    course_query = re.search(r"课程|课表|上课|什么课|哪些课|节课", query)
    preference = re.search(r"(?:喜欢|爱)(吃|喝|听|做|看)什么", query)

    def score(content, category):
        text = normalize(content)
        if text == query:
            return 10000
        other_days = set(WEEKDAY.findall(text))
        if days and other_days and days.isdisjoint(other_days):
            return 0
        if course_query and "课" not in text:
            return 0
        bonus = int(category in categories)
        if preference and category == "偏好" and preference[1] in text:
            bonus += 2
        if course_query and (not days or days & other_days):
            bonus += 1
        bonus += 2 * sum(bool(re.search(pattern, text)) for pattern in topics)
        if semantic is not None:
            bonus += semantic(text, category)
        return 3 * len(terms & keywords(text)) + 4 * len(days & other_days) + bonus

    return score
