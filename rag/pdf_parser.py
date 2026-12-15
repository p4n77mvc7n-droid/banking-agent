from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path


@dataclass
class DocumentChunk:
    text: str
    bank_name: str
    year: int
    source_file: str
    page: int
    section: str = ""
    is_demo: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ParseReport:
    source_file: str
    total_pages: int = 0
    ok_pages: int = 0
    empty_pages: list[int] | None = None
    error: str | None = None


def parse_pdf(path: str | Path, bank_name: str, year: int,
              max_chars_per_chunk: int = 0) -> tuple[list[DocumentChunk], ParseReport]:
    """解析 PDF，逐页保存为 DocumentChunk，保留 1-based 页码。

    max_chars_per_chunk>0 时按页内段落粗切；默认整页一块，避免拆断表格。
    """
    from pypdf import PdfReader
    path = Path(path)
    report = ParseReport(source_file=path.name)
    chunks: list[DocumentChunk] = []
    try:
        reader = PdfReader(str(path))
        report.total_pages = len(reader.pages)
        report.empty_pages = []
        for i, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            text = "\n".join(line.strip() for line in text.splitlines() if line.strip())
            if len(text.strip()) < 10:
                report.empty_pages.append(i)  # 扫描件/图片页，记录但不伪造
                continue
            # 简单按空行分段，避免把表格行拆散
            parts = [p.strip() for p in text.split("\n\n") if p.strip()] if max_chars_per_chunk else [text]
            for part in parts:
                chunks.append(DocumentChunk(
                    text=part, bank_name=bank_name, year=year,
                    source_file=path.name, page=i,
                ))
            report.ok_pages += 1
    except Exception as exc:  # noqa: BLE001 - 解析失败要明确记录
        report.error = f"{type(exc).__name__}: {exc}"
    return chunks, report


def parse_document(path: str | Path, bank_name: str = "", year: int = 0) -> tuple[list[DocumentChunk], ParseReport]:
    """按扩展名自动选择解析器。"""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return parse_pdf(path, bank_name, year)
    raise ValueError(f"不支持的文档类型：{suffix}，仅支持 .pdf")
