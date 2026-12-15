import csv
import io
from decimal import Decimal

import pytest

from data import fetch
from data.clean import F, number, row, extract, reconcile
from data.pipeline import bundle, latest, publish


@pytest.mark.parametrize("token", ["", "–", "NaN", "inf", "1,2", "1O0", "1.5", "—"])
def test_no_imputation(token):
    with pytest.raises(ValueError):
        number(token)


def test_financial_tokens():
    assert number("（12,482）") == -12482
    assert number("０.９４", True) == Decimal("0.94")
    assert number("0") == 0


def test_missing_or_ambiguous_row():
    for lines in [[], ["净利润 8 7"]*2, ["净利润 8 7 6"]]:
        with pytest.raises(ValueError):
            row(lines, "净利润", 2)


def test_corrupt_cached_pdf(tmp_path, monkeypatch):
    with pytest.raises(FileNotFoundError):
        fetch.collect(tmp_path, offline=True)
    monkeypatch.setattr(fetch.time, "sleep", lambda _: None)
    monkeypatch.setattr(fetch, "download", lambda _: b"%PDF-test%%EOF")
    reports = fetch.collect(tmp_path)
    path = tmp_path / "raw" / reports[0]["filename"]
    path.write_bytes(b"%PDF-altered%%EOF")
    with pytest.raises(ValueError, match="缓存校验"):
        fetch.collect(tmp_path, offline=True)


def test_non_pdf():
    with pytest.raises(ValueError):
        fetch.check_pdf(b"<html>blocked</html>")


def test_incomplete_snapshot(tmp_path):
    with pytest.raises(ValueError):
        publish({"panel.csv": b"a"}, tmp_path)
    assert not (tmp_path / "CURRENT").exists()


def test_wrong_year():
    with pytest.raises(ValueError, match="身份"):
        extract({1: "招商银行股份有限公司 2024年度报告（A股） 2.1 本集团主要会计数据和财务指标"}, {"year": 2025})


@pytest.fixture(scope="module")
def real():
    if not (fetch.DATA / "raw").exists():
        pytest.skip("须先执行 python -m data.pipeline 下载原件")
    return bundle(fetch.DATA, fetch.collect(offline=True))


def read(files, name):
    return list(csv.DictReader(io.StringIO(files[name].decode("utf-8-sig"))))


def test_three_reports(real):
    panel = {row["年度"]: row for row in read(real, "panel.csv")}
    assert panel["2023"]["营业收入（亿元）"] == "3391.23"
    assert panel["2024"]["净利息收益率（%）"] == "1.98"
    assert panel["2025"]["营业收入增量（亿元）"] == "0.44"
    assert panel["2025"]["净利息收入变动（利率）（亿元）"] == "-124.82"
    assert panel["2025"]["净利息收益率变动（基点）"] == "-11"
    assert panel["2025"]["净利润（亿元）"] != panel["2025"]["归属于本行股东的净利润（亿元）"]
    checks = read(real, "checks.csv")
    assert len(checks) >= 78 and all(c["expected"] == c["calculated"] for c in checks)


def test_traceable(real):
    rows = read(real, "evidence.csv")
    assert len(rows) >= 135
    assert len({(r["report_year"], r["period"], r["field"]) for r in rows}) == len(rows)
    for r in rows:
        assert r["token"] in r["original_line"]
        assert r["url"].endswith("#page=" + r["pdf_page"])
        assert r["is_demo"] == "False" and r["review"] == "待人工复核"
    assert {r["field"] for r in rows if r["report_year"] == r["period"]} == set(F)


def test_restatement_and_broken_balance(real):
    data = {2025: {}, 2024: {}}
    for r in read(real, "evidence.csv"):
        if r["report_year"] == "2025":
            data[int(r["period"])][r["field"]] = Decimal(r["value"])
    prior = dict(data[2024], npl=Decimal("1.20"))
    with pytest.raises(ValueError, match="比较列"):
        reconcile(2025, data, prior)
    data[2025]["fees"] += 1
    with pytest.raises(ValueError, match="营业收入"):
        reconcile(2025, data, None)
