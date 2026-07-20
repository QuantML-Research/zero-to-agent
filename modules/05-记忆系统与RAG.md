# 第 5 章 · 记忆系统与 RAG

> 没有记忆的 Agent 只是一个无状态的函数：每次调用都从零开始。记忆系统让 Agent 能够跨轮次、跨会话积累经验，而 RAG（Retrieval-Augmented Generation）让 Agent 能够突破上下文窗口与训练数据的边界，按需调用外部知识。本章把两者统一在「如何管理 Agent 的知识」这一框架下讲解。

## 学习目标

学完本章，你应当能够：

1. 区分**短期记忆**与**长期记忆**，并针对场景选择合适的实现（滑动窗口、摘要压缩、向量库、事实抽取）。
2. 完整描述 **RAG 全流程**——chunking、embedding、检索、重排（rerank）、生成——并知道每一环的典型失效模式。
3. 理解 **Agentic RAG** 的思想：把检索降级为 Agent 可自由调用的工具，而非固定流水线。
4. 设计**记忆写入策略**：什么该记、什么该遗忘、如何过期。
5. 识别并规避**检索噪声**与**上下文污染**这两类最常见的工程事故。
6. 用纯 Python（零依赖）实现一个 TF-IDF 迷你向量检索 + 记忆读写系统。

---

## 5.1 为什么 Agent 需要记忆

LLM 本身是无状态的：每次请求只看到你这次塞进去的 prompt。所谓「模型记住了你」，全部是**应用层把戏**——把历史内容重新拼进上下文。因此，记忆系统的本质是回答三个问题：

- **存什么**（写入策略）：原始对话？提炼后的事实？用户偏好？
- **怎么取**（检索策略）：按时间顺序？按相关性？按重要性？
- **放多少**（预算策略）：上下文窗口是稀缺资源，每一 token 都在和系统提示、工具定义、用户当前输入抢位置。

一张总览表：

| 维度 | 短期记忆（Working Memory） | 长期记忆（Long-term Memory） |
|---|---|---|
| 类比 | 人脑的工作记忆 / 桌面 | 笔记本 / 资料库 |
| 载体 | 对话历史数组，直接进 prompt | 外部存储：向量库、KV 库、关系库 |
| 生命周期 | 单次会话内 | 跨会话、可持久化 |
| 容量问题 | 受上下文窗口限制，必须压缩 | 受检索质量限制，必须索引 |
| 典型技术 | 滑动窗口、摘要压缩 | Embedding 检索、事实抽取、用户画像 |
| 失效模式 | 关键信息被截断、摘要失真 | 检索噪声、记忆过期、隐私泄漏 |

---

## 5.2 短期记忆：管好这扇窗

### 5.2.1 朴素方案：完整对话历史

```python
messages = [
    {"role": "system", "content": "你是一个助手"},
    {"role": "user", "content": "..."},
    {"role": "assistant", "content": "..."},
    # ... 每轮追加
]
```

优点：零信息损失。缺点：token 成本线性增长，撞到上下文上限只是时间问题；而且过长的历史会稀释模型的注意力，出现「迷失在中间」（lost in the middle）现象——模型对开头和结尾的内容记得牢，对中间的内容容易忽略。

### 5.2.2 滑动窗口（Sliding Window）

只保留最近 N 轮：

```python
def sliding_window(messages, max_turns=10):
    system = [m for m in messages if m["role"] == "system"]
    turns = [m for m in messages if m["role"] != "system"]
    return system + turns[-max_turns * 2:]  # user+assistant 算一轮
```

**关键细节**：system prompt 必须永远保留，裁剪只针对对话轮次；另外要小心切断「成对」的结构——如果对话中包含 tool 调用，`tool` 消息必须和它对应的 `assistant`（带 tool_calls）消息共存亡，否则 API 会直接报错。

### 5.2.3 上下文压缩（Summarization）

窗口之外的旧内容不直接丢弃，而是压缩成一段滚动摘要：

```
[system] 你是助手。
[system] 会话摘要：用户叫小李，在做 Agent 教程项目，偏好中文回答……
[最近 N 轮原始对话]
```

通常用另一个 LLM 调用定期生成/更新摘要。要点：

- **增量更新**而非全量重算：每积累若干轮，把「旧摘要 + 新增对话」压缩成新摘要，成本 O(增量) 而非 O(总量)。
- **摘要要有结构**：固定字段（用户目标、已确认事实、待办事项）比自由文本更抗漂移。
- **保留最近原始轮次**：摘要只替代旧历史，最近几轮保持原文，避免「二手信息」失真。

