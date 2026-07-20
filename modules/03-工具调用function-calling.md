# 模块 03：工具调用 Function Calling

> 学习目标：理解 Function Calling 的完整工作机制，掌握 tool schema 与工具结果的设计原则，会处理并行调用、工具膨胀、重试与幂等等工程问题，并能手写一个不依赖任何 API 的 mini 工具调用循环。

---

## 3.1 为什么需要 Function Calling

裸的 LLM 只有两种能力：**接收文本、生成文本**。它不知道今天的天气、不能查数据库、不能发邮件。要让 LLM 驱动真实世界的动作，最朴素的做法是"约定格式"：在 System Prompt 里告诉模型"想调用工具就输出 `CALL: weather(city=北京)`"，然后由宿主程序解析这段文本并执行。

Function Calling 是这一思路的**工程化与协议化**：

- 工具以 **JSON Schema** 结构化声明，而不是散落在 Prompt 的散文里；
- 模型被专门训练/微调过，能输出**结构化的调用请求**（tool call），而不是夹在自然语言里的指令字符串；
- 协议规定了**多轮对话中工具结果如何回填**（tool message），让模型把执行结果纳入后续推理。

一句话概括：**Function Calling 把"模型想让程序做什么"变成了有类型、有约束、可校验的结构化数据接口。**

---

## 3.2 Function Calling 工作原理：一次完整的四步循环

一次工具调用对话的标准生命周期如下：

```
┌─────────┐   ① 用户消息 + tools 声明    ┌────────┐
│ 宿主程序 │ ───────────────────────────▶ │  LLM   │
└─────────┘                              └────────┘
     ▲                                       │ ② 输出结构化调用请求
     │                                       ▼  tool_call{name, arguments(JSON)}
     │  ④ 回填 tool message(role=tool) ┌──────────┐
     └───────────────────────────────── │ 宿主程序  │
                                        │ 解析→执行  │ ③ dispatch 到真实函数
                                        └──────────┘
```

1. **声明（Tool Schema）**：宿主程序把可用工具的 name、description、parameters（JSON Schema）连同用户消息一起发给模型。
2. **请求（Tool Call）**：模型决定不直接回答，而是输出一条结构化调用请求：`name` + `arguments`（JSON 字符串）。注意：**模型只生成请求，不执行任何东西**——它没有手，手在宿主程序里。
3. **执行（Dispatch）**：宿主程序按 name 在注册表里找到真实函数，解析 arguments，执行，拿到结果或错误。
4. **回填（Tool Message）**：把执行结果以 `role=tool` 的消息追加到对话历史，再次请求模型。模型据此生成最终答复，或发起下一轮工具调用。

这个循环可能重复多轮（查天气 → 查日历 → 综合建议），直到模型输出纯文本答复为止。这正是后续模块 ReAct 与 Agent Loop 的底层原语。

**关键认知**：模型输出的 arguments 只是"它认为该填的参数"，宿主程序必须把它当**不可信输入**对待——校验、白名单、超时、权限控制缺一不可（详见模块 09）。

---

## 3.3 JSON Schema 设计最佳实践

工具 Schema 是给模型看的"API 文档"。模型填参质量的上限，基本由你的 Schema 质量决定。

### 命名（name）

- 用 `snake_case` 动词短语：`get_weather`、`search_documents`，一眼可读；
- 加领域前缀避免歧义：`calendar_create_event` 优于 `create`；
- 保持动词一致性：查询类统一用 `get_`/`search_`，写操作用 `create_`/`update_`/`delete_`，模型更容易归纳规律。

### 描述（description）

Description 是模型判断"何时用这个工具"的唯一依据，要回答三个问题：**做什么、什么时候用、什么时候别用**。

```json
{
  "name": "get_weather",
  "description": "查询指定城市的实时天气（温度、天气状况）。当用户询问当前或当天天气时使用；不支持未来多日预报，预报请用 get_forecast。",
  "parameters": { ... }
}
```

反例：`"description": "天气工具"`——模型无法据此区分它和另一个气象工具。

### 参数约束（parameters）

- **能用 enum 就不用自由文本**：`"unit": {"enum": ["celsius", "fahrenheit"]}`，从根上消灭非法值；
- **写明格式约束**：日期用 `"format": "date"` 或 pattern `^\\d{4}-\\d{2}-\\d{2}$`，并在描述里给示例；
- **required 最小化**：只把没有默认值的参数列入 required，其余给 default；
- **参数数量克制**：经验法则，单工具参数超过 6~8 个时，考虑拆分或引入嵌套对象；
- **additionalProperties: false**：拒绝模型幻觉出来的多余参数。

