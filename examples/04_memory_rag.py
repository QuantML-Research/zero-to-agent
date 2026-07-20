# -*- coding: utf-8 -*-
"""
示例 04：TF-IDF 迷你记忆检索（Memory / 迷你 RAG）
====================================================

【学什么】
Agent 的「记忆」通常分两层：

- 短期记忆：当前对话的消息历史（见示例 01 的 messages）。
- 长期记忆：跨会话沉淀的事实库，需要「检索」——从库里找出与当前
  问题最相关的几条，注入 prompt 给 LLM 使用。这就是 RAG
  （Retrieval-Augmented Generation，检索增强生成）的核心动作。

工业界常用向量 Embedding + 向量数据库做检索；但检索的本质是
「相似度排序」，不依赖任何外部服务也能学明白。本示例用纯标准库
实现经典 TF-IDF 算法（词频-逆文档频率），从零搭一个迷你记忆库：

    分词 → 统计词频 TF → 计算逆文档频率 IDF → 向量内积打分 → Top-K 返回

【怎么跑】
    python 04_memory_rag.py

【预期输出】
    先写入 6 条记忆，然后对 3 个查询分别打印 Top-2 检索结果及得分，
    最后演示「检索结果注入 prompt」的完整形态。
"""

from __future__ import annotations

import math
import re
from collections import Counter


# ----------------------------------------------------------------------
# 1. 分词：中文按字/连续词元粗暴切分（够用就好，教学优先）
# ----------------------------------------------------------------------
def tokenize(text: str) -> list[str]:
    """把文本切成词元。中文取单字 + 连续的英文/数字串。

    真实项目请用 jieba 等分词器；这里为「零依赖」而简化。
    """
    text = text.lower()
    tokens = re.findall(r"[a-z0-9]+|[一-鿿]", text)
    return tokens


# ----------------------------------------------------------------------
# 2. TF-IDF 记忆库
# ----------------------------------------------------------------------
class MemoryStore:
    """基于 TF-IDF 的迷你长期记忆库：写入记忆、按相关度检索。"""

    def __init__(self) -> None:
        self._docs: list[str] = []          # 原始记忆文本
        self._tfs: list[Counter] = []       # 每条记忆的词频统计
        self._df: Counter = Counter()       # 每个词出现在多少条记忆里

    # ----- 写入 -----
    def add(self, text: str) -> None:
        tokens = tokenize(text)
        self._docs.append(text)
        self._tfs.append(Counter(tokens))
        for token in set(tokens):  # df 按「文档」计数，同一词在一条记忆里只算一次
            self._df[token] += 1

    # ----- 打分 -----
    def _idf(self, token: str) -> float:
        # 逆文档频率：越稀有的词区分度越高；+1 平滑避免除零
        return math.log((1 + len(self._docs)) / (1 + self._df[token])) + 1.0

    def _tfidf_vector(self, counter: Counter) -> dict[str, float]:
        length = sum(counter.values()) or 1
        return {t: (c / length) * self._idf(t) for t, c in counter.items()}

    @staticmethod
    def _cosine(v1: dict[str, float], v2: dict[str, float]) -> float:
        """余弦相似度：只看方向不看长度，避免长文档天然占优。"""
        dot = sum(v * v2.get(t, 0.0) for t, v in v1.items())
        n1 = math.sqrt(sum(v * v for v in v1.values())) or 1.0
        n2 = math.sqrt(sum(v * v for v in v2.values())) or 1.0
        return dot / (n1 * n2)

    # ----- 检索 -----
    def search(self, query: str, top_k: int = 2) -> list[tuple[float, str]]:
        q_vec = self._tfidf_vector(Counter(tokenize(query)))
        scored = [
            (self._cosine(q_vec, self._tfidf_vector(tf)), doc)
            for tf, doc in zip(self._tfs, self._docs)
        ]
        scored.sort(key=lambda x: x[0], reverse=True)
        return scored[:top_k]


# ----------------------------------------------------------------------
# 3. 演示：写入记忆 → 检索 → 注入 prompt
# ----------------------------------------------------------------------
MEMORIES = [
    "用户的生日是 3 月 14 日，每年喜欢收到手写的贺卡。",
    "用户对花生严重过敏，点餐时必须避开。",
    "用户正在学习 Python，已经掌握了列表和字典。",
    "用户住在杭州，通勤方式是地铁 5 号线。",
    "用户的咖啡偏好：美式，不加糖，加一份浓缩。",
    "用户计划今年十月去日本旅行，想去看红叶。",
]


def demo_search(store: MemoryStore, query: str) -> list[tuple[float, str]]:
    results = store.search(query, top_k=2)
    print(f"\n查询：{query!r}")
    for score, doc in results:
        print(f"  得分 {score:.3f}  |  {doc}")
    return results


def build_prompt(query: str, retrieved: list[tuple[float, str]]) -> str:
    """RAG 的临门一脚：把检索到的记忆拼进 prompt，喂给 LLM。"""
    context = "\n".join(f"- {doc}" for _, doc in retrieved)
    return (
        "你是用户的私人助理。以下是你记住的与用户相关的信息：\n"
        f"{context}\n\n"
        f"请基于以上信息回答用户的问题：{query}"
    )


if __name__ == "__main__":
    store = MemoryStore()
    for memory in MEMORIES:
        store.add(memory)
    print(f"已写入 {len(MEMORIES)} 条记忆。")

    demo_search(store, "给用户推荐晚餐要注意什么？")
    demo_search(store, "用户十月份有什么安排？")
    results = demo_search(store, "怎么给用户准备生日礼物？")

    print("\n===== 注入 prompt 的最终形态 =====")
    print(build_prompt("怎么给用户准备生日礼物？", results))