两种方案的取舍：

| 方案 | 成本 | 信息保真 | 适用场景 |
|---|---|---|---|
| 滑动窗口 | 低（无额外调用） | 窗口外全丢 | 短任务、闲聊、单轮为主的工具型 Agent |
| 摘要压缩 | 中（周期性 LLM 调用） | 有损但可控 | 长会话、多步骤任务、需要记住早期决策 |

实践中常见的是**组合拳**：最近 6 轮原文 + 更早内容的滚动摘要 + 结构化状态槽（见 5.3.3）。

---

## 5.3 长期记忆：跨会话的知识

长期记忆把信息移出上下文窗口，存进外部存储，需要时再取回来。按组织方式分三类：

### 5.3.1 向量库记忆（Semantic Memory）

把记忆条目（一句话事实、一段经历）做 embedding 后存入向量库，按语义相似度检索。这是目前最主流的方案（Mem0、Zep、LangMem 等都以此为核心）。

```
写入: 文本 → embedding → 向量库（带 metadata: 时间戳、来源、重要性）
读取: query → embedding → top-k 相似记忆 → 注入 prompt
```

适合：开放式、语义化的回忆（「用户之前提到过对芒果过敏吗？」）。

### 5.3.2 事实抽取（Extracted Facts）

不存原文，而是让 LLM 从对话中抽取结构化事实，以三元组或 key-value 形式存储：

```json
{"subject": "用户", "predicate": "职业", "object": "后端工程师", "confidence": 0.9}
```

优点：精确、可查询、可去重、可纠错（「我换工作了」可以精确覆盖旧事实）。缺点：依赖抽取质量，覆盖面受 schema 限制。知识图谱（GraphRAG 的思路）是这条路线的加强版——实体间有了边，就能做多跳推理。

### 5.3.3 用户画像（User Profile）

事实的进一步聚合：一个持续维护的结构化档案。

```json
{
  "name": "小李",
  "preferences": {"language": "zh", "code_style": "简洁"},
  "projects": [{"name": "Agent教程", "status": "进行中"}],
  "updated_at": "2025-01-01"
}
```

画像通常不作为检索结果注入，而是**常驻 system prompt**（它足够小且几乎总是相关的）。画像的更新策略是「写少改精」：只有高置信度、长期稳定的信息才进画像。

> **经验法则**：短期记忆管「刚才说了什么」，向量记忆管「以前发生过什么」，事实/画像管「这个人/这件事是什么样」。三者互补，不要指望一个向量库包打天下。

---

## 5.4 RAG 全流程拆解

RAG 是把「长期记忆」推广到任意外部知识库的通用技术。标准流程五步：

```
文档 → ① chunking → ② embedding → 存入索引
query → embedding → ③ 检索(top-k) → ④ 重排(rerank) → ⑤ 拼入 prompt 生成
```

### 5.4.1 Chunking：切得好，检索就成功了一半

| 策略 | 做法 | 优点 | 缺点 |
|---|---|---|---|
| 固定长度 | 每 500 字符一刀 | 简单 | 切断语义，一句话拦腰截断 |
| 递归分隔符 | 优先按段落/句子边界切 | 语义较完整 | 长度不均 |
| 结构感知 | 按 Markdown 标题、代码块切 | 保留文档逻辑 | 需要解析器 |
| 语义切分 | embedding 相似度低处下刀 | 边界最自然 | 切分本身要花钱 |

两个最重要的工程参数：

- **chunk 大小**：太小则上下文残缺（「它」指代不明），太大则稀释相似度还浪费 prompt 预算。经验起点 300–800 token，按数据调整。
- **重叠（overlap）**：相邻 chunk 重叠 10–15%，缓解边界切断问题。

另外，**metadata 与正文同等重要**：来源文件、章节标题、时间、作者——既能在检索时做过滤（`where source="财务报告"`），也能让生成结果带上可核查的出处。

### 5.4.2 Embedding：文本变向量

embedding 模型把文本映射到高维空间，使语义相近的文本距离相近。选型关注点：语言支持（中英混排场景选多语言模型）、向量维度（影响存储和速度）、领域匹配（通用 vs 代码/法律/医学专用）。

一个常被忽视的事实：**检索质量的上限在 embedding 模型，不在向量数据库**。预算允许时，升级 embedding 模型的收益通常大于换更 fancy 的索引结构。

### 5.4.3 检索：从粗到精

