"""文档入库与切分（手册 Day 4）。

ingest_documents()：批量导入 PDF，重复文件检查，统一切分，
生成向量并持久化索引。切分保留元数据，避免在表格行中间切断。
"""

from __future__ import annotations

import re
from pathlib import Path

from .embeddings import BaseEmbedding, build_embedding
from .pdf_parser import DocumentChunk, parse_document, ParseReport
from .vectorstore import VectorStore


def split_chunk(chunk: DocumentChunk, max_chars: int = 400, overlap: int = 60) -> list[DocumentChunk]:
    """按句子/空行切分长文本，保留元数据与页码。短文本不切。"""
    if len(chunk.text) <= max_chars:
        return [chunk]
    parts = re.split(r"(?<=[。；;\n])", chunk.text)
    pieces: list[str] = []
    buf = ""
    for p in parts:
        if len(buf) + len(p) <= max_chars:
            buf += p
        else:
            if buf:
                pieces.append(buf.strip())
            buf = (buf[-overlap:] if overlap else "") + p
    if buf.strip():
        pieces.append(buf.strip())
    out = []
    for piece in pieces:
        if len(piece.strip()) < 5:
            continue
        data = chunk.to_dict()
        data["text"] = piece.strip()
        out.append(DocumentChunk(**data))
    return out


def ingest_documents(
    paths: list[str | Path],
    index_dir: str | Path,
    embedding: BaseEmbedding | None = None,
    bank_year_map: dict[str, tuple[str, int]] | None = None,
    max_chars: int = 400,
    overlap: int = 60,
    force: bool = False,
) -> tuple[VectorStore, list[ParseReport]]:
    """批量入库。bank_year_map 用于给 PDF 指定 (bank_name, year)。

    返回 (vectorstore, parse_reports)。重复文件（按文件名）默认跳过。
    """
    embedding = embedding or build_embedding("local")
    store = VectorStore(embedding)
    index_dir = Path(index_dir)
    # 尝试加载已有索引
    if not force:
        store.load(index_dir, embedding)
    existing = store.existing_sources()
    reports: list[ParseReport] = []
    new_chunks: list[DocumentChunk] = []

    for path in paths:
        path = Path(path)
        if path.name in existing and not force:
            reports.append(ParseReport(source_file=path.name, error="SKIPPED_DUPLICATE"))
            continue
        bank_name, year = "", 0
        if bank_year_map and path.name in bank_year_map:
            bank_name, year = bank_year_map[path.name]
        chunks, report = parse_document(path, bank_name, year)
        reports.append(report)
        for c in chunks:
            new_chunks.extend(split_chunk(c, max_chars, overlap))

    all_chunks = store.chunks + new_chunks
    store.build(all_chunks)
    store.save(index_dir)
    return store, reports
