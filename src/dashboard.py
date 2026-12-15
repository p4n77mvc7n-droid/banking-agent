"""只读真实年报界面。禁止把演示知识库或 LLM 作为回退来源。"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data.clean import F, RATIOS
from data.pipeline import resolve

TEAL = "#006F68"
RUST = "#B7512E"
INK = "#294967"


def bridge(names, numbers):
    fig = go.Figure(go.Waterfall(
        orientation="v", measure=["relative"]*(len(names)-1)+["total"],
        x=names, y=[*numbers[:-1], 0], text=[f"{n:+.2f}" for n in numbers],
        textposition="outside", connector={"line": {"color": "#95A4B2"}},
        decreasing={"marker": {"color": RUST}}, increasing={"marker": {"color": TEAL}},
        totals={"marker": {"color": INK}}, hovertemplate="%{x} %{text} 亿元<extra></extra>",
    ))
    fig.update_layout(height=300, showlegend=False, margin=dict(l=12, r=12, t=25, b=15),
                      waterfallgap=0.25, font=dict(size=13))
    fig.update_yaxes(zeroline=True, zerolinecolor="#98A7B5", ticksuffix=" 亿")
    fig.update_xaxes(type="category")
    return fig


def show_real():
    st.caption("招商银行   /   600036.SH    ·    集团合并口径    ·    A 股年度报告")
    st.title("净息差与营业收入拆解")
    try:
        folder, warning = resolve()
        if warning:
            st.warning(warning)
    except (OSError, ValueError) as exc:
        st.error("缺少完整的年报数据快照，已停止展示。请先在项目根目录运行 python -m data.pipeline")
        st.caption(str(exc))
        return
    panel = pd.read_csv(folder / "panel.csv").set_index("年度")
    evidence = pd.read_csv(folder / "evidence.csv", dtype={"token": str, "value": str})
    checks = pd.read_csv(folder / "checks.csv")
    st.sidebar.header("真实年报分析")
    year = st.sidebar.selectbox("报告年度", sorted(panel.index, reverse=True))
    cells = evidence[evidence.report_year == year]
    current = cells[cells.period == year].set_index("field")
    record = panel.loc[year]
    st.sidebar.info(f"已读取 {len(panel)} 份年报，完成 {len(checks)} 项数值校验。原始字段待人工复核。")
    st.sidebar.caption(f"数据版本 {folder.name}  ·  本地计算，无模型调用")

    def money(key, suffix=""):
        return record[F[key]+suffix+"（亿元）"]

    def delta(key):
        return money(key, "增量")

    def percent(key):
        return record[F[key]+"（%）"]

    def growth(key):
        return record[F[key]+"同比（%）"]

    def source(key):
        cell = current.loc[key]
        return f"[PDF 第 {cell.pdf_page} 页]({cell.url})"

    st.html("""
    <style>
    .st-key-figures {container-type:inline-size}
    .st-key-figures [data-testid="stMetricValue"] {font-size:clamp(1.15rem,3.35cqi,2rem)}
    @container (max-width: 670px) {
        .st-key-figures [data-testid="stColumn"] {min-width:calc(50% - 1rem);flex:1 1 45%}
        .st-key-figures [data-testid="stMetricValue"] {font-size:clamp(1.2rem,5cqi,1.7rem)}
    }
    </style>""")
    cols = st.container(key="figures").columns(4)
    cards = [
        ("净利息收益率", f"{percent('nim'):.2f}%", f"{record['净利息收益率变动（基点）']:+} 基点"),
        ("净利息收入（亿元）", f"{money('nii'):,.2f}", f"{growth('nii'):+.2f}%"),
        ("营业收入（亿元）", f"{money('revenue'):,.2f}", f"{growth('revenue'):+.2f}%"),
        ("归母净利润（亿元）", f"{money('parent_profit'):,.2f}", f"{growth('parent_profit'):+.2f}%"),
    ]
    for col, (label, value, change) in zip(cols, cards):
        col.metric(label, value, change, border=True)
    st.caption(f"{year} 年与 {year-1} 年比较  ·  金额为人民币亿元  ·  1 个基点等于 0.01 个百分点")

    col_a, col_b = st.columns(2, gap="medium")
    with col_a:
        st.subheader("净利息收入的变化")
        st.write(f"生息资产平均余额同比变化 {growth('earning_assets'):+.2f}%，"
                 f"规模和利率两项合计影响净利息收入 **{delta('nii'):+.2f} 亿元**。")
        st.plotly_chart(bridge(["规模影响", "利率影响", "净利息增量"],
                               [money("volume"), money("rate"), delta("nii")]), width="stretch")
        st.caption(f"年报把规模与利率共同变化的影响计入规模项。见{source('earning_assets')}、{source('rate')}。")
    with col_b:
        st.subheader("营业收入的变化")
        st.write(f"净利息和净手续费及佣金收入合计变化 {delta('nii')+delta('fees'):+.2f} 亿元，"
                 f"计入其他净收入后，营收变化 **{delta('revenue'):+.2f} 亿元**。")
        st.plotly_chart(bridge(["净利息", "净手续费", "其他净收入", "营收增量"],
                               [delta(k) for k in ("nii", "fees", "other", "revenue")]), width="stretch")
        st.caption(f"按收入项目计算增量，不推断因果。净手续费指净手续费及佣金收入。见{source('revenue')}、{source('fees')}。")

    st.subheader("年报指标问答")
    question = st.text_input("查询招商银行已披露的指标", placeholder="例如，2023至2025年净息差和营业收入")
    if question.strip():
        from agent.graph import run_agent
        from report.exporter import export_excel, export_pdf
        from tempfile import TemporaryDirectory
        from pathlib import Path
        result = run_agent(question if any(c.isdigit() for c in question) else f"{year}年{question}")
        st.write(result.summary)
        if result.facts:
            for fact in result.facts:
                st.caption(f"{fact.statement} · [年报第 {fact.page} 页]({fact.source})")
            with TemporaryDirectory() as tmp:
                excel, pdf, raw = st.columns(3)
                excel.download_button("Excel 报告", export_excel(result, Path(tmp)/"a.xlsx").read_bytes(), "report.xlsx")
                pdf.download_button("PDF 报告", export_pdf(result, Path(tmp)/"a.pdf").read_bytes(), "report.pdf")
                raw.download_button("JSON 结果", result.model_dump_json(indent=2), "result.json")
    trend, proof, inspect = st.tabs(["跨年对照", "查阅年报原文", "校验与下载"])
    with trend:
        keys = ["revenue", "nii", "fees", "other", "earning_assets", "nim", "profit",
                "parent_profit", "roaa", "weighted_roe", "cost_income", "npl", "coverage"]
        names = [F[k]+("（%）" if k in RATIOS else "（亿元）") for k in keys]
        table = panel[names].T
        table.columns = table.columns.astype(str)
        st.dataframe(table.style.format("{:,.2f}"), width="stretch", height=500)
        st.caption("收益率和风险指标采用年报披露值。净利润包含少数股东损益。归母净利润仅归属于本行股东。")
    with proof:
        key = st.selectbox("选择披露字段", sorted(current.index, key=lambda k: k != "nim"), format_func=F.get)
        item = current.loc[key]
        st.markdown(f"**{item['table']}**　{source(key)}")
        st.code(item.original_line, language=None)
        st.write(f"提取列为 {item.column}，原始数值为 {item.token}，单位为 {item.unit}。")
        st.caption(f"物理页码从 PDF 封面起算。文件 SHA-256 为 {item.sha256}")
        st.dataframe(cells[["period", "label", "column", "token", "unit", "pdf_page"]].rename(columns={
            "period":"年度", "label":"指标", "column":"列", "token":"原值", "unit":"单位", "pdf_page":"PDF 页码"
        }), hide_index=True, width="stretch")
    with inspect:
        st.write("同比取同一份报告的本期与上期数。第一年的上期只用于比较，未另行抓取该年年报。")
        st.caption("因数据缺失、表式变化或比较期重述导致构建失败时，页面保留上次通过校验的快照。")
        cols = st.columns(4)
        for col, stem, label in zip(cols, ["panel", "evidence", "checks", "manifest"],
                                    ["清洗数据", "取数明细", "校验记录", "来源清单"]):
            col.download_button(label, (folder / f"{stem}.csv").read_bytes(),
                                f"cmb_{stem}.csv", "text/csv", width="stretch")
        st.dataframe(checks.rename(columns={"report_year":"年报", "check":"核验项", "calculated":"复算值",
                                           "expected":"对照值"}), hide_index=True, width="stretch")
