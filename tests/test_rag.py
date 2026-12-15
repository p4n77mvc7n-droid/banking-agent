"""RAG 测试：解析、切分、入库、检索、来源追踪（手册 Day 3-5 / 9.1）。"""
import json

import numpy as np
import pytest

from rag.embeddings import HashingEmbedding, build_embedding
from rag.ingest import ingest_documents, split_chunk
from rag.pdf_parser import DocumentChunk, parse_document
from rag.retriever import evidence_to_citations, get_store, retrieve_evidence
from rag.vectorstore import VectorStore




def test_embedding_shape_and_norm():
    emb = HashingEmbedding(dim=128)
    v = emb.embed(["净息差下降", "营业收入同比增长"])
    assert v.shape == (2, 128)
    np.testing.assert_allclose(np.linalg.norm(v, axis=1), 1.0, atol=1e-5)


def test_embedding_empty():
    assert HashingEmbedding().embed([]).shape == (0, 512)


def test_embedding_deterministic():
    a = HashingEmbedding().embed(["招商银行净息差"])
    b = HashingEmbedding().embed(["招商银行净息差"])
    np.testing.assert_array_equal(a, b)


def test_retrieve_real_evidence():
    from data.pipeline import latest, DATA
    import csv
    if not (DATA/"CURRENT").exists():
        pytest.skip("须先构建真实快照")
    with (latest()/"evidence.csv").open(encoding="utf-8-sig") as f:
        chunks = [DocumentChunk(r["original_line"], "招商银行", int(r["report_year"]),
                                r["url"], int(r["pdf_page"])) for r in csv.DictReader(f)
                  if r["period"] == r["report_year"]]
    store = VectorStore(build_embedding())
    store.build(chunks)
    hits = retrieve_evidence("净利息收益率", store, top_k=3, bank_name="招商银行",year=2025)
    assert any(h.page == 16 and "1.87" in h.text for h in hits)
    assert not retrieve_evidence("净利息收益率", store, bank_name="工商银行")
