"""同业比较与经营分析模块（手册 Day 2 / 8）。

接口：
    compare_banks(df, banks, year)      -> 同业对比结果
    metric_trend(df, banks, metric)     -> 指标趋势
    describe_revenue_change(...)        -> 营业收入变化拆解
"""

from __future__ import annotations

import pandas as pd

from .metrics import calculate_bank_metrics

DISPLAY_METRICS = [
    "operating_revenue", "revenue_growth", "net_profit", "profit_growth",
    "ROA", "ROE", "cost_income_ratio", "net_interest_margin",
]


def compare_banks(df: pd.DataFrame, banks: list[str], year: int) -> pd.DataFrame:
    """给定年份下多家银行的指标横向对比。缺失该年份的银行返回空行。"""
    if not banks:
        raise ValueError("banks 不能为空")
    computed = calculate_bank_metrics(df)
    sub = computed[(computed["year"] == year) & (computed["bank_name"].isin(banks))]
    if sub.empty:
        return pd.DataFrame(columns=["bank_name", "year"] + DISPLAY_METRICS)
    cols = ["bank_name", "year"] + [c for c in DISPLAY_METRICS if c in sub.columns]
    return sub[cols].sort_values("bank_name").reset_index(drop=True)


def metric_trend(
    df: pd.DataFrame, banks: list[str], metric: str,
    year_start: int | None = None, year_end: int | None = None,
) -> pd.DataFrame:
    """多家银行某指标的年度趋势（宽表：行=年份，列=银行）。"""
    if metric not in DISPLAY_METRICS:
        raise ValueError(f"不支持的趋势指标：{metric}，可选：{DISPLAY_METRICS}")
    computed = calculate_bank_metrics(df)
    sub = computed[computed["bank_name"].isin(banks)].copy()
    if year_start is not None:
        sub = sub[sub["year"] >= year_start]
    if year_end is not None:
        sub = sub[sub["year"] <= year_end]
    if sub.empty:
        return pd.DataFrame(columns=["year"] + list(banks))
    pivot = sub.pivot_table(index="year", columns="bank_name", values=metric, aggfunc="first")
    return pivot.reset_index()


def describe_revenue_change(df: pd.DataFrame, bank: str, year: int) -> dict:
    """解释某银行某年营业收入同比变化，并拆解收入构成（利息净收入/手续费净收入）。

    返回结构中的 statement 供 Agent 组织语言，value 为可核验数值，source 指向数据文件。
    """
    computed = calculate_bank_metrics(df)
    cur = computed[(computed["bank_name"] == bank) & (computed["year"] == year)]
    if cur.empty:
        raise ValueError(f"未找到 {bank} {year} 年数据")
    cur = cur.iloc[0]
    prev = computed[(computed["bank_name"] == bank) & (computed["year"] == year - 1)]
    result = {
        "bank": bank,
        "year": year,
        "source": df.attrs.get("source", "未指定来源"),
        "current_revenue": float(cur["operating_revenue"]),
        "revenue_growth_pct": None if pd.isna(cur["revenue_growth"]) else float(cur["revenue_growth"]),
        "interest_income": float(cur.get("net_interest_income", float("nan"))),
        "fee_income": float(cur.get("net_fee_income", float("nan"))),
        "has_previous_year": not prev.empty,
    }
    if not prev.empty:
        prev = prev.iloc[0]
        result["previous_revenue"] = float(prev["operating_revenue"])
        rev_delta = float(cur["operating_revenue"]) - float(prev["operating_revenue"])
        result["revenue_delta"] = rev_delta
        result["direction"] = "increase" if rev_delta > 0 else ("decrease" if rev_delta < 0 else "flat")
    return result
