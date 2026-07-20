# -*- coding: utf-8 -*-
"""
示例 03：ReAct 循环并打印轨迹（Trace）
============================================

【学什么】
ReAct（Reasoning + Acting，Yao et al., 2022）是最经典的 Agent 范式：
让 LLM 在每一步先「思考」（Thought），再决定「动作」（Action），
得到「观察」（Observation）后继续思考，直到给出答案。

    Thought → Action → Observation → Thought → Action → … → Final Answer

本示例用 mock LLM 模拟这个推理过程，重点不在「智能」而在「轨迹」：
你会看到一条完整可读的 Thought/Action/Observation 日志——这正是
调试真实 Agent 时最需要的东西（LangSmith、Langfuse 干的就是这件事的
工业版）。

【怎么跑】
    python 03_react_trace.py

【预期输出】
    一个多跳问题（"周润发和梁朝伟谁的身高更高？"）的完整 ReAct 轨迹，
    共 3 轮思考、2 次工具调用，最后输出答案与轨迹统计。
"""

from __future__ import annotations

from dataclasses import dataclass, field


# ----------------------------------------------------------------------
# 1. 工具：一个 mock 知识库
# ----------------------------------------------------------------------
def search_person(query: str) -> str:
    """查询人物的身高信息（mock 数据库）。"""
    db = {"周润发": "182cm", "梁朝伟": "174cm", "姚明": "226cm"}
    for name, info in db.items():
        if name in query:
            return f"{name}：身高 {info}"
    return f"未找到与 {query!r} 相关的信息"


TOOLS = {"search_person": search_person}


# ----------------------------------------------------------------------
# 2. Mock LLM：按剧本输出 Thought + Action，模拟 ReAct 推理
# ----------------------------------------------------------------------
@dataclass
class ReActStep:
    thought: str
    action: str | None = None  # 形如 'search_person["周润发"]'，为 None 表示给出答案
    observation: str | None = None


class MockReActLLM:
    """按预定剧本「推理」——真实场景下这是 LLM 基于 prompt 模板生成的文本。

    注意剧本结构：每一步的 thought 都依赖上一步的 observation，
    这正是 ReAct 的精髓——推理与行动交织，而非一次性规划。
    """

    SCRIPT = [
        ReActStep(
            thought="问题涉及两个人的身高比较，我需要先查周润发的身高。",
            action='search_person["周润发"]',
        ),
        ReActStep(
            thought="已知道周润发 182cm，但还缺梁朝伟的数据，再查一次。",
            action='search_person["梁朝伟"]',
        ),
        ReActStep(
            thought="两个数据都齐了：182cm vs 174cm，可以下结论了。",
            action=None,  # 结束
        ),
    ]

    def __init__(self) -> None:
        self._cursor = 0

    def next_step(self, history: list[ReActStep]) -> ReActStep | None:
        """根据历史轨迹决定下一步。真实 LLM 读的是 history 文本，这里读剧本。"""
        if self._cursor >= len(self.SCRIPT):
            return None
        step = self.SCRIPT[self._cursor]
        self._cursor += 1
        return step


# ----------------------------------------------------------------------
# 3. ReAct 主循环
# ----------------------------------------------------------------------
@dataclass
class ReActTrace:
    question: str
    steps: list[ReActStep] = field(default_factory=list)
    final_answer: str | None = None


def parse_action(action: str) -> tuple[str, str]:
    """把 'search_person["周润发"]' 解析成 (工具名, 参数)。真实实现会更健壮。"""
    name = action[: action.index("[")]
    arg = action[action.index('"') + 1 : action.rindex('"')]
    return name, arg


def run_react(question: str, max_steps: int = 8) -> ReActTrace:
    llm = MockReActLLM()
    trace = ReActTrace(question=question)

    print(f"Question: {question}")
    print("=" * 60)

    for i in range(1, max_steps + 1):
        step = llm.next_step(trace.steps)
        if step is None:
            break

        print(f"\n[Round {i}]")
        print(f"  Thought: {step.thought}")

        if step.action is None:
            # LLM 认为信息足够，生成最终答案
            trace.steps.append(step)
            trace.final_answer = "周润发的身高（182cm）高于梁朝伟（174cm）。"
            print(f"  Final Answer: {trace.final_answer}")
            break

        # 执行动作，得到观察
        print(f"  Action: {step.action}")
        tool_name, tool_arg = parse_action(step.action)
        step.observation = TOOLS[tool_name](tool_arg)
        print(f"  Observation: {step.observation}")
        trace.steps.append(step)

    return trace


def summarize(trace: ReActTrace) -> None:
    """轨迹统计：评估 Agent 行为时最常用的几个指标。"""
    tool_calls = [s for s in trace.steps if s.action]
    print("\n" + "=" * 60)
    print("轨迹统计：")
    print(f"  总轮数        : {len(trace.steps)}")
    print(f"  工具调用次数  : {len(tool_calls)}")
    print(f"  调用序列      : {[s.action for s in tool_calls]}")
    print(f"  是否得出答案  : {'是' if trace.final_answer else '否'}")


if __name__ == "__main__":
    trace = run_react("周润发和梁朝伟谁的身高更高？")
    summarize(trace)