```json
{
  "type": "object",
  "properties": {
    "city": {"type": "string", "description": "城市中文名，如：北京"},
    "unit": {"type": "string", "enum": ["celsius", "fahrenheit"], "default": "celsius"}
  },
  "required": ["city"],
  "additionalProperties": false
}
```

---

## 3.4 工具结果设计：返回什么、错误怎么表达

### 返回内容：给模型"够用的上下文"，不是给人看的报表

- **返回结构化、紧凑的事实**。模型需要的是结论与关键字段，不是完整 dump。查天气返回 `{"temp": 26, "condition": "晴"}` 即可，不要塞 2KB 的原始 API 响应；
- **超长要截断并标注**：搜索结果只给前 N 条 + `truncated: true`，防止撑爆上下文窗口；
- **不要返回"操作成功"四个字**：写操作要回传受影响的对象标识，如 `{"ok": true, "event_id": "evt_123"}`，模型后续步骤可能要用。

### 错误表达：让模型能自我纠正，而不是让循环崩溃

核心原则：**工具执行失败 ≠ 对话失败**。把错误作为正常的 tool message 回填，模型有机会换参数重试或向用户解释。

| 错误类型 | 返回示例 | 模型的合理反应 |
|---|---|---|
| 参数错误 | `{"error": "invalid_param", "message": "city 不能为空"}` | 修正参数重试 |
| 业务错误 | `{"error": "not_found", "message": "未找到该城市"}` | 告知用户/换关键词 |
| 系统错误 | `{"error": "upstream_timeout", "message": "天气服务超时，可稍后重试"}` | 重试或降级 |

要点：错误信息用**模型可读的自然语言 + 机器可判的 error code**双轨表达；永远不要在结果里抛宿主程序的 traceback 原文（既浪费 token 又泄露内部信息）。

---

## 3.5 并行工具调用（Parallel Function Calling）

现代 API 支持模型在**同一轮**输出多个 tool call，例如用户问"北京和上海今天天气对比"，模型一次发出两个 `get_weather` 请求。工程上要注意：

- **并发执行**：独立的 tool call 用线程池/协程并行执行，总耗时 ≈ 最慢的一个，而不是累加；
- **结果按 call_id 回填**：每个 tool message 必须带对应的 `tool_call_id`，顺序错乱会让模型张冠李戴；
- **识别依赖关系**：若 call B 的参数依赖 call A 的结果（`先搜索拿到 id，再按 id 查详情`），模型会分两轮发出——宿主程序不要自作主张并行执行有依赖的调用；
- **限制并发度**：对下游服务有压力的工具加信号量限流。

---

## 3.6 工具组合与数量膨胀

当 Agent 接入的工具从 5 个涨到 50 个，会出现三个问题：

1. **选择困难**：工具描述挤占大量上下文，模型在相似工具间摇摆，误选率上升；
2. **成本与延迟**：每轮请求都要携带全部 schema，token 开销线性增长；
3. **冲突幻觉**：模型可能虚构不存在的工具或参数组合。

常用对策：

| 策略 | 做法 | 适用场景 |
|---|---|---|
| **合并工具** | `read_file`/`write_file`/`append_file` 合并为带 `mode` 参数的 `file_op` | 功能同族、参数高度重叠 |
| **分层/按需加载** | 先用向量检索或分类器选出 Top-K 相关工具，只把这 K 个 schema 发给模型 | 工具总数 > 20 |
| **命名空间分组** | `calendar.*`、`fs.*` 前缀分组，System Prompt 说明分组语义 | 中等规模工具集 |
| **元工具（meta-tool）** | 提供一个 `search_tools` 工具，让模型自己查"有什么工具可用" | 超大规模、开放插件生态（MCP 场景常见，见模块 06） |

经验法则：**单轮暴露给模型的工具控制在 ~20 个以内**；超过之后，工程上的筛选/分组比换更强的模型更有效。

---

## 3.7 重试与幂等

工具调用横跨网络与外部系统，失败是常态。两条原则：

### 重试（Retry）

- **只对可重试错误重试**：超时、429、5xx 可以重试；参数错误（4xx 中的校验失败）重试无意义，应回填给模型修正；
- **指数退避 + 抖动**：`delay = base * 2^n + random(0, jitter)`，避免雪崩；
- **上限明确**：比如最多 3 次，之后把"工具不可用"如实回填给模型，由模型决定降级策略。

### 幂等（Idempotency）

