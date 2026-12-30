"""处理提醒的时间补充、目标选择和确认。所有实际写入都在本地完成。"""

import re
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from time import monotonic

from app.reminder.reminder_parser import (
    DATE_TOKEN, NUMBER, PERIOD, Schedule, describe_schedule, next_occurrence, parse_schedule,
)
from app.reminder.reminder_store import Reminder


@dataclass(frozen=True)
class ReminderChange:
    action: str
    target: str = ""
    content: str = ""
    when: str = ""


@dataclass
class Pending:
    change: ReminderChange
    phase: str
    expires: float
    choices: tuple[Reminder, ...] = ()
    item: Reminder | None = None
    schedule: Schedule | None = None


def upcoming(store, message, now):
    items = store.list_active()
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    match = re.search(r"今天|明天|大后天|后天|本周|这周|下周", message)
    if not match:
        return items
    label = match[0]
    if label.endswith("周"):
        start = day + timedelta(days=7 - day.weekday()) if label == "下周" else day
        end = start + timedelta(days=7 - start.weekday())
    else:
        start = day + timedelta(days={"今天": 0, "明天": 1, "后天": 2, "大后天": 3}[label])
        end = start + timedelta(days=1)

    # 查询明天的提醒时，也要包含今天还没有响过的每日提醒。
    results = []
    for item in items:
        schedule = item.schedule
        if schedule.trigger_at < start.timestamp():
            schedule = next_occurrence(schedule, int(start.timestamp()) - 1)
        if schedule is not None and schedule.trigger_at < end.timestamp():
            results.append(replace(item, schedule=schedule))
    return sorted(results, key=lambda row: row.schedule.trigger_at)


def describe(item):
    return f"{describe_schedule(item.schedule)}，{item.content}"


def _complete_time(original, answer):
    # “明天三点”追问时段后，允许用户只回答“下午”或“下午三点”。
    if re.match(DATE_TOKEN, answer) or answer.endswith("后"):
        return answer
    original = re.sub(r"^([今明后每])(早|晚)上?", r"\1天\2上", original)
    prefix = re.match(rf"({DATE_TOKEN})?\s*({PERIOD})?", original)
    date, period = prefix.groups("")
    if re.fullmatch(PERIOD, answer):
        return date + " " + answer + original[prefix.end():]
    if re.match(PERIOD, answer) or ":" in answer or "：" in answer:
        period = ""
    return date + " " + period + answer


def _time_answer(text):
    text = re.sub(r"\s+", "", text)
    return re.fullmatch(
        rf"{PERIOD}|(?:{DATE_TOKEN})?{PERIOD}?{NUMBER}{{1,3}}"
        rf"(?:[:：]\d{{2}}(?:[:：]\d{{2}})?|[点时](?:钟|整|半|[一三]刻|{NUMBER}{{1,3}}分?)?)|"
        rf"(?:{NUMBER}|[个半小时分钟秒之以])+后", text
    )


class ReminderCommands:
    def __init__(self, store):
        self.store = store
        self.reset()

    def reset(self):
        self.pending = None
        self.last_id = None

    def _wait(self, change, phase, **fields):
        self.pending = Pending(change, phase, monotonic() + 60, **fields)

    def follow_up(self, message):
        pending, self.pending = self.pending, None
        if not pending:
            return None
        text = message.strip(" \t\n，,。！!")
        yes = text in ("是", "是的", "好", "好的", "好呀", "可以", "确认", "确定")
        if monotonic() >= pending.expires:
            return "确认已超时，没有更改提醒。" if yes else None
        if text in ("取消", "保留", "不用了", "不要", "算了", "不", "否"):
            return "好，提醒没有更改。"

        change = pending.change
        if pending.phase == "select":
            selection = re.fullmatch(r"第?([1234一二三四])(?:条|个)?", text)
            if selection:
                index = int(selection[1].translate(str.maketrans("一二三四", "1234"))) - 1
                if index < len(pending.choices):
                    return self._prepare(change, datetime.now(), pending.choices[index])
                return "没有这个选项，请重新指定提醒。"
            if yes:
                return "还没有选定提醒，请重新指定要操作的那一条。"

        if pending.phase == "time" and _time_answer(text):
            when = _complete_time(change.when, text)
            return self._prepare(replace(change, when=when), datetime.now(), pending.item)

        if pending.phase == "confirm":
            confirm = "确认取消" if change.action == "cancel" else "确认修改"
            if yes or text == confirm:
                if change.action == "cancel":
                    self.store.cancel(pending.item)
                    if pending.item.id == self.last_id:
                        self.last_id = None
                    return f"已取消提醒，{pending.item.content}。"
                if pending.schedule.trigger_at <= datetime.now().timestamp():
                    return "这个时间已经到了，请重新指定时间。"
                item = self.store.update(
                    pending.item, change.content or pending.item.content, pending.schedule
                )
                self.last_id = item.id
                return f"提醒已更新。{describe(item)}。"
        return None

    def request(self, change, now):
        self.pending = None
        if change.action == "create":
            return self._prepare(change, now)

        target = re.sub(r"的?(?:提醒|闹钟)$", "", change.target.strip()).strip()
        items = self.store.list_active()
        number = re.fullmatch(r"(?:编号|第|#)?\s*(\d{1,18}|[一二三四五六七八九十])(?:号|条)?", target)
        if number:
            value = number[1]
            identifier = int(value) if value.isdigit() else "一二三四五六七八九十".index(value) + 1
            choices = [item for item in items if item.id == identifier]
        elif target in ("刚才", "刚才的", "刚刚", "刚刚的", "上一条", "上一个"):
            choices = [item for item in items if item.id == self.last_id]
        else:
            topic = target.casefold()
            choices = [item for item in items if topic and topic in item.content.casefold()]

        if not choices:
            return "没找到对应的提醒，请告诉我提醒的内容或编号。"
        if len(choices) > 4:
            return "匹配的提醒太多了，请用更具体的内容或提醒编号。"
        if len(choices) > 1:
            self._wait(change, "select", choices=tuple(choices))
            options = "。".join(f"第{i}条，{describe(item)}" for i, item in enumerate(choices, 1))
            return f"{options}。请说第几条，或者说取消。"
        return self._prepare(change, now, choices[0])

    def _prepare(self, change, now, item=None):
        if change.action == "cancel":
            self._wait(change, "confirm", item=item)
            return f"确定取消这条提醒吗？{describe(item)}。请说确认或保留。"

        if item and change.content and not change.when:
            schedule = item.schedule
        else:
            try:
                schedule = parse_schedule(change.when, now, item.schedule if item else None)
            except ValueError as error:
                self._wait(change, "time", item=item)
                return str(error)

        if item:
            content = change.content or item.content
            if schedule == item.schedule and content == item.content:
                return "这条提醒已经是这个设置了。"
            self._wait(change, "confirm", item=item, schedule=schedule)
            updated = describe(replace(item, content=content, schedule=schedule))
            return f"把“{describe(item)}”改成“{updated}”吗？请说确认或取消。"

        created = self.store.create(change.content, schedule)
        self.last_id = created.id
        return f"好，{describe_schedule(schedule)}提醒你{created.content}。"
