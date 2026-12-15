import pandas as pd
import pytest
from agent.graph import run_agent
from test_data_loader import _valid_df
from src.metrics import calculate_bank_metrics
from src.data_loader import validate_financial_data, load_financial_data


def test_missing_year():
    df = _valid_df()
    df.loc[1,"year"] = 2025
    out = calculate_bank_metrics(df[df.year != 2024])
    assert out.revenue_growth.isna().all() and out.profit_growth.isna().all()


def test_quality():
    for key, value in [("year", 2024.5), ("year", float("inf")), ("net_profit", float("inf")), ("bank_name", " ")]:
        frame = _valid_df().astype({key: object})
        frame.loc[0, key] = value
        assert not validate_financial_data(frame)
    frame = pd.concat([_valid_df(), _valid_df()])
    with pytest.raises(ValueError):
        calculate_bank_metrics(frame)


@pytest.mark.parametrize("question", ["宁波银行2024年净利润是多少", "比较招商银行和工商银行2025年经营情况",
                                    "建设银行2024年营收", "宁波银行年报原文"])
def test_no_silent_substitution(tmp_path, question, monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "offline")
    result = run_agent(question)
    assert not result.facts
