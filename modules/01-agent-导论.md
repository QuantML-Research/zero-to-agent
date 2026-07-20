# 第 1 章 · Agent 导论

> 本章回答一个根本问题：**什么是 AI Agent？它和普通的 LLM 应用、工作流到底有什么不同？**
> 学完之后，你应该能独立判断一个场景"该不该上 Agent"，并能手写一个最小可运行的 Agent 循环。

---

## 1. 学习目标

完成本章后，你将能够：

1. 用一句话给"AI Agent"下定义，并说出它的五大组成要素（LLM、工具、记忆、规划、行动）。
2. 说清楚 Anthropic 对 **Workflow（工作流）** 与 **Agent（智能体）** 的经典区分，并能举出各自适用的例子。
3. 画出 Agent 的核心架构循环：**感知（Perceive）→ 思考（Think）→ 行动（Act）→ 观察（Observe）**。
4. 从 AutoGPT 讲到现代 coding agent，梳理 Agent 技术发展的关键节点。
5. 在主流生态（LangChain / LlamaIndex / CrewAI / AutoGen / Claude Code / Kimi 等）中定位自己该学、该用什么。
6. 面对一个真实需求，能判断"该用 Agent、该用 Workflow、还是一段普通代码就够了"。

---

## 2. 什么是 AI Agent

### 2.1 一句话定义

> **AI Agent 是一个以大语言模型为"大脑"，能够自主进行规划、调用工具、维护记忆，并在多轮循环中采取行动、根据环境反馈持续修正行为，直至完成目标的系统。**

更简洁的公式化表达：

```
Agent = LLM（大脑） + Tools（手） + Memory（记忆） + Planning（规划） + Action Loop（行动循环）
```

五个要素缺一不可，这正是 Agent 与"一个聊天机器人"的本质区别：

| 要素 | 作用 | 类比人体 |
| --- | --- | --- |
| **LLM** | 理解意图、推理、生成决策与文本 | 大脑 |
| **Tools（工具）** | 读写文件、搜索网页、执行代码、调用 API | 手与感官的延伸 |
| **Memory（记忆）** | 记住上下文、历史步骤、用户偏好、中间结果 | 短期/长期记忆 |
| **Planning（规划）** | 把大目标拆成子任务，决定下一步做什么 | 前额叶的规划能力 |
| **Action Loop（行动循环）** | 不是"一问一答"，而是多轮"做—看—再想"的循环 | 试错学习的动作系统 |

### 2.2 一个直觉对比

- 你问 ChatGPT："帮我写一个计算斐波那契数列的函数。"——它输出一段代码，任务结束。这是 **LLM 应用**。
- 你对一个 coding agent 说："帮我修复这个仓库里 `tests/test_fib.py` 的测试失败。"——它会自己去读文件、跑测试、看报错、改代码、再跑测试、反复迭代，直到测试通过。这是 **Agent**。

区别不在于模型更聪明，而在于**系统形态**：后者把模型放进了一个带工具、带反馈的循环里。

---

## 3. Agent 与普通 LLM 应用 / Workflow 的区别

### 3.1 Anthropic 的经典区分

Anthropic 在《Building Effective Agents》一文中给出了目前业界引用最广的区分：

- **Workflow（工作流）**：LLM 和工具被**预先编排好的代码路径**所驱动。步骤、顺序、分支条件是人写死的，模型只是在其中某些节点"填空"。
- **Agent（智能体）**：LLM **动态地指挥自己的流程和工具使用**，自己决定下一步做什么、做多久、何时停止。

一句话概括：**Workflow 是人编排模型，Agent 是模型编排自己。**

### 3.2 三种系统形态对比

| 维度 | 普通 LLM 应用 | Workflow | Agent |
| --- | --- | --- | --- |
| 交互模式 | 一问一答 | 固定的多步流水线 | 开放的多轮循环 |
| 决策权 | 无决策，只生成 | 分支由代码决定 | 路径由模型动态决定 |
| 工具使用 | 无或单次 | 按脚本固定调用 | 模型自主选择何时用、用哪个 |
| 可预测性 | 高 | 高 | 较低 |
| 成本/延迟 | 低 | 中 | 高（多轮调用） |
| 典型例子 | 翻译、润色、问答 | RAG 检索增强、固定审核流水线 | 自动修 bug、深度调研、数据分析 |

