"""数据质量校验测试（手册 9.1：至少 10 个异常案例）。"""
import numpy as np
import pandas as pd
import pytest

from src.data_loader import filter_by_bank_year, load_financial_data, validate_financial_data
from src.metrics import REQUIRED_COLUMNS


def _valid_df() -> pd.DataFrame:
    return pd.DataFrame({
        "bank_name": ["甲银行", "甲银行"],
        "year": [2023, 2024],
        "operating_revenue": [100.0, 120.0],
        "net_profit": [20.0, 30.0],
        "operating_expenses": [40.0, 48.0],
        "average_assets": [1000.0, 1100.0],
        "average_equity": [100.0, 120.0],
    })


def test_load_csv(tmp_path):
    original = _valid_df()
    original.to_csv(tmp_path/"check.csv", index=False)
    assert load_financial_data(tmp_path/"check.csv").equals(original)


def test_load_missing_file():
    with pytest.raises(FileNotFoundError):
        load_financial_data("data/not_exists.csv")


def test_load_unsupported_format(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="不支持"):
        load_financial_data(p)


def test_valid_data_passes():
    r = validate_financial_data(_valid_df())
    assert r.ok and not r.errors


def test_missing_required_columns():
    df = _valid_df().drop(columns=["net_profit", "average_assets"])
    r = validate_financial_data(df)
    assert not r.ok
    assert any("缺少必要字段" in e for e in r.errors)


def test_empty_dataframe():
    r = validate_financial_data(pd.DataFrame())
    assert not r.ok


def test_duplicate_bank_year():
    df = _valid_df()
    df = pd.concat([df, df.iloc[[0]]], ignore_index=True)
    r = validate_financial_data(df)
    assert any("重复" in e for e in r.errors)


def test_missing_year_value():
    df = _valid_df()
    df.loc[0, "year"] = np.nan
    r = validate_financial_data(df)
    assert not r.ok
    assert any("年份" in e for e in r.errors)


def test_illegal_year():
    df = _valid_df()
    df.loc[0, "year"] = 1800
    r = validate_financial_data(df)
    assert any("年份" in e for e in r.errors)


def test_negative_amount_warning():
    df = _valid_df()
    df.loc[0, "operating_revenue"] = -100.0
    r = validate_financial_data(df)
    assert any("负值" in w for w in r.warnings)


def test_type_error_in_year():
    df = _valid_df()
    df["year"] = df["year"].astype(object)  # pandas 3.x 不允许字符串写入 int64 列
    df.loc[0, "year"] = "abc"
    r = validate_financial_data(df)
    assert not r.ok
    assert any("年份" in e for e in r.errors)


def test_missing_value_warning():
    df = _valid_df()
    df.loc[0, "net_profit"] = np.nan
    r = validate_financial_data(df)
    assert any("缺失" in w for w in r.warnings)


def test_filter_by_bank_and_year():
    df = _valid_df()
    out = filter_by_bank_year(df, ["甲银行"], 2024, 2025)
    assert list(out.year) == [2024]
