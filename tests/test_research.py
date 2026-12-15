import json

import httpx
import pytest
from data.fetch import DATA, ROOT
from data.pipeline import latest
from streamlit.testing.v1 import AppTest

from agent.graph import run_agent

real = pytest.mark.skipif(not (DATA / "CURRENT").exists(), reason="需要真实快照")


@real
@pytest.mark.parametrize(
    "q,answer",
    [
        ("2025年营业收入同比", "+0.01%"),
        ("2023年净息差同比变化", "-25 基点"),
        ("2025年归母净利润增长率", "+1.21%"),
        ("2025年净利息收入增量", "+43.16 亿元"),
        ("2025年拨备覆盖率变化", "-20.19 个百分点"),
        ("2025年降息对净息差有什么影响", "无法"),
        ("2025年净息差为什么下降", "生息资产"),
        ("2025年营业收入同比增加多少亿元", "+0.44 亿元"),
    ],
)
def test_changes(q, answer):
    result = run_agent(q)
    assert result.facts and answer in result.summary
    assert result.facts[0].page
    assert result.trace[-1]["version"] == latest().name


@real
@pytest.mark.parametrize(
    "q",
    [
        "工商银行2025年降息对净息差有什么影响",
        "2022年政策影响",
        "2025年规模影响同比",
        "2025年信用减值损失增长率",
    ],
)
def test_out_of_scope(q):
    assert not run_agent(q).facts


@real
def test_topics():
    from agent.research import TOPICS, report

    for year in (2023, 2024, 2025):
        for topic in TOPICS:
            result = report(latest(), year, topic)
            assert result.facts and all(
                f.page and f.source.endswith(f".PDF#page={f.page}") for f in result.facts
            )
            assert result.summary and result.sources
            if topic == "政策对照":
                assert any(
                    s.kind == "other" and s.year == year and ".gov.cn/" in s.name
                    for s in result.sources
                )
                assert "无法" in result.summary


def test_model_transport(monkeypatch):
    from agent.model import explain
    from agent.schemas import AgentOutput, Fact

    out = AgentOutput(query="PRIVATE", facts=[Fact(statement="净息差", value="1.87%", page=16)])

    def post(self, url, **kw):
        assert url == "https://api.deepseek.com/chat/completions"
        assert kw["headers"]["Authorization"] == "Bearer ephemeral"
        assert "PRIVATE" not in str(kw["json"]) and "ephemeral" not in str(kw["json"])
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={"choices": [{"message": {"content": json.dumps({"text": "净息差为{A}。"})}}]},
        )

    monkeypatch.setattr(httpx.Client, "post", post)
    assert explain(out, "DeepSeek", "ephemeral", "deepseek-flash").startswith("净息差为1.87%")


@pytest.mark.parametrize(
    "bad",
    ["净息差99%", "借助{Z}改善", "<img src=x>{A}", "净息差下降", "访问 https://example.org {A}"],
)
def test_bad_model_data(bad):
    from agent.model import render
    from agent.schemas import Fact

    with pytest.raises(ValueError):
        render(bad, [Fact(statement="净息差", value="1.87%")])


@real
def test_ui_topics_and_ai(monkeypatch):
    from agent import model

    calls = []

    def reply(*args):
        calls.append(True)
        return "经核对的解读"

    monkeypatch.setattr(model, "explain", reply)
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    assert not app.exception
    app.pills[0].set_value("资产质量").run()
    assert not app.exception and "不良贷款率" in app.metric[0].label
    app.pills[0].set_value("政策对照").run()
    assert not app.exception and any("LPR" in m.value for m in app.markdown)
    app.selectbox(key="provider").select("本机服务").run()
    assert not calls
    app.button(key="generate").click().run()
    assert not app.exception and len(calls) == 1
    app.run()
    assert len(calls) == 1
    app.sidebar.selectbox[0].select(2023).run()
    assert len(calls) == 1 and "经核对的解读" not in str(app.text)


def test_server_config(monkeypatch, tmp_path):
    from agent import model

    monkeypatch.delenv("BANKING_QWEN_KEY", raising=False)
    monkeypatch.setattr(model, "ENV_FILE", tmp_path / ".env")
    model.ENV_FILE.write_text("BANKING_QWEN_KEY=from-file")
    assert model.server_key("通义千问") == "from-file"
    monkeypatch.setenv("BANKING_QWEN_KEY", "from-shell")
    assert model.server_key("通义千问") == "from-shell"
    assert model.server_key("本机服务") == ""


@real
def test_timeout_is_private_and_no_retry(monkeypatch):
    calls = []

    def fail(self, url, **kw):
        calls.append(url)
        assert kw["headers"]["Authorization"] == "Bearer confidential"
        raise httpx.ReadTimeout("confidential")

    monkeypatch.setattr(httpx.Client, "post", fail)
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    app.selectbox(key="provider").select("DeepSeek").run()
    app.text_input(key="key_DeepSeek").input("confidential")
    assert not calls
    app.button(key="generate").click().run()
    assert not app.exception and app.warning and "confidential" not in str(app.warning)
    assert app.metric[0].value == "1.87%"
    app.selectbox(key="provider").select("仅本地计算").run()
    app.selectbox(key="provider").select("DeepSeek").run()
    assert not app.text_input(key="key_DeepSeek").value
    assert len(calls) == 1


@real
def test_all_views():
    from agent.research import TOPICS

    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=20).run()
    for year in (2025, 2024, 2023):
        app.sidebar.selectbox[0].select(year).run()
        for topic in TOPICS:
            app.pills[0].set_value(topic).run()
            assert not app.exception and not app.error and len(app.metric) == 4
            assert len(app.get("plotly_chart")) == (0 if topic == "政策对照" else 2)


@real
def test_policy_downloads(tmp_path):
    from openpyxl import load_workbook

    from agent.research import report
    from report.exporter import export_excel, export_pdf

    result = report(latest(), 2025, "政策对照")
    path = export_excel(result, tmp_path / "policy.xlsx")
    wb = load_workbook(path)
    assert "LPR" in wb["分析概览"]["B5"].value
    assert any("gov.cn" in r[0] for r in wb["来源"].values)
    assert export_pdf(result, tmp_path / "policy.pdf").read_bytes().startswith(b"%PDF")


def test_local_no_auth_and_no_redirect(monkeypatch):
    from agent import model
    from agent.schemas import AgentOutput, Fact

    def redirect(self, url, **kw):
        assert not self.follow_redirects
        assert url.startswith("http://127.0.0.1:11434/") and not kw["headers"]
        return httpx.Response(
            302, request=httpx.Request("POST", url), headers={"Location": "https://example.org"}
        )

    monkeypatch.setattr(httpx.Client, "post", redirect)
    with pytest.raises(httpx.HTTPStatusError):
        model.explain(
            AgentOutput(facts=[Fact(statement="净息差", value="1.87%", page=16)]),
            "本机服务",
            "",
            "qwen3:4b",
        )


@real
def test_disclosed_change_is_not_differenced_twice():
    result = run_agent("2025年净利息收入变动（规模）")
    assert result.facts[0].value == "167.98 亿元"
    assert not run_agent("2025年净息差同比增加多少亿元").facts
