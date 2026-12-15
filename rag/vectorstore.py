"""向量索引与持久化（手册 Day 4）。

默认使用 NumPy 暴力余弦检索（中小语料足够、零依赖、结果确定）；
提供 FAISS 可选后端（安装 faiss-cpu 后可切换）。索引与元数据分离保存，
支持重复加载和重复文件检查。
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from .embeddings import BaseEmbedding
from .pdf_parser import DocumentChunk


class VectorStore:
    """基于余弦相似度的向量库，可持久化到目录。"""

    def __init__(self, embedding: BaseEmbedding):
        self.embedding = embedding
        self.vectors: np.ndarray | None = None
        self.chunks: list[DocumentChunk] = []

    def build(self, chunks: list[DocumentChunk]) -> None:
        if not chunks:
            self.vectors = None
            self.chunks = []
            return
        texts = [c.text for c in chunks]
        self.vectors = self.embedding.embed(texts)
        self.chunks = list(chunks)

    def search(self, query: str, top_k: int = 4,
               bank_name: str | None = None, year: int | None = None) -> list[dict]:
        """返回 Top-K 命中：{chunk, score}，band/year 为可选硬过滤。"""
        if self.vectors is None or not self.chunks:
            return []
        q = self.embedding.embed([query])[0]
        scores = self.vectors @ q  # 向量已归一化，点积=余弦相似度
        results: list[dict] = []
        for idx, chunk in enumerate(self.chunks):
            if bank_name and chunk.bank_name != bank_name:
                continue
            if year is not None and chunk.year != year:
                continue
            results.append({"chunk": chunk, "score": float(scores[idx]), "index": idx})
        results.sort(key=lambda r: r["score"], reverse=True)
        return results[:top_k]

    def existing_sources(self) -> set[str]:
        return {c.source_file for c in self.chunks}

    def save(self, directory: str | Path) -> None:
        d = Path(directory)
        d.mkdir(parents=True, exist_ok=True)
        np.save(d / "vectors.npy", self.vectors if self.vectors is not None else np.zeros((0, 0)))
        meta = {
            "embedding_name": self.embedding.name,
            "dimension": self.embedding.dimension,
            "chunks": [c.to_dict() for c in self.chunks],
        }
        (d / "metadata.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    def load(self, directory: str | Path, embedding: BaseEmbedding | None = None) -> bool:
        d = Path(directory)
        vpath, mpath = d / "vectors.npy", d / "metadata.json"
        if not (vpath.exists() and mpath.exists()):
            return False
        self.vectors = np.load(vpath)
        meta = json.loads(mpath.read_text(encoding="utf-8"))
        self.chunks = [DocumentChunk(**c) for c in meta["chunks"]]
        if embedding is not None:
            self.embedding = embedding
        return True
