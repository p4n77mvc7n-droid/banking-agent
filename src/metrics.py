"""财务指标计算模块。

设计原则（对应手册 2.3 / 7.3）：
- 所有财务数字由 Python 精确计算，不让 LLM 自行推算。
- 教学版口径，生产使用需按年报披露定义进一步统一（见 docs/年报口径.md）。
- 除零、缺失值不静默通过：分母为 0 时结果记为 NaN，并记录 WARNING 日志。
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# 计算指标所必需的字段
REQUIRED_COLUMNS = [
    "bank_name", "year", "operating_revenue", "net_profit",
    "operating_expenses", "average_assets", "average_equity",
]
# 参与展示但不参与强制校验的字段
OPTIONAL_COLUMNS = [
    "net_interest_income", "net_fee_income", "net_interest_margin",
]

NUMERIC_COLUMNS = [
    "year", "operating_revenue", "net_interest_income", "net_fee_income",
    "net_profit", "operating_expenses", "average_assets", "average_equity",
    "net_interest_margin",
]


def _safe_ratio(numerator: pd.Series, denominator: pd.Series, name: str) -> pd.Series:
    """安全除法：分母为 0 或缺失时返回 NaN，并输出告警，避免 inf 静默通过。"""
    den = pd.to_numeric(denominator, errors="coerce")
    num = pd.to_numeric(numerator, errors="coerce")
    zero_mask = den.eq(0)
    if bool(zero_mask.any()):
        logger.warning("[%s] 检测到 %d 处分母为 0，已置为 NaN", name, int(zero_mask.sum()))
    result = num / den.replace(0, np.nan)
    return result


def calculate_bank_metrics(df: pd.DataFrame) -> pd.DataFrame:
    """计算银行经营指标，返回含派生指标的新 DataFrame（不修改入参）。

    派生指标：
        revenue_growth  营业收入同比 (%) = (本期/上期 - 1) * 100
        profit_growth   净利润同比 (%)   = (本期/上期 - 1) * 100
        ROA             总资产收益率 (%) = 净利润 / 平均总资产 * 100
        ROE             净资产收益率 (%) = 净利润 / 平均净资产 * 100
        cost_income_ratio 成本收入比 (%) = 营业费用 / 营业收入 * 100

    同比按 bank_name 分组计算，每家银行首年为 NaN，不跨银行串组。
    """
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"缺少必要字段：{missing}")

    from .data_loader import validate_financial_data
    validation = validate_financial_data(df)
    if not validation:
        raise ValueError("；".join(validation.errors))
    result = df.copy()
    result["bank_name"] = result["bank_name"].astype("string").str.strip()
    for col in NUMERIC_COLUMNS:
        if col in result.columns:
            result[col] = pd.to_numeric(result[col], errors="coerce")

    # 负值与非法年份检查（数据质量门禁，见 Day 2）
    amount_cols = [c for c in NUMERIC_COLUMNS if c != "year" and c in result.columns]
    neg_mask = (result[amount_cols] < 0).any(axis=1)
    if bool(neg_mask.any()):
        logger.warning("检测到 %d 行负值金额，请核对数据：\n%s",
                       int(neg_mask.sum()), result.loc[neg_mask, ["bank_name", "year"]])

    result = result.sort_values(["bank_name", "year"]).reset_index(drop=True)

    groups = result.groupby("bank_name")
    consecutive = groups["year"].diff().eq(1)
    prev_revenue = groups["operating_revenue"].shift(1).where(consecutive)
    prev_profit = groups["net_profit"].shift(1).where(consecutive)
    result["revenue_growth"] = (_safe_ratio(result["operating_revenue"], prev_revenue,
                                            "revenue_growth") - 1) * 100
    result["profit_growth"] = (_safe_ratio(result["net_profit"], prev_profit,
                                           "profit_growth") - 1) * 100
    result["ROA"] = _safe_ratio(result["net_profit"], result["average_assets"], "ROA") * 100
    result["ROE"] = _safe_ratio(result["net_profit"], result["average_equity"], "ROE") * 100
    result["cost_income_ratio"] = (
        _safe_ratio(result["operating_expenses"], result["operating_revenue"],
                    "cost_income_ratio") * 100
    )

    # 异常增长率检查：绝对值超过 100% 记录告警（不阻断，交由上层判断）
    for gcol in ("revenue_growth", "profit_growth"):
        outlier = result[gcol].abs() > 100
        if bool(outlier.any()):
            logger.warning("[%s] 检测到 %d 处异常增长率(|值|>100%%)，请人工复核",
                           gcol, int(outlier.sum()))

    return result


def metric_definitions() -> list[dict]:
    """返回指标口径字典，供报告与数据字典引用（手册 7.3 / 8.1）。"""
    return [
        {"name": "营业收入同比", "field": "revenue_growth", "unit": "%",
         "formula": "(本期营业收入/上期营业收入 - 1) × 100",
         "note": "需核对营业收入定义、合并口径、比较期调整；教学版口径"},
        {"name": "净利润同比", "field": "profit_growth", "unit": "%",
         "formula": "(本期净利润/上期净利润 - 1) × 100",
         "note": "需确认归母净利润或净利润、是否有追溯调整；教学版口径"},
        {"name": "ROA", "field": "ROA", "unit": "%",
         "formula": "净利润 / 平均总资产 × 100",
         "note": "需确认净利润口径、平均资产算法、年化方式；教学版口径"},
        {"name": "ROE", "field": "ROE", "unit": "%",
         "formula": "净利润 / 平均净资产 × 100",
         "note": "与加权平均 ROE 口径不同，不可直接引用披露值对比；教学版口径"},
        {"name": "成本收入比", "field": "cost_income_ratio", "unit": "%",
         "formula": "营业费用 / 营业收入 × 100",
         "note": "费用项目定义需核对，不能把所有营业费用视为监管口径；教学版口径"},
        {"name": "净息差", "field": "net_interest_margin", "unit": "%",
         "formula": "直接采用银行披露值",
         "note": "优先采用银行披露值，不用简化公式替代"},
    ]
