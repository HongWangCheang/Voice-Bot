"""只处理用户的显式记忆请求；普通聊天交给原来的对话流程。"""

import re
from dataclasses import dataclass
from time import monotonic

from app.conversation.automatic_memory import OPT_OUT, comparison_key
from app.conversation.long_term_memory import Memory
from app.conversation.memory_search import WEEKDAY


TRIM = " \t\n，,、:：。！!"
SAVE = r"(?:请你?|麻烦你?)?(?:帮我|替我|你要|你)?(?:记住|记一下|记下来|记下|记牢)"
FORGET = r"(?:请你?|麻烦你?)?(?:帮我|替我)?(?:忘记|忘掉|删掉|删除)"
CHANGE = r"(?:改到|改为|改成|改在|调整到|换成|变成)"
REFERENCE = r"(?:刚才|刚刚|上面)?(?:我说的|说的)?(?:这|那|上)(?:个|句|句话|件事|一点|条|条信息)"
QUESTION = re.compile(r"[?？]|(?:吗|了么|了没|没有|没呢|了啥|了哪些|了什么|了多少|了没啊|没|呢)$")
AGREE = r"(?:确认|可以[呀啊]?|确定|是的?|好[呀啊的]?|嗯好|对|yes|ok|sure)"
ACCEPT_SUGGESTION = re.compile(
    rf"(?:{AGREE}[ ,，]*)?(?:{SAVE}|保存)(?:这个|这件事|吧|一下)?|{AGREE}",
    re.I,
)
DECLINE_SUGGESTION = re.compile(
    r"(?:取消|先?不用|不要|别记|不需要|算了|不|否|no)(?:记住|记|保存)?[了啦吧]?(?:[,， ]*谢谢)?",
    re.I,
)
PREFERENCE_CHANGE = re.compile(r"现在(?:更|最)喜欢|不再喜欢")
LIST = re.compile(
    r"(?:你)?(?:都|还)?(?:记住|记得|记下)了?(?:我|关于我)?"
    r"(?:什么|哪些|啥)(?:事|事情|信息|内容|记忆)?[了呢呀啊？?]*"
)
MULTIPLE = re.compile(
    r"[，,。；;](?:再|然后|还要|并)?(?:忘记|删掉|删除|不要记|别记|记住)|"
    r"(?:把|将).{1,40}(?:删除|删掉|忘掉|忘记)|(?:再|然后|并且)(?:帮我)?(?:删除|忘记|记住)"
)


def parse_memory_request(message):
    text = message.strip()
    parts = text.split(maxsplit=1)
    if parts and parts[0].lower() in ("/remember", "/forget", "/update"):
        return parts[0].lower(), parts[1] if len(parts) == 2 else ""

    text = re.sub(r"^(?:你好小猫|糯米猫|小郑|小猫)[，,、:： ]*", "", text).strip(TRIM)
    if LIST.fullmatch(text):
        return "/list", ""
    if OPT_OUT.search(text.casefold()) and not re.match(FORGET, text):
        return None
    if QUESTION.search(text) or re.match(r"^(?:你)?记住(?:了|没有|啥|什么|哪些)", text):
        return None

    match = re.match(SAVE, text)
    if match:
        return "/remember", text[match.end():].strip(TRIM)

    reference = re.fullmatch(r"(?:请)?(?:帮我)?把?(" + REFERENCE + r")[，, ]*" + SAVE + r"(?:吧|哦)?", text)
    if reference:
        return "/remember", reference[1]
    suffix = re.fullmatch(r"(.+?)[，, ]+(?:请)?(?:帮我|替我)记(?:下|住|牢)(?:吧|哦)?", text)
    if suffix and not re.search(r"别|不要|不用|举例|比如", suffix[1]):
        if re.fullmatch(AGREE, suffix[1], re.I):
            return "/remember", ""
        return "/remember", suffix[1]

    match = re.match(FORGET, text)
    if match:
        content = text[match.end():].strip(TRIM)
        # “忘记带伞了”通常是在讲述事情。
        if match[0] == "忘记" and (content.startswith("了") or content.endswith("了")):
            return None
        if re.search(r"删掉|删除", match[0]) and not re.search(r"记忆|偏好|之前告诉你|记住的", content):
            return None
        return "/forget-content", content

    change = re.match(r"^(?:请)?(?:帮我)?(?:更新|修改)(?:一下)?(?:长期记忆|记忆)", text)
    if change:
        return "/change", text[change.end():].strip(TRIM)
    change = re.match(r"^(?:请)?(?:帮我)?(?:更新|修改)(?:一下)?(?=我)", text)
    if change:
        return "/change", text[change.end():]
    if re.match(r"^(?:请)?(?:帮我)?把.+?" + CHANGE, text):
        return "/correction", text.split("把", 1)[1]

    # 只有已保存事项的明确更正才可以发起确认。
    if text.startswith("我") and (PREFERENCE_CHANGE.search(text) or re.search(r"从.+?" + CHANGE, text)):
        return "/correction", text

    english = re.match(r"^(?:please\s+)?remember(?:\s+that)?\b", text, re.I)
    if english:
        return "/remember", text[english.end():].strip(TRIM + ".")
    return None


