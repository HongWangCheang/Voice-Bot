"""只接收当前用户明确提出的提醒请求。模型输出本身不触发数据库变更。"""

import re
import unicodedata
from datetime import datetime

from app.reminder.reminder_commands import ReminderChange, upcoming
from app.reminder.reminder_parser import DATE_TOKEN, NUMBER, PERIOD, describe_schedule


TRIM = " \t\r\n。，,！!？?；;"
QUOTED = re.compile(r'“[^”]*”|"[^"]*"|「[^」]*」|『[^』]*』')


def _key(text):
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"\s+", "", text).replace("星期", "周").replace("礼拜", "周")


def reminder_intent(message):
    text = QUOTED.sub(" ", message).strip(TRIM)
    if text.startswith("/") or re.search(
        r"举例|例如|比如|假设|假如|如果|(?:怎么|如何)(?:才能)?(?:设置|创建|删除|取消|修改)|"
        r"提醒系统|提醒功能|不要.{0,6}(?:取消|删除|修改|设置|创建)|"
        r"(?:朋友|老板|老师|同事|同学|爸|妈|他|她|别人)(?:说|已经|会|要|刚才)?提醒我|"
        r"(?:设置|创建|定)了.{0,12}(?:提醒|闹钟)|"
        r"(?:别|不必|不要|不用|不需要|不想|不让|禁止).{0,8}(?:提醒|闹钟|倒计时)|"
        r"^(?:请|帮我|请帮我)?(?:记住|记一下|记下来)", text
    ):
        return None

    # “明天提醒我取消订阅”里的“取消”是要做的事，不是要删除提醒。
    request = re.search(r"提醒(?:一下)?我|提醒一下", text)
    if request and not re.search(
        r"取消|删除|删掉|关掉|修改|更改|几点|什么时候|有没有|你会|记得你|是否|你说过",
        text[:request.start()],
    ):
        return "create"
    if re.search(r"(?:今天|明天|后天|这周|本周).{0,8}(?:有什么|有哪些|有啥).{0,5}(?:要做|待办)", text):
        return "list"
    if not re.search(r"提醒|闹钟|倒计时", text):
        return None
    if re.search(r"取消|删除|删掉|关掉|移除|撤销", text):
        return "cancel"
    if re.search(r"更新|修改|更改|调整|改到|改为|改成|改在|推迟|提前|换成|挪到", text):
        return "update"
    if re.search(
        r"查看|列出|查询|查一下|有哪些|有什么|有啥|有几个|有几条|有没有|哪些提醒|"
        r"提醒列表|几点|什么时候|(?:我的|今天|明天|后天|本周|下周)的?提醒$|提醒吗$|提醒有哪些", text
    ):
        return "list"
    if re.search(r"(?:定|设|加|建|安排|添加|创建).{0,30}(?:提醒|闹钟|倒计时)|开启倒计时", text):
        return "create"
    return None


class ReminderTools:
    def __init__(self, store, message):
        self.store = store
        self.message = message
        self.intent = reminder_intent(message)
        self.now = datetime.now()
        self.change = None
        self.multiple = False
        self.listed = False

    def list_reminders(self):
        if self.intent != "list":
            return {"status": "not_requested"}
        items = upcoming(self.store, self.message, self.now)
        self.listed = True
        return {
            "count": len(items),
            "reminders": [
                {"id": item.id, "content": item.content, "when": describe_schedule(item.schedule)}
                for item in items[:8]
            ],
        }

    def create_reminder(self, content: str, when: str):
        return self._stage("create", content=content, when=when)

    def update_reminder(self, target: str, when: str, new_content: str):
        return self._stage("update", target=target, content=new_content, when=when)

    def cancel_reminder(self, target: str):
        return self._stage("cancel", target=target)

    def _stage(self, action, *, target="", content="", when=""):
        if self.intent != action:
            return {"status": "not_requested"}

        target, content, when = (value.strip(TRIM) for value in (target, content, when))
        if len(content) > 160 or len(when) > 80 or len(target) > 160:
            return {"status": "too_long"}

        # 不允许模型从示例、记忆或旧消息中自行填入提醒事项和时间。
        source = _key(self.message)
        for value in (target, content, when):
            if value and (_key(value) not in source or not value.isprintable()):
                return {"status": "use_exact_words"}
        if action == "create" and not content:
            return {"status": "missing_content"}
        if action != "create" and not target:
            return {"status": "missing_target"}
        if action == "create":
            timing = source.replace(_key(content), "", 1)
            if "倒计时" in source and re.fullmatch(rf"{NUMBER}+(?:分钟|秒钟?|个?小时)", when):
                when += "后"
            markers = rf"{DATE_TOKEN}|{PERIOD}|{NUMBER}+(?:分钟|秒钟?|个?小时)后"
            for marker in re.finditer(markers, timing):
                if marker[0] not in _key(when):
                    return {"status": "incomplete_time"}

        change = ReminderChange(action, target, content, when)
        if self.multiple or (self.change and self.change != change):
            self.multiple = True
            self.change = None
            return {"status": "one_change_at_a_time"}
        self.change = change
        return {"status": "pending_local_validation"}
