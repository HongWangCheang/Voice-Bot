"""显式注册允许模型调用的函数，工具定义和本地校验共用参数类型。"""

import re
from collections.abc import Callable
from dataclasses import dataclass
from inspect import Parameter, signature

from app.Tools.time_tools import TimeTools


JSON_TYPES = {str: "string", int: "integer", bool: "boolean"}


@dataclass(frozen=True)
class Tool:
    handler: Callable
    description: str
    parameters: dict[str, type]

    def definition(self):
        return {
            "type": "function",
            "name": self.handler.__name__,
            "description": self.description,
            "strict": True,
            "parameters": {
                "type": "object",
                "properties": {
                    key: {"type": JSON_TYPES[kind]} for key, kind in self.parameters.items()
                },
                "required": list(self.parameters),
                "additionalProperties": False,
            },
        }

    def accepts(self, arguments):
        # 严格区分布尔值和整数，拒绝漏传或额外的参数。
        return (
            isinstance(arguments, dict)
            and arguments.keys() == self.parameters.keys()
            and all(type(arguments[key]) is kind for key, kind in self.parameters.items())
        )


class ToolRegistry:
    def __init__(self):
        self._tools = {}

    def register(self, handler, description):
        name = handler.__name__
        if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", name) or name in self._tools:
            raise ValueError(f"工具名称无效或重复：{name}")

        parameters = {}
        for param in signature(handler).parameters.values():
            if (
                param.kind not in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)
                or param.default is not Parameter.empty
                or param.annotation not in JSON_TYPES
            ):
                raise ValueError(f"不支持的工具参数：{name}.{param.name}")
            parameters[param.name] = param.annotation
        self._tools[name] = Tool(handler, description, parameters)

    def get(self, name):
        return self._tools.get(name) if isinstance(name, str) else None

    def definitions(self):
        return [tool.definition() for tool in self._tools.values()]


def build_registry(memory_tools=None, reminder_tools=None):
    registry = ToolRegistry()
    clock = TimeTools()
    registry.register(
        clock.get_current_time,
        "查询服务器本地的当前时间，返回 24 小时制时分秒、时区及 UTC 偏移。",
    )
    registry.register(clock.get_current_date, "查询服务器本地今天的公历日期，返回年、月、日。")
    registry.register(clock.get_day_of_week, "查询服务器本地今天是星期几，同时返回对应日期。")
    if memory_tools is not None:
        registry.register(
            memory_tools.search_memory,
            "按具体主题 query 查找用户已保存的长期记忆。只读，返回相关原文、类别和编号。",
        )
        registry.register(
            memory_tools.save_memory,
            "用户明确要求记住一件事时，用本轮原话中的事实作为 content 提交保存请求，等待本人确认。",
        )
        registry.register(
            memory_tools.update_memory,
            "提交更新请求。query 是本轮提到的旧记忆主题，new_content 是用户说出的新内容或改期原句。等待本人确认。",
        )
        registry.register(
            memory_tools.delete_memory,
            "用户明确要求忘记一件事时，传入本轮原话中的具体主题 query。一次一条，等待本人确认。",
        )
    if reminder_tools is not None:
        registry.register(
            reminder_tools.create_reminder,
            "创建一条提醒。content 是要做的事，when 逐字摘取完整时间，保留每天、每周、上午、下午等。缺少时间用空字符串。",
        )
        registry.register(
            reminder_tools.list_reminders,
            "查询当前有效提醒。按用户指定的今天、明天、本周等筛选，最多返回八条和总数。",
        )
        registry.register(
            reminder_tools.update_reminder,
            "修改一条提醒。target 用用户给出的原事项关键词、编号或“刚才”。when 是新时间，new_content 是新事项，未改的字段传空字符串。",
        )
        registry.register(
            reminder_tools.cancel_reminder,
            "取消一条提醒。target 逐字摘取用户给出的事项关键词、提醒编号或“刚才”，不含“的提醒”。",
        )
    return registry