def parse_id(value):
    if re.fullmatch(r"[0-9]{1,19}", value) and 0 < int(value) < 2**63:
        return int(value)
    return None


def changed_text(old, request):
    """改期时保留原来的事项、频率和未变的时间信息。"""
    change = re.fullmatch(r"(.+?)(?:从(.+?))?" + CHANGE + r"(.+?)了?", request)
    if not change:
        return request

    subject, before, after = change.groups()
    day = (
        r"(每)?(?:周|星期|礼拜)([一二三四五六日天])(上午|下午|晚上|早上|中午)?"
        r"([零一二两三四五六七八九十0-9]+点(?:半|[零一二三四五六七八九十0-9]+分)?|[0-9]{1,2}[:：][0-9]{2})?"
    )
    new_day = re.fullmatch(day, after)
    old_day = re.search(day, old)
    if new_day and old_day:
        frequency = new_day[1] or old_day[1] or ""
        period = new_day[3] or old_day[3] or ""
        time = new_day[4] or old_day[4] or ""
        replacement = frequency + "周" + new_day[2] + period + time
        return old[:old_day.start()] + replacement + old[old_day.end():]
    if before and before in old:
        return old.replace(before, after, 1)
    if new_day:
        return f"{subject}在{after}"
    return f"{subject}是{after}"


@dataclass(frozen=True)
class MemoryChange:
    action: str
    query: str = ""
    content: str = ""


@dataclass
class Pending:
    action: str
    content: str
    choices: list[Memory]
    expires: float