### 3.3 一个判断口诀

> **路径可预测，写 Workflow；路径不可预测，才需要 Agent；单步能完成，两者都不需要。**

实践中，大量被包装成"Agent"的产品其实是 Workflow——这不是坏事，Workflow 往往更稳定、更便宜。第 7 节的"何时不该用 Agent"会进一步展开。

---

## 4. 核心架构循环：感知 → 思考 → 行动 → 观察

几乎所有 Agent 框架的底层都是同一个循环：

```
        ┌─────────────────────────────────────┐
        │                                     │
        ▼                                     │
   感知 Perceive ──► 思考 Think ──► 行动 Act ──► 观察 Observe
   (读取任务/环境)   (推理下一步)   (调用工具/输出)  (读取执行结果)
```

1. **感知（Perceive）**：获取当前状态——用户指令、文件内容、上一轮的执行结果、报错信息。
2. **思考（Think）**：LLM 基于目标和观察进行推理："现在进展到哪一步了？下一步该做什么？"
3. **行动（Act）**：执行一个具体动作——调用某个工具、写一段代码、或向用户输出最终答案。
4. **观察（Observe）**：读取行动的结果（工具返回值、测试输出、错误堆栈），作为下一轮"感知"的输入。

循环持续，直到模型判断"任务完成"或达到步数上限。

这个循环的学术源头之一是 **ReAct**（Reasoning + Acting，Yao et al., 2022）：让模型把"推理轨迹（Thought）"和"行动（Action）/观察（Observation）"交错写在同一个输出里，从而把推理过程显式化。后续章节的 Function Calling 本质上是用更结构化的方式（JSON）实现同一个思想。

---

## 5. 动手：一个最小 Agent 循环（约 40 行）

下面这个例子**不需要任何 API Key**——用规则函数 mock 一个"LLM 决策者"，但循环结构、工具注册表、观察反馈与真实 Agent 完全一致。读懂它，你就抓住了所有 Agent 框架的骨架。

```python
"""最小 Agent 循环：mock LLM + 工具 + 记忆 + 循环。"""
import operator, re

# ── 工具层：Agent 的"手" ──────────────────────────────
def calculator(expr: str) -> str:
    """安全地计算加减乘除表达式。"""
    if not re.fullmatch(r"[\d\s+\-*/().]+", expr):
        return "错误：表达式含非法字符"
    try:
        return str(eval(expr))  # noqa: S307（仅教学演示，生产勿用裸 eval）
    except Exception as e:
        return f"错误：{e}"

TOOLS = {"calculator": calculator}

# ── 决策层：mock 一个 LLM（真实场景替换为 API 调用）────
def mock_llm(task: str, memory: list) -> dict:
    if not memory:  # 第一轮：规划——先算数
        expr = re.search(r"[\d\s+\-*/().]+", task).group()
        return {"thought": "需要先计算表达式", "action": "calculator",
                "action_input": expr.strip()}
    # 之后：已有观察结果，输出最终答案
    return {"thought": "计算完成，可以回答用户", "action": "finish",
            "action_input": f"答案是 {memory[-1]['observation']}"}

# ── 记忆层：记录 Thought/Action/Observation 轨迹 ──────
def run_agent(task: str, max_steps: int = 6) -> str:
    memory = []
    for step in range(1, max_steps + 1):
        decision = mock_llm(task, memory)          # 感知 + 思考
        print(f"[{step}] Thought: {decision['thought']}")
        action, arg = decision["action"], decision["action_input"]
        if action == "finish":                     # 终止条件
            return arg
        observation = TOOLS[action](arg)           # 行动
        print(f"[{step}] Action: {action}({arg!r}) → {observation}")
        memory.append({"decision": decision, "observation": observation})
    return "达到最大步数，任务未完成"

if __name__ == "__main__":
    print(run_agent("帮我算一下 (128 + 256) * 3 等于多少"))
```