- **稠密检索（dense）**：向量相似度，擅长语义匹配，不擅长精确关键词（型号、编号、人名）。
- **稀疏检索（sparse）**：BM25 / TF-IDF，擅长精确词匹配，不懂同义词。
- **混合检索（hybrid）**：两路结果用 RRF（Reciprocal Rank Fusion）等算法融合，是生产系统的默认答案。

### 5.4.4 重排（Rerank）

向量检索是「粗排」：快但粗糙。重排用更强的模型（cross-encoder）把 query 和每个候选 chunk 配对打分，把 top-50 精排成 top-5。成本更高，所以只对粗排结果做。这一步通常是**性价比最高的质量提升点**——很多「RAG 不准」的问题，加一个 reranker 就解决了大半。

### 5.4.5 生成：让模型诚实使用检索结果

注入检索结果的 prompt 模板要点：

1. 明确标注检索内容的边界（用分隔符或 XML 标签包裹）。
2. 指示模型「仅根据提供的资料回答，资料不足就说不知道」。
3. 要求引用来源编号，便于用户核查，也便于你发现检索错误。

---

## 5.5 Agentic RAG：把检索降级为工具

传统 RAG 是**固定流水线**：每个 query 都先检索再生成，不管需不需要。Agentic RAG 把检索变成一个普通工具，由 Agent 自己决定：

- **要不要查**（「1+1 等于几」不需要检索）；
- **查什么**（根据上下文改写 query，多轮对话里指代消解尤其重要）；
- **查几次**（结果不够好 → 换关键词再查；需要多源信息 → 并行查多个库）；
- **查完怎么用**（综合、对比、发现矛盾时继续追问）。

```python
tools = [{
    "name": "search_knowledge_base",
    "description": "搜索知识库。输入查询字符串，返回相关文档片段。",
    "parameters": {"query": "string", "top_k": "int"}
}]
# Agent 循环中，模型像调用任何工具一样调用它（见第 3、4 章）
```

这种模式的优势在复杂问题上尤为明显：「对比 A 产品和 B 产品的价格」需要两次独立检索加一次综合，固定流水线做不到，Agent 循环天然支持。

代价是：每次检索都要消耗一次 LLM 决策，延迟和成本上升；且检索质量差时 Agent 可能陷入「反复乱查」的循环——所以要用最大步数限制兜底，并让工具返回**结构化、带置信度提示**的结果，帮助 Agent 判断何时停止。

---

## 5.6 记忆写入策略：记什么，忘什么

记忆系统最容易被低估的是**写入侧**。一股脑全存，向量库很快变成垃圾场，检索质量随之崩塌。

### 5.6.1 写入过滤：什么值得记

一个实用的打分框架——同时满足才写入：

1. **稳定性**：长期有效（偏好、身份）> 短期状态（「我现在很饿」不记）。
2. **未来效用**：未来对话中大概率被用到（项目背景、技术栈）。
3. **非冗余**：不与已有记忆重复或矛盾（重复则跳过，矛盾则更新而非追加）。

实现上常用一个轻量 LLM 调用做「守门员」：输入新对话片段 + 已有相似记忆，输出 `STORE / UPDATE / SKIP`。

### 5.6.2 遗忘与过期

- **时间衰减**：检索排序分 = 相似度 × 时间衰减因子（如 `exp(-Δt/τ)`）。久远的记忆要更相关才排得上。
- **显式过期**：给条目设 TTL（「会议改到周三」只应活到周三之后被确认）。
- **访问强化**：被检索命中过的记忆刷新时间戳（类似 LRU），冷记忆逐渐沉底。
- **主动遗忘**：用户说「忘掉我上次说的密码偏好」——必须支持删除，这既是体验也是合规要求。

### 5.6.3 矛盾处理

新事实与旧记忆冲突时（「我搬到北京了」vs 已有「住在上海」），策略是**更新而非并存**：保留最新事实，旧的可归档到历史区（保留审计能力但不参与检索）。如果两个事实无法判断新旧，标注冲突、交给对话澄清，而不是默默二选一。

---

## 5.7 动手：纯 Python 迷你记忆系统（零依赖）

下面约 80 行的完整实现包含：TF-IDF 向量化、余弦相似度检索、记忆写入（带去重/更新）、时间衰减、遗忘（删除）。用 Python 3 直接运行即可：

