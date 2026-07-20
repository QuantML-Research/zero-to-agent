# Agent 开发示例集（examples/）

五个零依赖、可独立运行的 Python 示例，覆盖 Agent 开发最核心的五块机制。
所有示例只用 Python 3 标准库，不需要任何 API Key——需要 LLM 的地方全部
用 mock/规则实现，让你聚焦**机制本身**而非某个厂商的 API 用法。

## 运行环境

- Python 3.9+（推荐 3.10+，代码使用了 `X | None` 类型标注语法）
- 无第三方依赖

## 示例一览

| 文件 | 主题 | 运行命令 |
| --- | --- | --- |
| `01_minimal_agent_loop.py` | 最小 Agent 循环（mock LLM） | `python 01_minimal_agent_loop.py` |
| `02_tool_registry.py` | 工具注册表 + dispatch + 错误处理 | `python 02_tool_registry.py` |
| `03_react_trace.py` | ReAct 循环并打印轨迹 | `python 03_react_trace.py` |
| `04_memory_rag.py` | TF-IDF 迷你记忆检索 | `python 04_memory_rag.py` |
| `05_supervisor_swarm.py` | Supervisor 编排 3 个 worker | `python 05_supervisor_swarm.py` |

在 `examples/` 目录下直接执行对应命令即可，每个文件会在 1 秒内跑完
并打印完整过程。

## 各示例学习要点

### 01 最小 Agent 循环

**一句话**：Agent 的本质是一个循环——`感知 → 决策 → 执行 → 反馈 → 再决策`。

- 看 `run_agent()` 的 for 循环：它就是所有 Agent 框架的共同骨架。
- 注意两个分支：LLM 返回 `final_answer` 则收工；返回 `tool_call` 则执行工具
  并把结果**追加到消息历史**，进入下一轮。
- 注意 `max_steps`：必须设上限，真实 LLM 可能永远不收敛。

### 02 工具注册表 + 错误处理

**一句话**：生产级工具层 = 注册（schema 声明）+ 安全分发 + 结构化错误。

- `ToolRegistry.describe()` 生成的 schema 列表，就是发给真实 LLM 的
  tools 描述（OpenAI Function Calling / MCP server 同构）。
- `dispatch()` 演示四类错误：工具不存在、缺参数、类型不符、运行时异常——
  全部返回 `{"ok": False, "error": {...}}`，让 LLM 有机会自我修正，
  而不是让进程崩溃。

### 03 ReAct 轨迹

**一句话**：ReAct = Thought → Action → Observation 交织推进，
轨迹（trace）是调试 Agent 的第一手资料。

- 观察一个多跳问题（两人身高比较）如何被拆成 2 次检索 + 1 次总结。
- 每一步的 Thought 都依赖上一步的 Observation——推理与行动交织，
  而非一次性规划，这是 ReAct 区别于 Plan-and-Execute 的关键。
- 结尾的轨迹统计（轮数、调用序列、是否得出答案）是评估 Agent 行为
  的最基础指标。

### 04 TF-IDF 迷你记忆检索

**一句话**：RAG 的核心动作是「按相关度检索记忆并注入 prompt」，
检索的本质是相似度排序，零依赖也能实现。

- 完整走完 `分词 → TF → IDF → 余弦相似度 → Top-K` 全流程。
- 理解 IDF 的直觉：越稀有的词区分度越高（"花生过敏"比"用户"更能定位记忆）。
- 看 `build_prompt()`：检索结果如何变成 prompt 的一部分——这就是
  向量数据库 + Embedding 方案的教学版替身。

### 05 Supervisor 编排多 Worker

**一句话**：复杂任务交给 Supervisor-Worker 架构——主管拆解、派发、
校验、汇总，专家各司其职。

- 看 `Task` 数据类：Supervisor 与 worker 之间用**结构化工单**通信，
  字段越清晰，协作越可靠。
- 看校验门禁：`validate()` 是二值的，不合格就打回重做（示例中
  「风险分析师」第一次故意敷衍，演示重试机制）。
- 三个 worker 相互独立，用 `ThreadPoolExecutor` 并行执行——
  真实场景即并行调用多个 LLM，这是多 Agent 系统吞吐量的关键。

## 学习路径建议

1. 先跑通 01，把循环的每一步用打印盯住，建立「Agent = 循环」的直觉。
2. 02 和 03 分别加深两个维度：**工具层的工程健壮性**与**推理层的可观测性**。
3. 04 补上记忆维度，理解 RAG 如何给 Agent 装上「长期记忆」。
4. 05 把前面所有概念组装起来：一个 worker 就是一个带工具（01/02）、
   会推理（03）、有记忆（04）的完整 Agent，Supervisor 是它们的编排者。

## 常见问题

- **为什么不用真实 LLM？** 教程目标是讲清机制。mock 让每一步输出
  确定、可复现、可逐行对照；理解机制后，把 `MockLLM` 换成一次真实的
  API 调用即可，其余代码原封不动。
- **Windows 终端中文乱码？** 先执行 `chcp 65001` 切换到 UTF-8，
  或使用 Windows Terminal / VS Code 终端运行。
