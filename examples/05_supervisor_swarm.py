# -*- coding: utf-8 -*-
"""
示例 05：Supervisor 编排 3 个 Worker（多智能体协作）
=========================================================

【学什么】
当任务复杂到单个 Agent 难以胜任时，常见架构是 Supervisor-Worker
（也叫 Orchestrator-Worker、主从式多智能体）：

- Supervisor（主管）：负责拆解任务、分派给合适的 worker、校验结果、
  汇总产出。它自己不写正文，只做「管理」。
- Worker（专家）：各自有明确的专业边界，只接收具体指令并交付结果。

本示例模拟一次「行业调研简报」的生产流程：

    Supervisor 拆任务 → 并行派发给 3 个 worker（趋势/竞品/风险）
    → 逐个校验产出（不合格则打回重做）→ 汇总为一份简报

重点观察：任务如何被结构化地描述与传递、结果如何被校验、
失败如何触发重试——这是所有多 Agent 框架（AutoGen、CrewAI、
LangGraph）的共同设计模式。

【怎么跑】
    python 05_supervisor_swarm.py

【预期输出】
    打印 Supervisor 的拆解计划、3 个 worker 的交付过程（含一次
    故意触发的「校验失败 → 打回重做」），以及最终汇总简报。
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field


# ----------------------------------------------------------------------
# 1. 任务与结果的数据结构：Supervisor 与 Worker 之间的「工单」
# ----------------------------------------------------------------------
@dataclass
class Task:
    """Supervisor 发给 worker 的结构化工单。字段越清晰，协作越可靠。"""

    task_id: str
    role: str            # 派给哪个角色的 worker
    objective: str       # 具体目标
    requirements: list[str] = field(default_factory=list)  # 验收标准


@dataclass
class WorkResult:
    task_id: str
    content: str
    attempts: int = 1    # 第几次尝试（记录重试次数）


# ----------------------------------------------------------------------
# 2. Worker：三个有专业边界的「专家」
# ----------------------------------------------------------------------
def make_worker(role: str, knowledge: dict[str, str], min_len: int = 40):
    """工厂函数：生成一个 worker。

    为演示校验机制，「风险分析师」第一次会故意交付不合格内容，
    被 Supervisor 打回后第二次才给出合格产出。
    """
    state = {"calls": 0}

    def worker(task: Task) -> WorkResult:
        state["calls"] += 1
        # 风险分析师第一次敷衍了事（模拟真实世界的低质输出）
        if role == "风险分析师" and state["calls"] == 1:
            return WorkResult(task.task_id, content="有风险。", attempts=1)
        body = knowledge.get(task.task_id, f"{role}对「{task.objective}」的分析。")
        return WorkResult(task.task_id, content=body, attempts=state["calls"])

    return worker


WORKER_KNOWLEDGE = {
    "trend": "行业趋势：AI Agent 正从「对话式」走向「任务式」，2025 年的关键词"
    "是多智能体协作、工具生态标准化（如 MCP）与长任务可靠性。",
    "competitor": "竞品格局：通用框架（LangGraph/CrewAI）拼生态，"
    "垂直 Agent（编程/客服/投研）拼场景深度，护城河在私有数据与工作流积累。",
    "risk": "主要风险：①模型幻觉导致错误动作级联放大；②工具调用的安全边界"
    "模糊；③长链路任务成本不可控。缓解手段：人工确认节点、沙箱执行、预算上限。",
}


# ----------------------------------------------------------------------
# 3. Supervisor：拆解 → 派发 → 校验 → 汇总
# ----------------------------------------------------------------------
class Supervisor:
    def __init__(self) -> None:
        self.workers = {
            "趋势分析师": make_worker("趋势分析师", WORKER_KNOWLEDGE),
            "竞品分析师": make_worker("竞品分析师", WORKER_KNOWLEDGE),
            "风险分析师": make_worker("风险分析师", WORKER_KNOWLEDGE),
        }

    # ----- 拆解：把大目标变成结构化工单 -----
    def plan(self, goal: str) -> list[Task]:
        print(f"[Supervisor] 收到目标：{goal}")
        tasks = [
            Task("trend", "趋势分析师", "分析 AI Agent 行业的技术趋势",
                 ["不少于 40 字", "给出明确判断"]),
            Task("competitor", "竞品分析师", "梳理主要竞品的格局与护城河",
                 ["不少于 40 字", "指出差异化要点"]),
            Task("risk", "风险分析师", "识别该方向的主要风险与缓解手段",
                 ["不少于 40 字", "至少 2 条风险"]),
        ]
        print(f"[Supervisor] 拆解为 {len(tasks)} 个子任务，并行派发。")
        return tasks

    # ----- 校验：二值门禁，不合格就打回（最多重试 2 次）-----
    def validate(self, task: Task, result: WorkResult) -> bool:
        return len(result.content) >= 40

    def run_task(self, task: Task) -> WorkResult:
        worker = self.workers[task.role]
        for attempt in range(1, 4):  # 最多 3 次尝试
            result = worker(task)
            result.attempts = attempt
            if self.validate(task, result):
                print(f"  [√] {task.role} 第 {attempt} 次交付合格（{len(result.content)} 字）")
                return result
            print(f"  [×] {task.role} 第 {attempt} 次交付不合格，打回重做……")
        raise RuntimeError(f"任务 {task.task_id} 多次重试仍不合格")

    # ----- 汇总 -----
    def run(self, goal: str) -> str:
        tasks = self.plan(goal)
        # 子任务相互独立 → 并行执行（真实场景即并行调用多个 LLM）
        with ThreadPoolExecutor(max_workers=3) as pool:
            results = list(pool.map(self.run_task, tasks))

        print("\n[Supervisor] 全部子任务完成，汇总简报：")
        report_lines = [f"# 调研简报：{goal}\n"]
        for task, result in zip(tasks, results):
            report_lines.append(f"## {task.role}（第 {result.attempts} 次交付）")
            report_lines.append(result.content + "\n")
        report = "\n".join(report_lines)
        return report


if __name__ == "__main__":
    supervisor = Supervisor()
    report = supervisor.run("AI Agent 行业是否值得投入？")
    print("\n" + "=" * 60)
    print(report)