- **读操作天然幂等**，放心重试；
- **写操作必须设计幂等键**：让调用方（或宿主程序）为每次逻辑操作生成 `idempotency_key`，服务端凭键去重——重试不会产生两条订单；
- **状态查询补偿**：对不支持幂等键的外部系统，重试前先查状态（"刚才那笔转账到底成功没？"），再决定补发还是放弃；
- **区分"模型重试"与"系统重试"**：网络层重试对模型透明；逻辑层重试（换参数）由模型发起，属于对话的一部分。

---

## 3.8 代码示例：mini 工具调用循环（无 API，约 60 行）

下面用一个 mock 的"模型"（本地规则）演示完整的 `声明 → 请求 → dispatch → 回填` 循环，包含工具注册表、schema 校验、错误回填与并行 dispatch 的骨架。保存为 `mini_tool_loop.py` 直接运行即可。

```python
"""mini_tool_loop.py — 最小工具调用循环（无需任何 API Key）"""
import json, re

# ---------- ① 工具注册表：schema（给"模型"看）+ 实现（宿主程序执行） ----------
def get_weather(city: str, unit: str = "celsius"):
    data = {"北京": (26, "晴"), "上海": (29, "多云"), "广州": (33, "雷阵雨")}
    if city not in data:
        return {"error": "not_found", "message": f"未收录城市：{city}"}  # 错误也作为结果回填
    t, cond = data[city]
    t = round(t * 9 / 5 + 32) if unit == "fahrenheit" else t
    return {"city": city, "temp": t, "unit": unit, "condition": cond}

def calc(expression: str):
    if not re.fullmatch(r"[\d\s+\-*/().]+", expression):        # 宿主侧安全校验
        return {"error": "invalid_param", "message": "表达式只允许数字与四则运算符"}
    return {"expression": expression, "result": eval(expression)}

TOOLS = {  # name -> (JSON Schema 声明, 真实函数)
    "get_weather": ({"description": "查询城市实时天气。问当前天气时用；不支持预报。",
                     "parameters": {"type": "object", "additionalProperties": False,
                        "properties": {"city": {"type": "string", "description": "城市中文名，如：北京"},
                                       "unit": {"type": "string", "enum": ["celsius", "fahrenheit"],
                                                "default": "celsius"}},
                        "required": ["city"]}}, get_weather),
    "calc": ({"description": "计算数学表达式，如 3*(4+5)。涉及精确计算时必须用本工具。",
              "parameters": {"type": "object", "additionalProperties": False,
                  "properties": {"expression": {"type": "string", "description": "四则运算表达式"}},
                  "required": ["expression"]}}, calc),
}

def validate(name, args):  # 按 schema 做最简校验（真实项目用 jsonschema 库）
    props = TOOLS[name][0]["parameters"]["properties"]
    for k in list(args):
        if k not in props:
            return f"未知参数：{k}"
        if not isinstance(args[k], str):
            return f"参数 {k} 应为字符串"
    missing = [k for k in TOOLS[name][0]["parameters"].get("required", []) if k not in args]
    return f"缺少必填参数：{missing}" if missing else None

def dispatch(call):  # ③ 解析调用请求 -> 执行 -> 标准化结果（含错误）
    name, args = call["name"], call["arguments"]
    if name not in TOOLS:
        return {"error": "unknown_tool", "message": f"工具不存在：{name}"}
    if err := validate(name, args):
        return {"error": "schema_violation", "message": err}
    try:
        return TOOLS[name][1](**args)
    except Exception as e:
        return {"error": "internal", "message": f"{type(e).__name__}: {e}"}

# ---------- ② mock 模型：用本地规则模拟"输出结构化调用请求" ----------
def mock_llm(messages):
    last = messages[-1]["content"]
    if messages[-1]["role"] == "tool":          # 已有工具结果 -> 生成最终答复
        return {"type": "text", "content": f"根据工具结果：{last}"}
    calls = []
    for m in re.finditer(r"(北京|上海|广州|深圳)的?天气", last):
        calls.append({"name": "get_weather", "arguments": {"city": m.group(1)}})
    if m := re.search(r"计算[:：]?\s*(.+)", last):
        calls.append({"name": "calc", "arguments": {"expression": m.group(1).strip()}})
    return {"type": "tool_calls", "calls": calls} if calls else \
           {"type": "text", "content": "抱歉，我只会查天气和算数。"}

# ---------- ④ Agent Loop：请求 -> dispatch -> 回填，直到模型输出纯文本 ----------
def run(user_query, max_rounds=4):
    messages = [{"role": "user", "content": user_query}]
    for _ in range(max_rounds):
        out = mock_llm(messages)
        if out["type"] == "text":
            return out["content"]
        for call in out["calls"]:               # 多个 tool call 可在此并行 dispatch
            result = dispatch(call)
            messages.append({"role": "assistant", "content": json.dumps(call, ensure_ascii=False)})
            messages.append({"role": "tool", "content": json.dumps(result, ensure_ascii=False)})
    return "超过最大轮次，终止。"

if __name__ == "__main__":
    print(run("北京和上海的天气怎么样？"))        # 并行调用两个 get_weather
    print(run("计算: 3*(4+5)"))                  # 单工具调用
    print(run("深圳天气"))                        # 演示错误回填路径
```