```python
"""迷你记忆系统：TF-IDF 检索 + 记忆读写（零依赖，Python 3.8+）"""
import math, re, time
from collections import Counter

def tokenize(text):                      # 中英文混合的极简分词
    return re.findall(r"[a-zA-Z0-9]+|[一-鿿]", text.lower())

class MiniMemory:
    def __init__(self, decay=0.01):      # decay: 时间衰减速率（每天）
        self.docs, self.times, self.decay = [], [], decay

    def _vec(self, tokens):              # 即时计算 TF-IDF 稀疏向量
        tf = Counter(tokens)
        df = Counter(t for d in self.docs for t in set(d["tokens"]))
        n = len(self.docs) or 1
        return {t: (c / len(tokens)) * math.log(1 + n / (1 + df.get(t, 0)))
                for t, c in tf.items()}  # TF * IDF

    @staticmethod
    def _cos(a, b):                      # 余弦相似度
        dot = sum(a[t] * b.get(t, 0) for t in a)
        na = math.sqrt(sum(v * v for v in a.values()))
        nb = math.sqrt(sum(v * v for v in b.values()))
        return dot / (na * nb) if na and nb else 0.0

    def add(self, text):
        tokens = tokenize(text)
        vec = self._vec(tokens)
        for i, d in enumerate(self.docs):
            if self._cos(vec, self._vec(d["tokens"])) > 0.6:
                self.docs[i] = {"text": text, "tokens": tokens}  # 重复→更新
                self.times[i] = time.time()
                return f"UPDATED #{i}"
        self.docs.append({"text": text, "tokens": tokens})
        self.times.append(time.time())
        return f"STORED #{len(self.docs) - 1}"

    def forget(self, keyword):
        """主动遗忘：删除包含关键词的记忆"""
        before = len(self.docs)
        keep = [i for i, d in enumerate(self.docs) if keyword not in d["text"]]
        self.docs = [self.docs[i] for i in keep]
        self.times = [self.times[i] for i in keep]
        return f"FORGOT {before - len(self.docs)} 条"

    def recall(self, query, top_k=3, threshold=0.05):
        now, qvec = time.time(), self._vec(tokenize(query))
        scored = []
        for d, ts in zip(self.docs, self.times):
            sim = self._cos(qvec, self._vec(d["tokens"]))
            age_days = (now - ts) / 86400
            score = sim * math.exp(-self.decay * age_days)   # 相似度 × 时间衰减
            if score >= threshold:                           # 低于阈值宁可不返回
                scored.append((score, d["text"]))
        scored.sort(reverse=True)
        return [(round(s, 3), t) for s, t in scored[:top_k]]


if __name__ == "__main__":
    mem = MiniMemory()
    mem.add("用户叫小李，是一名后端工程师")
    mem.add("用户对芒果过敏")
    mem.add("用户住在上海")
    mem.add("用户偏好用中文交流")
    print(mem.add("用户叫小李，是一名资深后端工程师"))  # 近似复述 → 应更新 #0

    print("--- 检索：食物禁忌 ---")
    for s, t in mem.recall("用户对什么食物过敏"):
        print(f"  [{s}] {t}")

    print("--- 检索：职业 ---")
    for s, t in mem.recall("用户的职业是什么"):
        print(f"  [{s}] {t}")

    print("--- 遗忘 ---")
    print(mem.forget("过敏"))
    print("剩余记忆:", [d["text"] for d in mem.docs])
```

运行输出：

```
UPDATED #0
--- 检索：食物禁忌 ---
  [0.434] 用户对芒果过敏
  [0.09] 用户偏好用中文交流
  [0.077] 用户住在上海
--- 检索：职业 ---
  [0.122] 用户叫小李，是一名资深后端工程师
  [0.09] 用户偏好用中文交流
  [0.076] 用户住在上海
--- 遗忘 ---
FORGOT 1 条
剩余记忆: ['用户叫小李，是一名资深后端工程师', '用户住在上海', '用户偏好用中文交流']
```

**对照真实系统理解每一行**：

| 迷你实现 | 生产级对应物 |
|---|---|
| `tokenize`（正则分词） | embedding 模型的 tokenizer |
| TF-IDF 向量 | sentence-transformers / OpenAI embedding |
| 余弦相似度暴力扫描 | 向量库的 ANN 索引（HNSW、IVF） |
| 相似度 > 0.6 触发更新 | LLM 守门员的 UPDATE 决策 |
| `exp(-decay·age)` | 时间衰减排序 |
| `threshold` 过滤 | 生产系统的相关性阈值（抗检索噪声） |
| `forget` | GDPR/隐私合规要求的删除接口 |

**两个必须说清的局限**（也是本章教学点）：

