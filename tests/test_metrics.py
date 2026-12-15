"""财务计算测试。"""
import math

import numpy as np
import pandas as pd
import pytest

from src.metrics import calculate_bank_metrics, metric_definitions


def _base_df() -> pd.DataFrame:
    return pd.DataFrame({
        "bank_name": ["甲银行", "甲银行", "乙银行", "乙银行"],
        "year": [2023, 2024, 2023, 2024],
        "operating_revenue": [100.0, 120.0, 200.0, 180.0],
        "net_profit": [20.0, 30.0, 40.0, 36.0],
        "operating_expenses": [40.0, 48.0, 80.0, 72.0],
        "average_assets": [1000.0, 1100.0, 2000.0, 2000.0],
        "average_equity": [100.0, 120.0, 200.0, 210.0],
    })


def test_required_columns_missing():
    df = _base_df().drop(columns=["net_profit"])
    with pytest.raises(ValueError, match="缺少必要字段"):
        calculate_bank_metrics(df)


def test_first_year_growth_is_nan():
    r = calculate_bank_metrics(_base_df())
    first = r[r["year"] == 2023]
    assert first["revenue_growth"].isna().all()
    assert first["profit_growth"].isna().all()


def test_revenue_growth_甲():
    r = calculate_bank_metrics(_base_df())
    v = r[(r.bank_name == "甲银行") & (r.year == 2024)]["revenue_growth"].iloc[0]
    assert math.isclose(v, 20.0)


def test_revenue_growth_乙_negative():
    r = calculate_bank_metrics(_base_df())
    v = r[(r.bank_name == "乙银行") & (r.year == 2024)]["revenue_growth"].iloc[0]
    assert math.isclose(v, -10.0)


def test_profit_growth_甲():
    r = calculate_bank_metrics(_base_df())
    v = r[(r.bank_name == "甲银行") & (r.year == 2024)]["profit_growth"].iloc[0]
    assert math.isclose(v, 50.0)


def test_roa_values():
    r = calculate_bank_metrics(_base_df())
    v = r[(r.bank_name == "甲银行") & (r.year == 2024)]["ROA"].iloc[0]
    assert math.isclose(v, 30 / 1100 * 100)


def test_roe_values():
    r = calculate_bank_metrics(_base_df())
    v = r[(r.bank_name == "甲银行") & (r.year == 2024)]["ROE"].iloc[0]
    assert math.isclose(v, 30 / 120 * 100)


def test_cost_income_ratio():
    r = calculate_bank_metrics(_base_df())
    v = r[(r.bank_name == "乙银行") & (r.year == 2023)]["cost_income_ratio"].iloc[0]
    assert math.isclose(v, 40.0)


def test_no_cross_group_contamination():
    """不同银行同比互不串组：首年均 NaN。"""
    df = _base_df()
    df.loc[df.bank_name == "乙银行", "year"] = [2024, 2025]
    r = calculate_bank_metrics(df)
    # 每家银行首年（按各自最小年份）同比必须为 NaN，不跨银行比较
    for bank in r.bank_name.unique():
        sub = r[r.bank_name == bank].sort_values("year")
        assert pd.isna(sub["revenue_growth"].iloc[0]), f"{bank} 首年同比应为 NaN"
    a = r[(r.bank_name == "甲银行") & (r.year == 2024)]["revenue_growth"].iloc[0]
    b = r[(r.bank_name == "乙银行") & (r.year == 2025)]["revenue_growth"].iloc[0]
    assert math.isclose(a, 20.0) and math.isclose(b, -10.0)


def test_division_by_zero_revenue():
    df = _base_df()
    df.loc[0, "operating_revenue"] = 0.0
    r = calculate_bank_metrics(df)
    v = r[(r.bank_name == "甲银行") & (r.year == 2024)]["revenue_growth"].iloc[0]
    assert pd.isna(v)  # 分母为 0 不产生 inf


def test_division_by_zero_assets():
    df = _base_df()
    # 精确定位到甲银行 2023（排序后行号会变，故用条件取值）
    df.loc[(df.bank_name == "甲银行") & (df.year == 2023), "average_assets"] = 0.0
    r = calculate_bank_metrics(df)
    v = r[(r.bank_name == "甲银行") & (r.year == 2023)]["ROA"].iloc[0]
    assert pd.isna(v)  # 分母为 0 -> NaN


def test_missing_value_handling():
    df = _base_df()
    df.loc[(df.bank_name == "甲银行") & (df.year == 2024), "net_profit"] = np.nan
    r = calculate_bank_metrics(df)
    sub = r[(r.bank_name == "甲银行") & (r.year == 2024)].iloc[0]
    assert pd.isna(sub["ROE"])  # 分子缺失 -> ROE 为 NaN


def test_input_not_modified():
    df = _base_df()
    before = df.copy(deep=True)
    calculate_bank_metrics(df)
    pd.testing.assert_frame_equal(df, before)


def test_sorted_by_bank_and_year():
    df = _base_df().iloc[::-1]
    r = calculate_bank_metrics(df)
    # 排序后银行分组连续，且每组内年份升序
    groups = r.groupby("bank_name", sort=True)["year"].apply(list)
    for bank, years in groups.items():
        assert years == sorted(years), f"{bank} 年份未升序"


def test_metric_definitions_complete():
    defs = metric_definitions()
    assert len(defs) >= 6
    for d in defs:
        assert {"name", "field", "unit", "formula", "note"}.issubset(d)
        assert d["note"].strip() and d["formula"].strip()
    assert "披露值" in next(d["formula"] for d in defs if d["field"] == "net_interest_margin")