运行输出（示例）：

```
根据工具结果：{"city": "上海", "temp": 29, "unit": "celsius", "condition": "多云"}
根据工具结果：{"expression": "3*(4+5)", "result": 27}
根据工具结果：{"error": "not_found", "message": "未收录城市：深圳"}
```

（说明：这个 mock 模型只看最后一条 tool message 收尾，所以第一问虽然并行 dispatch 了北京和上海两次调用，最终答复引用的只是上海的结果。真实 LLM 会综合本轮所有 tool message 作答——这正是 mock 与真实模型的差别所在。）

对照 3.2 的四步循环逐行读这段代码：`TOOLS` 对应"声明"，`mock_llm` 输出 `tool_calls` 对应"请求"，`dispatch` 对应"执行"，`messages.append(role="tool")` 对应"回填"。真实系统中只需把 `mock_llm` 换成真正的 API 调用，其余骨架几乎原样保留。

---

## 3.9 常见坑速查

| 坑 | 现象 | 对策 |
|---|---|---|
| description 写太简略 | 模型该用不用、乱用工具 | 写清"何时用/何时不用"，给边界示例 |
| 参数无 enum/格式约束 | 模型填出 `"unit": "摄氏度"` 这类非法值 | enum + pattern + additionalProperties:false |
| 错误直接抛异常中断循环 | 一次超时整个 Agent 崩溃 | 错误结构化回填，让模型降级或重试 |
| 工具结果原样 dump | 上下文窗口被大 JSON 撑爆 | 裁剪字段、截断并标注 truncated |
| 工具越加越多 | 误选率上升、成本暴涨 | 合并同族工具、Top-K 筛选、元工具 |
| 写操作裸重试 | 重复下单/重复扣款 | 幂等键 + 重试前状态查询 |
| 盲信模型给的参数 | 路径穿越、注入等安全问题 | 宿主侧白名单校验（见模块 09） |

---

## 3.10 练习

1. **Schema 打磨**：为本模块示例新增一个 `search_files(directory, pattern, max_results=10)` 工具。要求：写出符合 3.3 规范的完整 JSON Schema（含 enum/pattern 约束、default、清晰的 description），并在 `validate()` 中补充对 `max_results` 整数类型的校验。
2. **错误回填实验**：故意让 `calc` 收到 `"3+*"`（语法错误）和 `"__import__('os')"`（非法字符）两种输入，观察示例程序的不同返回。然后修改 `mock_llm`，使其在收到 `error` 类型的 tool message 时，能把错误信息翻译成一句面向用户的友好解释，而不是原样转述 JSON。
3. **并行与幂等**：(a) 用 `concurrent.futures.ThreadPoolExecutor` 改造 `run()` 中的 dispatch 循环，使多个 tool call 真正并行执行，并打印总耗时对比串行版本；(b) 假设你要新增一个"创建订单"工具，写出它的幂等键设计方案：键由谁生成、放哪个字段、服务端如何凭键去重、重试流程如何配合。

---

## 3.11 延伸阅读

- OpenAI 官方文档《Function Calling Guide》—— tool schema 与 tool call 消息的权威定义
- Anthropic 官方文档《Tool Use (Function Calling)》—— 另一主流 API 的对照实现，注意异同
- JSON Schema 官方规范（json-schema.org）—— 参数约束表达能力的完整参考
- 《Building effective agents》（Anthropic 工程博客）—— 工具设计与 Agent 工作流的工程经验
- Google《Agents》白皮书（2024）—— 其中 Tools 章节对 Extensions/Functions 的分类视角
- 本教程模块 04（推理与规划模式）—— 工具调用循环如何升级为 ReAct 与规划器
- 本教程模块 06（MCP 协议与外部集成）—— 工具生态规模化后的协议化方案

---

**小结**：Function Calling 的本质是一份结构化契约——模型负责"表达意图"，宿主程序负责"安全地执行"。写好 schema 决定模型会不会用对工具，设计好结果与错误决定循环能不能自愈，而并行、控量、幂等决定了它能否走出 demo、进入生产。