1. **TF-IDF 只做词面匹配，不做语义匹配**：「水果过敏」检索不到「芒果过敏」，因为系统不知道芒果是水果。这正是上例查询词特意包含「过敏」的原因。真 embedding 解决的就是这个问题。
2. **词面相似 ≠ 语义矛盾**：迷你系统的 UPDATE 只能识别近似复述（如「后端工程师」→「资深后端工程师」）；像「住在上海」→「搬到北京了」这种真正的矛盾，两者词面重叠极少，TF-IDF 识别不出来——这就是 5.6.1 中需要 LLM 守门员做 `UPDATE` 决策的原因。

---

## 5.8 常见坑

### 坑 1：检索噪声（Retrieval Noise）

**症状**：top-k 里混进似是而非的文档，模型被带偏，一本正经地引用错误资料。

**对策**：
- 设相似度**阈值**，低于阈值宁可返回「未找到相关资料」，也不要硬塞（上例 `if s > 0` 就是阈值的雏形）。
- 加 rerank（见 5.4.4）。
- 混合检索补救纯向量的关键词盲区。
- 定期人工审查「被高频检索但从未被引用」的 chunk——它们往往是噪声源。

### 坑 2：上下文污染（Context Pollution）

**症状**：注入的记忆/检索结果与当前任务无关甚至冲突，模型「入戏太深」——比如用户只是闲聊，系统却注入十条技术记忆，模型开始答非所问；或旧事实（已过期）覆盖新输入。

**对策**：
- **按需注入**：记忆检索和工具调用一样，由 Agent 决定是否触发，而不是每轮无脑注入 top-k。
- **明确标注来源与时间**：`[记忆，2024-03 写入] 用户住在上海`，让模型自己判断时效性。
- **当前输入优先**：在 prompt 中声明「用户最新消息的优先级高于任何历史记忆」。
- **预算控制**：给记忆注入设 token 上限，超了先截断低分条目。

### 坑 3：摘要漂移

滚动摘要每压缩一次就损失一点信息，几十轮后「用户预算 5 万」可能漂成「用户有一定预算」。对策：关键数字/决策不进摘要，进结构化事实槽（5.3.2），摘要只承载叙事性上下文。

### 坑 4：索引腐烂

文档库更新了，向量索引没重建，检索到的是旧版文档。对策：chunk 带版本号/时间戳，文档变更时级联失效；定期全量重建。

### 坑 5：把记忆当垃圾桶

不设写入门槛，三句闲聊产生五条「记忆」。对策：回到 5.6.1 的三条写入标准；宁缺毋滥——**检索系统的质量 = 库里数据的平均质量**。

---

## 5.9 练习

1. **窗口裁剪器**：给 5.2.2 的 `sliding_window` 升级，使其支持包含 tool 消息的历史——要求裁剪时保持 `assistant(tool_calls)` 与其对应 `tool` 消息的原子性（要么都留，要么都裁）。用一组模拟的 ReAct 轨迹测试。

2. **改进迷你记忆系统**：给 5.7 的 `MiniMemory` 增加「访问强化」机制——`recall` 命中某条记忆时刷新其时间戳，使频繁被用到的记忆不易被时间衰减埋没。然后写一个对比脚本：同一条旧记忆，在被访问 3 次前后，检索排名有何变化？

3. **噪声实验**：往 `MiniMemory` 里塞入 20 条无关记忆（如天气预报、菜谱），再执行 5.7 的查询，观察 top-k 被污染的程度。尝试两种修复方案并对比效果：(a) 提高相似度阈值；(b) 加入简单的关键词过滤（查询词与记忆必须有至少一个词面重叠）。

---

## 5.10 延伸阅读

- **论文**
  - Lewis et al., *Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks* (2020) —— RAG 的开山之作。
  - Liu et al., *Lost in the Middle: How Language Models Use Long Contexts* (2023) —— 长上下文的注意力分布实证研究。
  - *MemGPT* (2023) —— 用操作系统分层内存的思想设计 Agent 记忆。
- **工程实践**
  - Mem0、Zep、LangMem 的源码与文档 —— 长期记忆系统的三种代表性架构。
  - Pinecone / Weaviate / Qdrant 官方文档的 chunking 与 hybrid search 章节。
- **进阶方向**
  - GraphRAG（微软）：知识图谱 + 社区摘要，面向全局性问答。
  - *A-MEM: Agentic Memory*：让 Agent 自主组织记忆网络。

---

**本章小结**：记忆 = 短期（窗口管理）+ 长期（外部存储 + 检索）；RAG 是长期记忆的通用化，其质量由 chunking、embedding、重排共同决定；Agentic RAG 把检索变成工具，换取灵活性；写入策略（记什么、何时忘）与检索策略同等重要；检索噪声与上下文污染是两大头号工程事故，防御手段是阈值、按需注入和来源标注。
