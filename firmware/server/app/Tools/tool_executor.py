"""执行已注册的工具，把结果按调用编号交回对话模型。"""

from json import dumps, loads

from app.Tools.tool_registry import ToolRegistry


MAX_ROUNDS = 3
MAX_CALLS = 6
MAX_ARGUMENT_CHARS = 4096


def _unique_keys(pairs):
    values = {}
    for key, value in pairs:
        if key in values:
            raise ValueError("重复参数")
        values[key] = value
    return values


def execute_tool(registry: ToolRegistry, name, arguments):
    tool = registry.get(name)
    if tool is None:
        return {"ok": False, "error": "unknown_tool"}

    if not isinstance(arguments, str) or len(arguments) > MAX_ARGUMENT_CHARS:
        return {"ok": False, "error": "invalid_arguments"}
    try:
        values = loads(arguments, object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError):
        return {"ok": False, "error": "invalid_arguments"}
    if not tool.accepts(values):
        return {"ok": False, "error": "invalid_arguments"}

    try:
        return {"ok": True, "result": tool.handler(**values)}
    except Exception:
        # 工具的内部异常可能包含本机信息，不发给模型。
        return {"ok": False, "error": "tool_failed"}


def _tool_output(registry, call):
    result = execute_tool(registry, call.name, call.arguments)
    try:
        output = dumps(result, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError, RecursionError):
        output = dumps({"ok": False, "error": "invalid_result"})
    return {"type": "function_call_output", "call_id": call.call_id, "output": output}


def run_with_tools(request, registry: ToolRegistry, messages, **options):
    definitions = registry.definitions()
    inputs = list(messages)
    seen = set()

    for round_index in range(MAX_ROUNDS + 1):
        # 达到上限后只允许生成最终答复，避免反复请求工具。
        allow_calls = round_index < MAX_ROUNDS and len(seen) < MAX_CALLS
        response = request(
            input=inputs,
            tools=definitions,
            tool_choice="auto" if allow_calls else "none",
            include=["reasoning.encrypted_content"],
            store=False,
            **options,
        )
        if response.status != "completed":
            raise RuntimeError("对话响应未完成。")

        items = getattr(response, "output", None) or ()
        calls = [item for item in items if item.type == "function_call"]
        if not calls:
            return response

        if not allow_calls or len(seen) + len(calls) > MAX_CALLS:
            raise RuntimeError("本轮工具调用次数超过限制。")

        # 在执行前检查整个批次，避免重复执行或将结果交给错误的调用。
        for call in calls:
            call_id = getattr(call, "call_id", None)
            if (
                not isinstance(call_id, str)
                or not call_id.strip()
                or call_id in seen
                or getattr(call, "status", None) not in (None, "completed")
            ):
                raise RuntimeError("工具调用编号重复或调用不完整。")
            seen.add(call_id)

        # store=False 时需带回本轮完整输出。中间步骤只存在于本次请求链中。
        outputs = [_tool_output(registry, call) for call in calls]
        inputs = [*inputs, *items, *outputs]
