# -*- coding: utf-8 -*-
"""
示例 02：工具注册表 + 分发（Dispatch）+ 错误处理
=====================================================

【学什么】
一个能投入使用的 Agent，工具层必须解决三件事：

1. 注册（Registry）：工具如何声明自己？——名称、描述、参数 schema、实现函数。
2. 分发（Dispatch）：LLM 返回的「工具调用 JSON」如何安全地映射到具体函数？
3. 错误处理：工具名不存在、参数缺失、参数类型错误、函数内部抛异常，
   都不应该让 Agent 崩溃，而应返回结构化错误，让 LLM 有机会自我修正。

本示例实现一个带类型校验的 ToolRegistry，并集中演示四类错误的处理。
真实框架（OpenAI Function Calling、MCP）的 server 端逻辑与此同构。

【怎么跑】
    python 02_tool_registry.py

【预期输出】
    先打印已注册工具清单（即发给 LLM 的 tools 描述），然后依次执行
    1 次正常调用 + 4 次错误调用，每次都以统一的 {"ok": ..., ...} 结构返回。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable


# ----------------------------------------------------------------------
# 1. 工具描述数据结构：这就是发给 LLM 的「工具说明书」
# ----------------------------------------------------------------------
@dataclass
class Tool:
    name: str
    description: str
    parameters: dict  # JSON Schema，约束参数名称与类型
    func: Callable[..., Any]


class ToolRegistry:
    """工具注册表：负责注册、暴露 schema、安全分发。"""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    # ----- 注册 -----
    def register(self, name: str, description: str, parameters: dict):
        """装饰器用法：@registry.register(...) 即可把普通函数变成 Agent 工具。"""

        def wrapper(func: Callable) -> Callable:
            self._tools[name] = Tool(name, description, parameters, func)
            return func

        return wrapper

    # ----- 暴露给 LLM 的 schema 列表 -----
    def describe(self) -> list[dict]:
        return [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
            }
            for t in self._tools.values()
        ]

    # ----- 分发：核心安全逻辑 -----
    def dispatch(self, call: dict) -> dict:
        """把 LLM 输出的工具调用 JSON 翻译成真实函数执行，永远返回结构化结果。"""
        name = call.get("name")
        arguments = call.get("arguments", {})

        # 错误 1：工具不存在（LLM 幻觉出未注册的工具名）
        if name not in self._tools:
            return self._err("tool_not_found", f"工具 {name!r} 未注册")

        tool = self._tools[name]
        props = tool.parameters.get("properties", {})
        required = tool.parameters.get("required", [])

        # 错误 2：缺少必填参数
        missing = [k for k in required if k not in arguments]
        if missing:
            return self._err("missing_arguments", f"缺少必填参数：{missing}")

        # 错误 3：参数类型不符（按 JSON Schema 做最简校验）
        type_map = {"string": str, "number": (int, float), "integer": int, "boolean": bool}
        for key, value in arguments.items():
            expected = props.get(key, {}).get("type")
            if expected and not isinstance(value, type_map.get(expected, object)):
                return self._err(
                    "type_error",
                    f"参数 {key!r} 应为 {expected}，实际为 {type(value).__name__}",
                )

        # 错误 4：函数内部异常——必须兜底，绝不让 Agent 进程崩掉
        try:
            result = tool.func(**arguments)
            return {"ok": True, "tool": name, "result": result}
        except Exception as exc:
            return self._err("runtime_error", f"{type(exc).__name__}: {exc}")

    @staticmethod
    def _err(kind: str, message: str) -> dict:
        # 结构化错误：LLM 读到后可以修正参数重试，而不是一脸茫然
        return {"ok": False, "error": {"type": kind, "message": message}}


# ----------------------------------------------------------------------
# 2. 注册三个示例工具
# ----------------------------------------------------------------------
registry = ToolRegistry()


@registry.register(
    name="add",
    description="两个数相加",
    parameters={
        "type": "object",
        "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
        "required": ["a", "b"],
    },
)
def add(a: float, b: float) -> float:
    return a + b


@registry.register(
    name="divide",
    description="a 除以 b（演示运行时异常）",
    parameters={
        "type": "object",
        "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
        "required": ["a", "b"],
    },
)
def divide(a: float, b: float) -> float:
    return a / b


@registry.register(
    name="greet",
    description="向某人打招呼",
    parameters={
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
    },
)
def greet(name: str) -> str:
    return f"你好，{name}！"


# ----------------------------------------------------------------------
# 3. 演示：1 次正常调用 + 4 类错误
# ----------------------------------------------------------------------
def show(title: str, call: dict) -> None:
    print(f"\n[{title}] 调用：{json.dumps(call, ensure_ascii=False)}")
    print(f"    返回：{json.dumps(registry.dispatch(call), ensure_ascii=False)}")


if __name__ == "__main__":
    print("===== 已注册工具（发给 LLM 的 schema）=====")
    print(json.dumps(registry.describe(), ensure_ascii=False, indent=2))

    print("\n===== 分发演示 =====")
    show("正常调用", {"name": "add", "arguments": {"a": 3, "b": 4}})
    show("错误：工具不存在", {"name": "fly_to_moon", "arguments": {}})
    show("错误：缺少必填参数", {"name": "greet", "arguments": {}})
    show("错误：参数类型不符", {"name": "add", "arguments": {"a": "三", "b": 4}})
    show("错误：运行时异常", {"name": "divide", "arguments": {"a": 1, "b": 0}})