class MemoryCommands:

    def __init__(self, store, history):
        self.store = store
        self.history = history
        self.cancel()

    def cancel(self):
        self.pending = None
        self.last_statement = ""

    def handle(self, message):
        pending = self.pending
        latest = self.last_statement
        self.cancel()
        if pending and monotonic() < pending.expires:
            reply = self._confirm(message.strip(TRIM), pending)
            if reply is not None:
                return reply

        request = parse_memory_request(message)
        if request is None:
            return None

        action, content = request
        if action == "/list":
            items = self.store.entries(limit=6)
            if not items:
                return "我还没有保存长期记忆。"
            reply = "我记得这些事。" + "。".join(item.content for item in items[:5]) + "。"
            if len(items) > 5:
                reply += "其他记忆可以输入 /memory 查看。"
            return reply

        if action in ("/forget", "/update"):
            return self._by_id(action, content)

        content = content.strip(TRIM)
        if MULTIPLE.search(content):
            return "请一次说一条要保存或删除的记忆。"
        if action == "/forget-content":
            if not content:
                return "你想删除哪条记忆？"
            explicit = re.match(r"^(?:你好小猫|糯米猫|小郑|小猫)?[，, ]*(?:请|帮我|替我|麻烦)", message.strip())
            return self._forget(content, bool(explicit))

        if not content or content in ("吧", "啦", "哦"):
            return "你想让我记住什么？请告诉我具体的内容。"
        if re.fullmatch(REFERENCE, content) or content in ("它", "刚才说的", "刚才那句"):
            latest = latest.strip(TRIM)
            if not latest or QUESTION.search(latest):
                return "请再说一遍想让我记住的内容吧。"
            self.pending = Pending("save", latest, [], monotonic() + 60)
            return f"你想让我记住“{latest}”吗？请说确认或取消。"

        return self._save(content, action)

    def _by_id(self, action, content):
        args = content.split(maxsplit=1)
        memory_id = parse_id(args[0]) if args else None
        if action == "/update" and (not memory_id or len(args) != 2):
            return "请输入 /update 加记忆编号和新内容。"
        if action == "/forget" and (not memory_id or len(args) != 1):
            return "请输入 /forget 加记忆编号。"
        item = self.store.get(memory_id)
        if item is None:
            return "没有找到这个编号的长期记忆。"
        return self._apply(item, args[1] if action == "/update" else None)

    def _update_candidates(self, content, action):
        # 按要改的事项查找旧值，排除新日期对检索的干扰。
        change = re.search(CHANGE, content)
        if change:
            subject = content[:change.start()].split("从", 1)[0]
            return self.store.search(subject)

        profile = re.match(r"^(?:我的?(?:生日|名字|姓名|年龄)|我(?:现在)?(?:叫|住在)|以后叫我)", content)
        if profile or PREFERENCE_CHANGE.search(content) or re.search(r"最喜欢的.{1,8}是", content):
            return self.store.search(content)

        text = comparison_key(content)
        if content.startswith(("我喜欢", "我不喜欢")):
            if content.startswith("我喜欢"):
                opposite = content.replace("我喜欢", "我不喜欢", 1)
            else:
                opposite = content.replace("我不喜欢", "我喜欢", 1)
            match = self.store.find_exact(opposite)
            if match:
                return [match]

        if WEEKDAY.search(text):
            subject = WEEKDAY.sub("", text)
            matches = self.store.search(subject)
            if action == "/remember":
                # 只有星期发生变化时才视为同一日程，允许另记不同的课。
                return [item for item in matches if WEEKDAY.sub("", comparison_key(item.content)) == subject]
            return matches

        if action == "/change":
            return self.store.search(content)
        return []

    def suggest(self, content):
        return self._save(content, ask_first=True)

    def propose_change(self, change: MemoryChange):
        # 只在本轮模型回复完成后开启确认窗口，工具本身无权执行确认。
        if change.action == "save" and change.content:
            return self.suggest(change.content) or "这件事我已经记住啦。"

        if change.action == "delete" and change.query:
            return self._forget(change.query, explicit=False)

        if change.action == "update" and change.query and change.content:
            exact = self.store.find_exact(change.query)
            choices = [exact] if exact else self.store.search(change.query)
            if not choices:
                return "没有找到要更新的记忆，请再说一下原来的内容。"
            return self._propose("update", change.content, choices)

        return "请说清楚要保存、修改或删除的具体内容。"

    def _save(self, content, action="/remember", *, ask_first=False):
        if self.store.find_exact(content):
            if ask_first or action == "/correction":
                return None
            return "这件事我已经记住啦。"

        candidates = self._update_candidates(content, action)
        if candidates:
            return self._propose("update", content, candidates)
        if action == "/correction":
            return None
        if action == "/change":
            return "没有找到要更新的记忆。可以输入 /memory 查看编号，再用 /update 修改。"

        if ask_first:
            self.pending = Pending("suggest", content, [], monotonic() + 60)
            return f"要我帮你记住“{content}”吗？"

        if self.store.add(content):
            return "记住啦，以后我也会记得。"
        return "这件事我已经记住啦。"

    def _forget(self, content, explicit):
        exact = self.store.find_exact(content)
        if exact:
            if explicit:
                return self._apply(exact, None)
            return self._propose("delete", "", [exact])

        content = re.sub(r"(?:这件事|这条记忆|那条记忆|的记忆|吧)$", "", content)
        candidates = self.store.search(content)
        if not candidates:
            return "没有找到这条长期记忆。可以输入 /memory 查看，再用 /forget 删除。"
        return self._propose("delete", "", candidates)

    def _propose(self, action, content, candidates):
        self.pending = Pending(action, content, candidates, monotonic() + 60)
        if len(candidates) > 1:
            options = "。".join(
                f"第{number}条，{item.content}" for number, item in enumerate(candidates, 1)
            )
            return f"找到了几条相关记忆。{options}。请说第几条，或说取消。"

        item = candidates[0]
        if action == "delete":
            return f"要删除“{item.content}”吗？请说确认或取消。"
        new = changed_text(item.content, content)
        if new == item.content:
            self.cancel()
            return "这条记忆已经是这个内容啦。"
        return f"把“{item.content}”更新为“{new}”吗？请说确认或取消。"

    def _confirm(self, text, pending):
        if pending.action == "suggest":
            answer = text.strip(".")
            if ACCEPT_SUGGESTION.fullmatch(answer):
                return self._save(pending.content)
            if DECLINE_SUGGESTION.fullmatch(answer):
                return "好，这条就不保存了。"
            return None

        if text in ("取消", "不用了", "不要", "算了", "不", "否"):
            return "好，已取消。"

        if len(pending.choices) > 1:
            selection = re.fullmatch(r"第?([1234一二三四])(?:条|号)?", text)
            if selection:
                index = int(selection[1].translate(str.maketrans("一二三四", "1234"))) - 1
                if index < len(pending.choices):
                    return self._propose(pending.action, pending.content, [pending.choices[index]])
                return "没有这个选项，操作已取消。"
            if text.startswith("确认"):
                return "还没有选定记忆，操作已取消。"
            return None

        label = {"save": "保存", "update": "更新", "delete": "删除"}[pending.action]
        if text == "确认修改":
            text = "确认更新"
        if text.startswith("确认") and text not in ("确认", "确认" + label):
            return "操作不一致，已取消。"
        if text not in ("确认", "确认" + label, "确定", "是", "是的", "好", "好呀", "好的", "对"):
            return None
        if pending.action == "save":
            return self._save(pending.content)

        item = pending.choices[0]
        if pending.action == "delete":
            return self._apply(item, None)
        return self._apply(item, changed_text(item.content, pending.content))

    def _apply(self, item, replacement):
        if replacement == item.content:
            return "这条记忆已经是这个内容啦。"
        if replacement is None:
            changed = self.store.remove(item.id, item.content)
        else:
            changed = self.store.update(item, replacement)
        if not changed:
            return "这条记忆已发生变化，请重新查看后再操作。"

        self.history.discard(item)
        if replacement is None:
            return "这条长期记忆已经删除啦。"
        return "这条长期记忆已经更新啦。"