运行输出：

```
[1] Thought: 需要先计算表达式
[1] Action: calculator('(128 + 256) * 3') → 1152
[2] Thought: 计算完成，可以回答用户
答案是 1152
```

**要点解读**：

- `mock_llm` 是唯一的"假"部分；换成真实的 LLM API（让它输出 JSON 格式的 `thought/action/action_input`），这就是 ReAct 的雏形。
- `memory` 列表就是最简单的**情景记忆**：每轮的决策与观察都被追加进去，供下一轮参考。
- `max_steps` 是必备的**安全护栏**：真实 Agent 必须有步数/预算上限，否则可能陷入死循环烧光 token。

---

## 6. Agent 发展简史

| 时间 | 里程碑 | 意义 |
| --- | --- | --- |
| 2022.10 | **ReAct** 论文（Yao et al.） | 确立"推理 + 行动"交错的基本范式 |
| 2022.11 | ChatGPT 发布 | 指令遵循能力爆发，Agent 有了可用的"大脑" |
| 2023.03 | **AutoGPT** | 第一次让大众看到"自主循环 Agent"的形态（也暴露了失控、死循环等问题） |
| 2023.03 | **Toolformer** 论文（Meta） | 证明模型可以自学"何时调用工具" |
| 2023.06 | OpenAI **Function Calling** | 工具调用从"提示词技巧"变成结构化 API 能力 |
| 2023 下半年 | LangChain Agents、AutoGen、CrewAI 兴起 | 框架与多智能体（Multi-Agent）生态成形 |
| 2024 年 | **Claude Code**、Devin、Cursor Agent 等 coding agent | Agent 在编程场景率先达到生产可用 |
| 2024.11 | Anthropic 发布 **MCP**（Model Context Protocol） | 工具/数据源接入开始标准化 |
| 2024.12 | Anthropic《Building Effective Agents》 | 业界共识：简单可组合的 Workflow 优先，Agent 用在刀刃上 |
| 2025 年 | 通用 Agent（Manus、Kimi 等）与深度研究（Deep Research）产品化 | 长时程、多工具、可交付复杂成果的 Agent 进入主流 |

一条清晰的主线：**从"提示词里假装会调工具"（ReAct）→ "API 原生支持工具"（Function Calling）→ "工具接入标准化"（MCP）→ "垂直场景做到生产级可靠"（coding agent）**。Agent 的能力边界，一直是被模型能力和工程规范共同撑大的。

---

## 7. 主流生态地图

### 7.1 编排框架（用来"造"Agent）

| 框架 | 定位 | 特点 |
| --- | --- | --- |
| **LangChain / LangGraph** | 最主流的编排框架 | 生态最大；LangGraph 用"图"显式建模 Agent 状态机，适合复杂可控流程 |
| **LlamaIndex** | 以数据/RAG 为中心的框架 | 检索、索引、知识库能力最强，也提供 Agent 抽象 |
| **CrewAI** | 多智能体协作 | "角色 + 任务 + 流程"的隐喻，上手快，适合多角色分工场景 |
| **AutoGen（微软）** | 多智能体对话框架 | 强调多个 Agent 之间通过对话协作，学术研究友好 |
| **OpenAI Agents SDK（原 Swarm）** | 轻量官方 SDK | handoff（交接）抽象简洁，绑定 OpenAI 生态 |

### 7.2 成品 Agent（直接"用"的 Agent）

| 产品 | 定位 |
| --- | --- |
| **Claude Code** | 终端里的 coding agent，长任务与代码库理解能力强 |
| **Kimi** | 通用对话 + 长上下文 Agent，支持联网、文件、自动化任务 |
| **Cursor / Windsurf** | IDE 内置的 coding agent |
| **Manus** | 通用型自主 Agent，擅长长链条调研与交付 |

### 7.3 选型建议（对学习者）

