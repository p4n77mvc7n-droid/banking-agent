"""招商银行年度经营分析。"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from data.clean import BRIDGE, RATIOS, F
from data.pipeline import resolve

from agent.model import PROVIDERS
from agent.research import LABELS, TOPICS, report, value
from agent.research import evidence as read_rows
from src.research_ui import (
    LOCAL,
    downloads,
    draw_trends,
    model_panel,
    questions,
    show_policy,
    source_links,
)

GOLD = "#E5C183"
SILVER = "#939DAA"
IVORY = "#F4F1EA"
MUTED = "#B7B6B3"


def bridge(names, numbers):
    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=["relative"] * (len(names) - 1) + ["total"],
            x=names,
            y=[*numbers[:-1], 0],
            text=[f"{n:+.2f}" for n in numbers],
            textposition="outside",
            textfont=dict(size=13, color=IVORY),
            connector={"line": {"color": "#85827C", "width": 1, "dash": "dot"}},
            decreasing={"marker": {"color": SILVER}},
            increasing={"marker": {"color": GOLD}},
            totals={"marker": {"color": IVORY}},
            hovertemplate="%{x}  %{text} 亿元<extra></extra>",
        )
    )
    fig.update_layout(
        height=236,
        showlegend=False,
        margin=dict(l=4, r=4, t=22, b=8),
        waterfallgap=0.46,
        font=dict(family='system-ui, "PingFang SC", sans-serif', size=12, color=MUTED),
        paper_bgcolor="#191A1D",
        plot_bgcolor="#191A1D",
        modebar=dict(bgcolor="#191A1D", color=MUTED, activecolor=GOLD),
        hoverlabel=dict(bgcolor="#252629", bordercolor="#65635F", font_color=IVORY),
    )
    fig.update_yaxes(
        zeroline=True,
        zerolinecolor="#67686B",
        gridcolor="#323336",
        griddash="dot",
        nticks=5,
        automargin=True,
    )
    fig.update_xaxes(
        type="category", automargin=True, tickangle=0, tickfont_color="#D5D3CE", ticklabelstandoff=8
    )
    return fig


def show_bridge(names, numbers):
    description = "，".join(f"{name} {number:+.2f} 亿元" for name, number in zip(names, numbers))
    st.plotly_chart(
        bridge(names, numbers),
        width="stretch",
        theme=None,
        alt=description,
        config={"displaylogo": False, "scrollZoom": False},
    )


def report_sidebar(panel, checks, folder):
    with st.sidebar:
        with st.container(key="brand", gap="xsmall"):
            st.header("Banking Agent", icon=":material/account_balance:", anchor=False)
            st.caption("年报研究　·　v0.11")
        year = st.selectbox(
            "报告年度",
            sorted(panel.index, reverse=True),
            icon=":material/calendar_today:",
            key="report_year",
        )
        st.selectbox(
            "解读方式",
            [LOCAL, *PROVIDERS],
            key="provider",
            icon=":material/tune:",
            help="本地计算免费。选择模型后可在专题下方配置并手动生成解读。",
        )
        with st.container(key="reports", gap=None):
            st.caption("年报原件")
            manifest = pd.read_csv(folder / "manifest.csv")
            for item in manifest.sort_values("year", ascending=False).itertuples():
                st.link_button(
                    f"{item.year} 年度报告",
                    item.url,
                    icon=":material/description:",
                    type="tertiary",
                    width="stretch",
                    help=item.title,
                )
        with st.container(key="verification", gap="xsmall"):
            st.markdown(":material/fact_check:　数据状态")
            st.caption(
                f"已读取 {len(panel)} 份年报，完成 {len(checks)} 项数值校验。原始字段待人工复核。"
            )
            st.caption(f"数据版本 {folder.name}")
    return year


def show_real():
    st.html(Path(__file__).with_name("dashboard.css"))
    try:
        folder, warning = resolve()
        if warning:
            st.warning(warning)
    except (OSError, ValueError) as exc:
        st.title("银行年度经营分析")
        st.error("缺少完整的年报数据快照，已停止展示。请先在项目根目录运行 python -m data.pipeline")
        st.caption(str(exc))
        return
    panel = pd.read_csv(folder / "panel.csv").set_index("年度")
    evidence = pd.read_csv(folder / "evidence.csv", dtype={"token": str, "value": str})
    checks = pd.read_csv(folder / "checks.csv")
    year = report_sidebar(panel, checks, folder)
    cells = evidence[evidence.report_year == year]
    current = cells[cells.period == year].set_index("field")
    record = panel.loc[year]
    with st.container(key="masthead", gap="small"):
        st.title("银行年度经营分析")
        lines = "".join(f'<i style="--n:{n}"></i>' for n in range(23))
        st.html(f"""
            <div class="report-meta">
                <span><strong>招商银行</strong>　600036.SH</span>
                <span>{year} 年 A 股年度报告</span><span>集团合并口径</span>
                <div class="engraving" aria-hidden="true">{lines}</div>
            </div>
        """)

    topic = st.pills(
        "分析专题",
        list(TOPICS),
        default="经营概览",
        required=True,
        key="topic",
        label_visibility="collapsed",
        wrap=True,
    )
    rows = read_rows(folder)
    result = report(folder, year, topic, rows)

    def money(key, suffix=""):
        return record[F[key] + suffix + "（亿元）"]

    def delta(key):
        return money(key, "增量")

    def growth(key):
        return record[F[key] + "同比（%）"]

    def source(key):
        cell = current.loc[key]
        return f"[PDF 第 {cell.pdf_page} 页]({cell.url})"

    cols = st.container(key="figures").columns(4, gap=None)
    for col, key in zip(cols, TOPICS[topic]):
        ratio = key in RATIOS
        number = Decimal(current.loc[key, "value"])
        label = LABELS[key] + ("" if ratio or len(LABELS[key]) > 6 else "（亿元）")
        amount = f"{number:,.2f}%" if ratio else f"{number / 100:,.2f}"
        if key in BRIDGE:
            change = None
        else:
            mode = "delta" if ratio or key in ("admin", "credit") else "growth"
            change = value(rows, year, key, mode)
        col.metric(
            label, amount, change, delta_color="off", delta_description="同比" if change else None
        )
    st.html(
        f'<div class="comparison"><span>{year} 年与 {year - 1} 年比较</span>'
        "<span>金额为人民币亿元</span><span>1 个基点等于 0.01 个百分点</span></div>"
    )

    if topic == "经营概览":
        col_a, col_b = st.container(key="bridges").columns(2, gap="small")
        with col_a.container(key="interest", height="stretch", gap="small"):
            st.subheader("净利息收入的变化", icon=":material/waterfall_chart:")
            st.write(
                f"生息资产平均余额同比变化 {growth('earning_assets'):+.2f}%，"
                f"规模和利率两项合计影响净利息收入 **{delta('nii'):+.2f} 亿元**。"
            )
            show_bridge(
                ["规模影响", "利率影响", "净利息增量"],
                [money("volume"), money("rate"), delta("nii")],
            )
            st.caption(
                "年报把规模与利率共同变化的影响计入规模项。  \n"
                f"来源　{source('earning_assets')}　{source('rate')}"
            )
        with col_b.container(key="revenue", height="stretch", gap="small"):
            st.subheader("营业收入的变化", icon=":material/stacked_bar_chart:")
            st.write(
                f"净利息和净手续费及佣金收入合计变化 {delta('nii') + delta('fees'):+.2f} 亿元，"
                f"计入其他净收入后，营收变化 **{delta('revenue'):+.2f} 亿元**。"
            )
            show_bridge(
                ["净利息", "净手续费", "其他净收入", "营收增量"],
                [delta(k) for k in ("nii", "fees", "other", "revenue")],
            )
            st.caption(
                "按收入项目计算增量，不推断因果。净手续费指净手续费及佣金收入。  \n"
                f"来源　{source('revenue')}　{source('fees')}"
            )

    elif topic == "政策对照":
        show_policy(year, result)
    else:
        st.markdown(result.summary)
        draw_trends(topic, year, evidence)
    if topic != "经营概览":
        source_links(result)
    model_panel(result, year, topic, folder.name)
    questions(folder, year)
    trend, proof, inspect = st.tabs(["跨年对照", "查阅年报原文", "校验与下载"])
    with trend:
        keys = [
            "revenue",
            "nii",
            "fees",
            "other",
            "earning_assets",
            "nim",
            "profit",
            "parent_profit",
            "roaa",
            "weighted_roe",
            "cost_income",
            "npl",
            "coverage",
        ]
        names = [F[k] + ("（%）" if k in RATIOS else "（亿元）") for k in keys]
        table = panel[names].T
        table.columns = table.columns.astype(str)
        st.dataframe(table.style.format("{:,.2f}"), width="stretch", height=500)
        st.caption(
            "收益率和风险指标采用年报披露值。净利润包含少数股东损益。归母净利润仅归属于本行股东。"
        )
    with proof:
        key = st.selectbox(
            "选择披露字段", sorted(current.index, key=lambda k: k != "nim"), format_func=F.get
        )
        item = current.loc[key]
        st.markdown(f"**{item['table']}**　{source(key)}")
        st.code(item.original_line, language=None)
        st.write(f"提取列为 {item.column}，原始数值为 {item.token}，单位为 {item.unit}。")
        st.caption(f"物理页码从 PDF 封面起算。文件 SHA-256 为 {item.sha256}")
        st.dataframe(
            cells[["period", "label", "column", "token", "unit", "pdf_page"]].rename(
                columns={
                    "period": "年度",
                    "label": "指标",
                    "column": "列",
                    "token": "原值",
                    "unit": "单位",
                    "pdf_page": "PDF 页码",
                }
            ),
            hide_index=True,
            width="stretch",
        )
    with inspect:
        st.markdown(f"**{year} 年 · {topic}**")
        downloads(result, f"cmb_{year}_{topic}")
        st.write("同比取同一份报告的本期与上期数。第一年的上期只用于比较，未另行抓取该年年报。")
        st.caption("因数据缺失、表式变化或比较期重述导致构建失败时，页面保留上次通过校验的快照。")
        cols = st.columns(4)
        for col, stem, label in zip(
            cols,
            ["panel", "evidence", "checks", "manifest"],
            ["清洗数据", "取数明细", "校验记录", "来源清单"],
        ):
            col.download_button(
                label,
                (folder / f"{stem}.csv").read_bytes(),
                f"cmb_{stem}.csv",
                "text/csv",
                width="stretch",
            )
        st.dataframe(
            checks.rename(
                columns={
                    "report_year": "年报",
                    "check": "核验项",
                    "calculated": "复算值",
                    "expected": "对照值",
                }
            ),
            hide_index=True,
            width="stretch",
        )
