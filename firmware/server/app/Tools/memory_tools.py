"""一轮对话的记忆工具。查询只读，变更请求交给本地确认流程。"""

import re

from app.conversation.automatic_memory import OPT_OUT, PRIVATE
from app.conversation.memory_commands import MemoryChange, MULTIPLE, REFERENCE, TRIM
from app.conversation.memory_search import normalize


MAX_RESULTS = 4
MAX_CONTENT = 300

# 只从本轮用户原话中判断操作意图，模型、聊天历史和检索结果均不能代替用户授权。
INTENT = {
    "save": re.compile(
        r"记住|记一下|记下|记牢|保存|存下|存入|存到|存进|存一下|写入|写进|加入.{0,6}记忆|"
        r"\b(?:save|remember|store|memorize)\b"
    ),
    "update": re.compile(
        r"更新|修改|改成|改为|改到|改在|替换|换成|调整到|更正|纠正|"
        r"\b(?:change|update|replace|correct|edit)\b"
    ),
    "delete": re.compile(
        r"删除|删掉|删去|删了|忘掉|忘记|清除|移除|抹掉|\b(?:delete|remove|forget|erase)\b"
    ),
}
QUOTED = re.compile(r'“[^”]*”|"[^"]*"|「[^」]*」|『[^』]*』')
EXCLUDE = re.compile(
    r"举例|例如|比如|假设|假如|如果|(?:怎么|如何).{0,6}(?:删|更新|修改|保存|记住)|"
    r"(?:别|不要|不必|不用|禁止|不想|不需要|不希望|不是让).{0,8}(?:删|改|更新|忘|清除|移除|保存|记住)|"
    r"(?:你|有没有|是否)(?:还|已经)?记住(?:了|过)|记住.{0,30}了[吗么没]|"
    r"\b(?:do you remember|did you|how (?:to|do i)|for example)\b|"
    r"\b(?:don't|do not|never) (?:delete|remove|forget|erase|edit|update|change|replace)\b"
)


def _key(text):
    return re.sub(r"\s+", "", normalize(text).replace("’", "'"))


class MemoryTools:
    def __init__(self, store, message):
        self.store = store
        self.message = normalize(message).strip().replace("’", "'")
        self.source_ids = set()
        self.change = None
        self.multiple = False

    def search_memory(self, query: str):
        query = query.strip(TRIM)
        if not query or len(query) > 240 or PRIVATE.search(normalize(query)):
            return {"status": "invalid_query"}

        # 模型已给出检索词，复用本地语义检索，不再嵌套调用模型扩展问题。
        results = []
        limited = False
        for item in self.store.recall(query, limit=MAX_RESULTS):
            if PRIVATE.search(normalize(item.content)):
                continue
            if item.id not in self.source_ids and len(self.source_ids) >= MAX_RESULTS:
                limited = True
                continue
            self.source_ids.add(item.id)
            results.append({
                "id": item.id,
                "category": item.category,
                "content": item.content[:MAX_CONTENT],
            })
        status = "found" if results else "no_match"
        return {"status": "limit_reached" if limited else status, "memories": results}

    def save_memory(self, content: str):
        return self._stage(MemoryChange("save", content=content.strip(TRIM)))

    def update_memory(self, query: str, new_content: str):
        return self._stage(MemoryChange("update", query.strip(TRIM), new_content.strip(TRIM)))

    def delete_memory(self, query: str):
        return self._stage(MemoryChange("delete", query=query.strip(TRIM)))

    def _stage(self, change):
        text = QUOTED.sub(" ", self.message)
        if (
            not INTENT[change.action].search(text)
            or OPT_OUT.search(text)
            or EXCLUDE.search(text)
            or text.startswith("/")
        ):
            return {"status": "not_requested"}

        if change.action != "save" and (not change.query or change.query.isdecimal()):
            return {"status": "missing_target"}
        if change.action != "delete" and not change.content:
            return {"status": "missing_content"}
        if change.content and PRIVATE.search(self.message):
            return {"status": "sensitive_content"}

        # 工具只能引用用户实际说出的内容，不能从旧消息中编造新事实或选择任意记录编号。
        source = _key(self.message)
        for value in (change.query, change.content):
            if value and (
                len(value) > MAX_CONTENT
                or value.startswith("/")
                or value in ("它", "刚才说的", "全部", "所有记忆")
                or re.fullmatch(REFERENCE, value)
                or _key(value) not in source
                or PRIVATE.search(normalize(value))
                or MULTIPLE.search(value)
            ):
                return {"status": "needs_clarification"}

        if self.multiple or (self.change is not None and self.change != change):
            self.multiple = True
            self.change = None
            return {"status": "one_change_at_a_time"}

        self.change = change
        return {"status": "confirmation_required"}