- **学原理**：先手写循环（如本章示例），再看 LangGraph 的状态机抽象。
- **做知识库问答**：LlamaIndex。
- **做多角色协作 demo**：CrewAI。
- **做生产级应用**：优先"Workflow 优先、按需引入 Agent 节点"，框架反而其次。

---

## 8. 何时该用 Agent，何时不该用

### 8.1 适合用 Agent 的信号

- **路径不可预测**：事先无法写死步骤，需要根据中间结果动态决策（如修 bug、深度调研）。
- **需要多工具组合**：任务天然要跨越搜索、代码执行、文件读写等多个工具。
- **容错性较好**：中间步骤可以出错重试，最终有人工或自动化校验兜底。
- **价值密度高**：一次成功交付的价值足以覆盖多轮调用的成本（coding、调研报告是典型）。

### 8.2 不该用 Agent 的信号（重要！）

- **路径清晰固定** → 用 Workflow 或普通代码。能用 100 行 Python 写死的流程，不要让模型"自由发挥"。
- **单步即可完成** → 直接调一次 LLM。
- **对可靠性/延迟要求极高**（如支付、风控的实时决策）→ Agent 的多轮不确定性是负债。
- **预算敏感的高频场景** → Agent 一次任务可能消耗十几次调用，成本要算账。

> **工程箴言**：Anthropic 的建议是——**从最简单的方案开始，只在复杂度真正带来收益时才增加复杂度。** 最好的 Agent 系统往往是"最少 Agent 成分"的系统。

---

## 9. 常见坑（新手最容易踩的）

1. **把"接了几个工具"当成 Agent**：没有循环与动态决策的系统只是 Workflow。
2. **不设步数上限**：模型可能在两个动作间震荡，死循环烧光预算。
3. **把工具报错原样吞掉**：错误信息恰恰是最有价值的 Observation，要完整喂回给模型。
4. **上下文无限膨胀**：长任务中 memory 需要压缩/摘要，否则很快超出上下文窗口（第 5 章详述）。
5. **先选框架再想问题**：框架是放大器不是发动机，问题拆解错了，换什么框架都没用。

---

## 10. 练习题

1. **概念辨析**：客服场景中，"根据用户问题类型走固定话术树，每个节点用 LLM 润色回复"是 Workflow 还是 Agent？如果改成"LLM 自主决定查订单、查物流、退款，直到用户问题解决"，形态发生了什么变化？请说明判断依据。
2. **动手改代码**：给本章的最小 Agent 增加第二个工具 `get_current_time()`（返回固定时间字符串即可），并修改 `mock_llm`，让它能处理"现在几点？再过 90 分钟是几点？"这类需要先取时间、再计算的复合任务。运行并粘贴轨迹。
3. **架构判断**：公司想做一个"每天自动汇总 20 个指定网页的更新并邮件发送"的功能。请从路径可预测性、工具组合、成本三个角度分析：应该用普通脚本、Workflow 还是 Agent？写出你的结论与理由。

---

## 11. 延伸阅读

以下均为真实存在的经典文献/文章，建议按顺序阅读：

1. **《ReAct: Synergizing Reasoning and Acting in Language Models》**（Yao et al., 2022）——Agent 循环范式的奠基论文。
2. **《Toolformer: Language Models Can Teach Themselves to Use Tools》**（Schick et al., Meta, 2023）——模型自主学习工具调用。
3. **《Building Effective Agents》**（Anthropic Engineering Blog, 2024）——workflow vs agent 区分的出处，工程实践必读。
4. **《A Survey on LLM-based Autonomous Agents》**（Wang et al., 2023）——Agent 技术全景综述。
5. **《LLM Powered Autonomous Agents》**（Lilian Weng, OpenAI Blog, 2023）——"Agent = LLM + Planning + Memory + Tool Use"公式化拆解的经典博文。
6. **《Introducing the Model Context Protocol》**（Anthropic, 2024）——工具接入标准化的起点，第 6 章将深入。

---

> 下一章预告：**《LLM 基础与 Prompt 工程》**——Agent 的"大脑"如何工作，以及如何通过提示词精确地驱动它。
