# Zero to Agent · 从零到 Agent

🌀 从 Agent 循环到多智能体集群 —— 10 章系统教程 + 5 个零依赖可运行示例 + 交互式学习仪表盘

一套面向有 Python 基础开发者的 AI Agent 开发体系化教程：10 章理论 + 5 个可运行示例 + 1 个交互式学习仪表盘。**零付费 API 依赖**——所有示例用 mock LLM 实现，聚焦机制本身。

## 学习路径

| 阶段 | 章节 | 主题 |
|---|---|---|
| 🟢 入门 | [01](modules/01-agent-导论.md) | Agent 导论：什么是 Agent、架构循环、生态地图 |
| 🟢 入门 | [02](modules/02-llm基础与prompt工程.md) | LLM 基础与 Prompt 工程、结构化输出 |
| 🟡 核心 | [03](modules/03-工具调用function-calling.md) | Function Calling 原理与工具设计 |
| 🟡 核心 | [04](modules/04-推理与规划模式.md) | ReAct / Plan-and-Execute / Reflexion / ToT |
| 🟡 核心 | [05](modules/05-记忆系统与RAG.md) | 短期/长期记忆、RAG 全流程 |
| 🟠 进阶 | [06](modules/06-MCP协议与外部集成.md) | MCP 协议与外部集成 |
| 🟠 进阶 | [07](modules/07-多智能体系统.md) | 多智能体编排模式与工程实践 |
| 🟠 进阶 | [08](modules/08-评测调试与可观测性.md) | 评测、Tracing、失败模式分析 |
| 🔴 生产 | [09](modules/09-安全与生产化.md) | Prompt Injection 防御、成本与可靠性 |
| 🔴 生产 | [10](modules/10-实战项目.md) | 实战：端到端构建研究型 Agent |

## 配套工具

### 📊 学习仪表盘（tracker/）
交互式追踪学习进度 + 20 道自测题：

```bash
cd tracker
npm run dev        # 打开 http://localhost:7100/
```

### 🧪 可运行示例（examples/）
仅用 Python 标准库，直接 `python 文件名.py` 运行：

| 示例 | 学什么 |
|---|---|
| `01_minimal_agent_loop.py` | 最小 Agent 循环骨架 |
| `02_tool_registry.py` | 工具注册表 + 安全 dispatch + 错误处理 |
| `03_react_trace.py` | ReAct 循环完整轨迹 |
| `04_memory_rag.py` | TF-IDF 迷你记忆检索 |
| `05_supervisor_swarm.py` | Supervisor 编排多 Worker |

详见 [examples/README.md](examples/README.md)。

## 建议学法
1. 按章节顺序读，每章约 30–60 分钟；
2. 读完一章立刻跑对应示例并动手改它；
3. 用仪表盘勾选进度、自测题检验（≥80 分再进下一章）；
4. 第 10 章把 mock 换成真实 LLM API，完成属于你的第一个完整 Agent。
