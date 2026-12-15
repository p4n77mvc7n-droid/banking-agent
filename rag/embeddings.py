"""Embedding 模块。

默认使用离线、确定性、零网络依赖的「字符 n-gram 哈希 TF-IDF」向量化器
（HashingEmbedding），保证任何环境都能运行与复现，且检索过程可解释。
可选 SentenceTransformerEmbedding：当安装了 sentence-transformers 且能访问模型时使用，
效果更好但依赖下载。接口统一，便于扩展。
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from abc import ABC, abstractmethod

import numpy as np


class BaseEmbedding(ABC):
    """Embedding 统一接口。"""

    @abstractmethod
    def embed(self, texts: list[str]) -> np.ndarray:
        """输入文本列表，返回 shape=(n, dim) 的 float32 向量矩阵（已归一化）。"""
        raise NotImplementedError

    @property
    @abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @property
    def dimension(self) -> int:
        return -1


def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return text.strip()


def _char_ngrams(text: str, ns: tuple[int, ...] = (1, 2, 3)) -> list[str]:
    """生成字符 n-gram，对中文友好。"""
    grams: list[str] = []
    clean = re.sub(r"\s+", "", _normalize(text))
    for n in ns:
        for i in range(len(clean) - n + 1):
            grams.append(clean[i:i + n])
    return grams


class HashingEmbedding(BaseEmbedding):
    """离线哈希 TF-IDF Embedding：无需模型、无需网络、结果确定可复现。

    使用字符 1/2/3-gram + 词 token，做子词级语义近似。适合中小规模语料的关键词
    与短语检索演示。生产环境建议替换为 SentenceTransformerEmbedding。
    """

    def __init__(self, dim: int = 512, seed: int = 0):
        self._dim = dim
        self._seed = seed

    @property
    def name(self) -> str:
        return f"hashing-char-ngram-tfidf-dim{self._dim}"

    @property
    def dimension(self) -> int:
        return self._dim

    def _tokenize(self, text: str) -> list[str]:
        tokens = _char_ngrams(text)
        # 英文/数字词单独保留
        tokens += re.findall(r"[a-z0-9]+", _normalize(text))
        return tokens

    def _hash_index(self, token: str) -> int:
        h = hashlib.blake2b(token.encode("utf-8"), digest_size=8,
                            person=str(self._seed).encode("ascii"))
        return int.from_bytes(h.digest(), "big") % self._dim

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, self._dim), dtype="float32")
        # 先统计词频，构建 TF 矩阵（用 dict 逐条累加）
        doc_tf: list[dict[int, float]] = []
        df = np.zeros(self._dim, dtype="float32")
        for text in texts:
            tf: dict[int, float] = {}
            tokens = self._tokenize(text)
            for tok in tokens:
                idx = self._hash_index(tok)
                tf[idx] = tf.get(idx, 0.0) + 1.0
            doc_tf.append(tf)
            for idx in tf:
                df[idx] += 1.0
        n = len(texts)
        idf = np.log((1 + n) / (1 + df)) + 1.0  # 平滑 IDF
        mat = np.zeros((n, self._dim), dtype="float32")
        for i, tf in enumerate(doc_tf):
            for idx, cnt in tf.items():
                mat[i, idx] = (1 + np.log(cnt)) * idf[idx]  # 对数 TF × IDF
        # L2 归一化
        norms = np.linalg.norm(mat, axis=1, keepdims=True)
        norms = np.where(norms == 0, 1.0, norms)
        return (mat / norms).astype("float32")


class SentenceTransformerEmbedding(BaseEmbedding):
    """可选：基于 sentence-transformers 的语义向量（需额外安装与模型下载）。"""

    def __init__(self, model_name: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"):
        from sentence_transformers import SentenceTransformer  # 延迟导入
        self._model_name = model_name
        self._model = SentenceTransformer(model_name)

    @property
    def name(self) -> str:
        return self._model_name

    def embed(self, texts: list[str]) -> np.ndarray:
        vecs = self._model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
        return np.asarray(vecs, dtype="float32")


def build_embedding(provider: str = "local", model_name: str | None = None) -> BaseEmbedding:
    """工厂函数：local -> HashingEmbedding（默认，离线）；local-sbert -> 语义模型。"""
    if provider in ("local", "hashing", ""):
        return HashingEmbedding()
    if provider in ("local-sbert", "sentence-transformers", "sbert"):
        return SentenceTransformerEmbedding(model_name or "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
    raise ValueError(f"未知 Embedding provider：{provider}")
