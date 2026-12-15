"""结构化数据读取与校验模块（手册 Day 2）。

接口：
    load_financial_data(path)       -> DataFrame
    validate_financial_data(df)     -> ValidationResult
    filter_by_bank_year(df, ...)    -> DataFrame
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from .metrics import NUMERIC_COLUMNS, REQUIRED_COLUMNS


@dataclass
class ValidationResult:
    """数据校验结果。ok=True 表示通过；否则 errors 列出阻断性问题。"""
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def __bool__(self) -> bool:
        return self.ok


def load_financial_data(path: str | Path) -> pd.DataFrame:
    """读取 CSV / Excel 财务数据，自动处理编码与文件类型。

    中文 CSV 常见 UTF-8 BOM，优先使用 utf-8-sig；失败时回退 gbk。
    """
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"数据文件不存在：{p}")
    suffix = p.suffix.lower()
    if suffix in (".csv", ".txt"):
        try:
            return pd.read_csv(p, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(p, encoding="gbk")
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(p)
    raise ValueError(f"不支持的数据文件格式：{suffix}（仅支持 csv/xlsx/xls）")


def validate_financial_data(df: pd.DataFrame, strict: bool = True) -> ValidationResult:
    """校验数据质量：字段、年份、缺失值、负值、重复记录、数值类型。

    strict=True 时，字段缺失/年份非法/重复银行-年度记录视为阻断错误；
    缺失值与负值记为告警（缺失金额会影响指标，但不阻止读取）。
    """
    errors: list[str] = []
    warnings: list[str] = []

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        errors.append(f"缺少必要字段：{missing_cols}")

    if df.empty:
        errors.append("数据集为空")

    # 年份检查
    if "year" in df.columns:
        year = pd.to_numeric(df["year"], errors="coerce")
        if year.isna().any():
            errors.append(f"存在 {int(year.isna().sum())} 个非法年份（非数值）")
        if not year.isin(range(1990, 2101)).all():
            errors.append("年份必须是 [1990, 2100] 内的整数")

    # 重复银行-年度检查
    if {"bank_name", "year"}.issubset(df.columns):
        bank = df["bank_name"].astype("string").str.strip()
        if bank.fillna("").eq("").any():
            errors.append("银行名称不能为空")
        dup = pd.DataFrame({"bank": bank, "year": year}).duplicated(keep=False)
        if bool(dup.any()):
            detail = df.loc[dup, ["bank_name", "year"]].astype("string").fillna("?").agg("-".join, axis=1).tolist()
            errors.append(f"存在 {int(dup.sum())} 条重复银行-年度记录：{sorted(set(detail))}")

    # 缺失值与类型检查
    for col in NUMERIC_COLUMNS:
        if col in df.columns:
            converted = pd.to_numeric(df[col], errors="coerce")
            if np.isinf(converted).any():
                errors.append(f"字段 {col} 存在无穷值")
            bad = converted.isna() & df[col].notna()
            if bool(bad.any()):
                errors.append(f"字段 {col} 存在 {int(bad.sum())} 个非数值类型值")
            if converted.isna().any():
                warnings.append(f"字段 {col} 存在 {int(converted.isna().sum())} 个缺失值")

    # 负值检查（金额类字段不应为负）
    amount_cols = [c for c in NUMERIC_COLUMNS if c != "year" and c in df.columns]
    if amount_cols:
        numeric = df[amount_cols].apply(pd.to_numeric, errors="coerce")
        neg = (numeric < 0).any(axis=1)
        if bool(neg.any()):
            warnings.append(f"检测到 {int(neg.sum())} 行负值金额（可能为异常或特殊会计项），请复核")

    ok = len(errors) == 0
    if strict and warnings:
        # 严格模式下有告警仍视为通过，仅记录；阻断只看 errors
        pass
    return ValidationResult(ok=ok, errors=errors, warnings=warnings)


def filter_by_bank_year(
    df: pd.DataFrame,
    banks: list[str] | None = None,
    year_start: int | None = None,
    year_end: int | None = None,
) -> pd.DataFrame:
    """按银行列表与年份区间筛选（闭区间），返回副本。"""
    out = df.copy()
    if banks:
        out = out[out["bank_name"].isin(banks)]
    if year_start is not None:
        out = out[pd.to_numeric(out["year"]) >= year_start]
    if year_end is not None:
        out = out[pd.to_numeric(out["year"]) <= year_end]
    return out.reset_index(drop=True)
