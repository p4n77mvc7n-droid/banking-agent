"""检索接口与引用格式化（手册 Day 5）。

retrieve_evidence() 返回带来源元数据的证据片段；
evidence_to_citations() 生成规范引用（报告名称、年度、页码、原文片段）。
禁止模型编造页码：引用一律来自真实/标注来源的 chunk 元数据。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .vectorstore import VectorStore


def get_store(index_dir: str | Path, embedding=None) -> VectorStore:
    """加载已持久化的向量库；不存在则返回一个未构建的空库。"""
    if embedding is None:
        from .embeddings import build_embedding
        embedding = build_embedding("local")
    store = VectorStore(embedding)
    store.load(index_dir, embedding)
    return store


@dataclass
class Evidence:
    text: str
    bank_name: str
    year: int
    source_file: str
    page: int
    section: str
    score: float
    is_demo: bool

    def citation(self) -> str:
        tag = "【模拟披露片段，非真实年报】" if self.is_demo else ""
        return (f"{tag}{self.bank_name} {self.year} 年报 | "
                f"{self.source_file} | 第{self.page}页"
                + (f" | {self.section}" if self.section else ""))


def retrieve_evidence(
    query: str, store: VectorStore, top_k: int = 4,
    bank_name: str | None = None, year: int | None = None,
    min_score: float = 0.0,
) -> list[Evidence]:
    """返回 Top-K 命中（含相似度与完整来源元数据），支持银行/年度硬过滤。"""
    hits = store.search(query, top_k=top_k, bank_name=bank_name, year=year)
    out: list[Evidence] = []
    for h in hits:
        if h["score"] < min_score:
            continue
        c = h["chunk"]
        out.append(Evidence(
            text=c.text, bank_name=c.bank_name, year=c.year,
            source_file=c.source_file, page=c.page, section=c.section,
            score=round(h["score"], 4), is_demo=c.is_demo,
        ))
    return out


def evidence_to_citations(evidences: list[Evidence]) -> list[str]:
    """生成引用文本：报告主体、年度、页码、原文片段。"""
    cites: list[str] = []
    for e in evidences:
        prefix = "[模拟披露片段，非真实年报] " if e.is_demo else ""
        loc = f"第{e.page}页" if e.page else "页码未知"
        snippet = e.text[:60].replace("\n", " ")
        cites.append(f"{prefix}{e.bank_name}{e.year}年报, {loc}, {snippet}...")
    return cites
