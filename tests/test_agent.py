import pytest
from data.fetch import DATA

from agent.graph import run_agent

pytestmark = pytest.mark.skipif(not (DATA/"CURRENT").exists(), reason="需要本地快照")


@pytest.mark.parametrize("question,expected", [
    ("招行2024年净利息收入","2112.77 亿元"), ("招商银行2025年归母净利润","1501.81 亿元"),
    ("2025年净利润","1511.26 亿元"), ("2023年不良贷款率","0.95%"),
    ("营业收入","3375.32 亿元"), ("2024年净息差","1.98%")])
def test_qa(question,expected):
    out = run_agent(question)
    assert len(out.facts) == 1 and out.facts[0].value == expected
    assert out.sources[0].page == out.facts[0].page
    assert not out.facts[0].is_demo and out.facts[0].source.startswith("https://static.cninfo.com.cn/")


def test_export(tmp_path):
    from openpyxl import load_workbook

    from report.exporter import export_excel, export_pdf
    result = run_agent("2025年净息差")
    path = export_excel(result, tmp_path/"report.xlsx")
    assert load_workbook(path)["可核验事实"]["B2"].value=="1.87%"
    assert export_pdf(result, tmp_path/"report.pdf").read_bytes().startswith(b"%PDF")
