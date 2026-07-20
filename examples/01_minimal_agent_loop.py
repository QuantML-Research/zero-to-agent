# -*- coding: utf-8 -*-
"""
示例 01：最小 Agent 循环（Minimal Agent Loop）
================================================

【学什么】
Agent 的本质是一个「循环」，而不是一次函数调用：

    感知输入 → LLM 决策（要不要调工具）→ 执行工具 → 把结果喂回 LLM → 再决策 → …… → 输出最终答案

本示例用规则实现的 MockLLM 代替真实大模型，让你不依赖任何 API Key
就能看清这个循环的每一步：什么时候决定调工具、什么时候决定收工。
理解了它，你就理解了所有 Agent 框架（LangChain、AutoGen、OpenAI
Function Calling）的共同骨架。

【怎么跑】
    python 01_minimal_agent_loop.py

【预期输出】
    依次打印循环的每一轮：LLM 的决策（工具调用 or 最终回答）、
    工具执行结果，以及最后一轮的自然语言回答。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Callable


# ----------------------------------------------------------------------
# 1. 工具定义：Agent 的「手」
# ----------------------------------------------------------------------
def calculator(expression: str) -> str:
    """计算一个只含数字与 + - * / ( ) 的算术表达式。"""
    allowed = set("0123456789+-*/.() ")
    if not set(expression) <= allowed:
        return f"错误：表达式含有非法字符 -> {expression!r}"
    try:
        return str(eval(expression, {"__builtins__": {}}, {}))  # noqa: S307
    except Exception as exc:  # 出错不可怕，返回错误信息让 LLM 自我修正
        return f"计算出错：{exc}"


def get_weather(city: str) -> str:
    """查询城市天气（mock 数据）。"""
    mock_db = {"北京": "晴，25℃", "上海": "小雨，22℃", "深圳": "多云，30℃"}
    return mock_db.get(city, f"暂无 {city} 的天气数据")


TOOLS: dict[str, Callable[..., str]] = {
    "calculator": calculator,
    "get_weather": get_weather,
}


# ----------------------------------------------------------------------
# 2. Mock LLM：用规则模拟「决策」
# ----------------------------------------------------------------------
@dataclass
class LLMResponse:
    """LLM 的两种输出：要么发起工具调用，要么给出最终回答。"""

    final_answer: str | None = None
    tool_call: dict | None = None  # {"name": ..., "arguments": {...}}


class MockLLM:
    """极简规则版 LLM：演示循环机制，不关心智能程度。

    真实场景下，这里是一次 HTTP 请求，模型基于全部历史消息决定
    下一步动作。我们用几条 if 规则模拟同样的「决策接口」。
    """

    def __init__(self, user_input: str):
        self.user_input = user_input
        self.step = 0

    def respond(self, messages: list[dict]) -> LLMResponse:
        self.step += 1
        # 第 1 步：看到用户输入，决定调哪个工具
        if self.step == 1:
            if "天气" in self.user_input:
                city = "北京" if "北京" in self.user_input else "上海"
                return LLMResponse(
                    tool_call={"name": "get_weather", "arguments": {"city": city}}
                )
            return LLMResponse(
                tool_call={
                    "name": "calculator",
                    "arguments": {"expression": "(3 + 5) * 12"},
                }
            )
        # 第 2 步：工具结果已回到 messages，给出最终回答
        tool_result = messages[-1]["content"]
        return LLMResponse(final_answer=f"根据工具结果：{tool_result}")


# ----------------------------------------------------------------------
# 3. Agent 主循环：本示例的核心
# ----------------------------------------------------------------------
@dataclass
class AgentState:
    messages: list[dict] = field(default_factory=list)
    max_steps: int = 5  # 必须设上限，防止 LLM 永远不收敛导致死循环


def run_agent(user_input: str) -> str:
    """Agent 循环的最小实现，所有框架的骨架都长这样。"""
    llm = MockLLM(user_input)
    state = AgentState(messages=[{"role": "user", "content": user_input}])

    for step in range(1, state.max_steps + 1):
        print(f"\n--- 第 {step} 轮 ---")
        response = llm.respond(state.messages)

        if response.final_answer is not None:
            # 分支 A：LLM 认为信息足够，结束循环
            print(f"[最终回答] {response.final_answer}")
            return response.final_answer

        # 分支 B：LLM 要求调用工具
        call = response.tool_call
        print(f"[LLM 决策] 调用工具 {call['name']}，参数 {json.dumps(call['arguments'], ensure_ascii=False)}")
        tool_fn = TOOLS.get(call["name"])
        result = tool_fn(**call["arguments"]) if tool_fn else "错误：工具不存在"
        print(f"[工具结果] {result}")

        # 关键一步：把工具结果追加到消息历史，作为下一轮 LLM 决策的输入
        state.messages.append({"role": "assistant", "content": json.dumps(call, ensure_ascii=False)})
        state.messages.append({"role": "tool", "content": result})

    return "达到最大步数，强制终止。"


if __name__ == "__main__":
    print("===== 用例 1：算术题 =====")
    run_agent("帮我算一下 (3 + 5) * 12 等于多少")
    print("\n===== 用例 2：天气查询 =====")
    run_agent("北京今天天气怎么样？")
