"""Research controls shared by the annual report views."""

import re
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
import plotly.graph_objects as go
import streamlit as st
from data.clean import RATIOS

from agent import model
from agent.graph import run_agent
from agent.research import LABELS, policies
from report.exporter import export_excel, export_pdf

LOCAL = "仅本地计算"
TRENDS = {
    "净息差": ("nim", "earning_assets"),
    "盈利能力": ("weighted_roe", "parent_profit"),
    "资产质量": ("npl", "coverage"),
    "成本效率": ("cost_income", "admin"),
    "收入结构": ("fees", "other"),
}


def draw_trends(topic, year, evidence):
    with st.container(key="bridges"):
        for col, key in zip(st.columns(2, gap="small"), TRENDS[topic]):
            rows = evidence[(evidence.field == key) & (evidence.report_year <= year)]
            rows = rows.sort_values(["period", "report_year"]).drop_duplicates("period")
            unit = "%" if key in RATIOS else "亿元"
            values = rows.value.astype(float) / (1 if key in RATIOS else 100)
            x = rows.period.astype(str).tolist()
            y = values.tolist()
            gap = max(max(y) - min(y), 0.01)
            fig = go.Figure(
                go.Scatter(
                    x=x,
                    y=y,
                    mode="lines+markers+text",
                    text=[f"{v:,.2f}" for v in y],
                    textposition="top center",
                    textfont=dict(color="#F4F1EA", size=13),
                    marker=dict(size=8),
                    line=dict(width=2.5, color="#E5C183"),
                    hovertemplate="%{x} 年　%{text} " + unit + "<extra></extra>",
                )
            )
            fig.update_layout(
                height=206,
                margin=dict(t=6, l=6, r=6, b=4),
                font=dict(color="#B7B6B3", size=12),
                paper_bgcolor="#191A1D",
                plot_bgcolor="#191A1D",
                showlegend=False,
            )
            fig.update_xaxes(type="category", range=[-0.35, len(x) - 0.65], showgrid=False)
            fig.update_yaxes(
                range=[min(y) - gap * 0.26, max(y) + gap * 0.44],
                gridcolor="#323336",
                showticklabels=False,
                zeroline=False,
                nticks=5,
            )
            with col.container(key="trend_" + key, gap="small"):
                st.subheader(LABELS[key], icon=":material/show_chart:")
                st.caption(f"{x[0]} — {x[-1]} 年　·　{unit}")
                st.plotly_chart(
                    fig,
                    theme=None,
                    config={"displayModeBar": False},
                    alt="，".join(f"{a} 年 {b:.2f} {unit}" for a, b in zip(x, y)),
                )
                st.caption("　".join(f"[{r.period} 年]({r.url})" for r in rows.itertuples()))
    st.caption("趋势起点来自首份年报的上期比较列。点击年份可查看对应 PDF 页。")


def show_policy(year, result):
    with st.container(key="timeline", gap="small"):
        st.subheader("利率政策与市场报价", icon=":material/calendar_month:")
        events = policies(year)
        for event in events:
            st.markdown(f"**{event['date']}**　{event['title']}　[查看来源]({event['url']})")
            st.caption(f"{event['issuer']}　·　{event['detail']}")
        if not events:
            st.caption("本年度暂未收录政策事件。")
        st.divider()
        st.markdown("**年报观察**　" + result.analysis[0].statement)
        for a in result.analysis[1:]:
            st.write("可能的传导路径　" + a.statement)
        st.caption("选取与利率相关的公开事件，未覆盖全年所有政策。")


def model_panel(result, year, topic, version):
    provider = st.session_state["provider"]
    if provider == LOCAL:
        st.session_state.pop("generated", None)
        return
    url, default, variable = model.PROVIDERS[provider]
    st.subheader("AI 专题解读", icon=":material/auto_awesome:")
    st.caption(
        f"仅在生成时向 {url.split('/')[2]} 发送本年专题的公开数据和摘要。云端调用可能产生费用。"
    )
    origin = "本机服务"
    if variable:
        origin = st.selectbox("密钥来源", ["个人 API Key", "服务端配置"], key="origin_" + provider)
    with st.form("generate_" + provider + origin, enter_to_submit=False):
        name = st.text_input(
            "模型名称",
            value=default,
            key="model_" + provider + "_" + origin,
            disabled=origin == "服务端配置",
        )
        key = ""
        if origin == "个人 API Key":
            key = st.text_input(
                "个人 API Key",
                type="password",
                key="key_" + provider,
                help="密钥经当前 Streamlit 服务转发至所选供应商，仅保留在当前会话。切换到仅本地计算可清除。",
            )
        elif variable:
            st.caption(f"由运行应用的主机提供 {variable}，页面不显示密钥。")
        clicked = st.form_submit_button("生成本页解读", key="generate", type="primary")
    context = (year, topic, version, provider, origin, name)
    if clicked:
        st.session_state.pop("generated", None)
        try:
            if origin == "服务端配置":
                key = model.server_key(provider)
            if variable and not key.strip():
                st.warning("请提供 API Key 或检查服务端配置。已保留本地分析。")
            else:
                with st.spinner("正在核对模型引用…"):
                    text = model.explain(result, provider, key, name)
                st.session_state["generated"] = (context, text)
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError, OSError):
            st.warning(
                "连接失败或模型输出未通过引用检查。请核对模型、密钥和服务状态。本地结果仍可使用。"
            )
    cached = st.session_state.get("generated")
    if cached and cached[0] == context:
        st.text(cached[1])
        st.caption("AI 生成，仅供研究。数值和页码由程序填入，文字解读请对照年报复核。")
    else:
        st.session_state.pop("generated", None)


def downloads(result, prefix):
    with TemporaryDirectory() as tmp:
        with st.container(horizontal=True, gap="small"):
            for ext, func, label in [
                ("xlsx", export_excel, "Excel 报告"),
                ("pdf", export_pdf, "PDF 报告"),
            ]:
                st.download_button(
                    label,
                    func(result, Path(tmp) / ("analysis." + ext)).read_bytes(),
                    prefix + "." + ext,
                    icon=":material/download:",
                    on_click="ignore",
                )
            st.download_button(
                "JSON 结果",
                result.model_dump_json(indent=2),
                prefix + ".json",
                icon=":material/download:",
                on_click="ignore",
            )


def questions(folder, year):
    st.subheader("年报指标问答", icon=":material/forum:")
    with st.container(key="search", horizontal=True, vertical_alignment="bottom", wrap=False):
        question = st.text_input(
            "查询招商银行已披露的指标",
            placeholder="例如，营业收入同比、降息对净息差有什么影响",
            icon=":material/search:",
            key="question",
        )
        submitted = st.button("查询", type="primary")
    q = question.strip()
    if not q:
        if submitted:
            st.caption("请输入指标名称或分析问题。")
        return
    query = q if re.search(r"(?:19|20)\d{2}", q) else f"{year}年{q}"
    answer = run_agent(query, snapshot=folder)
    st.write(answer.summary)
    for a in answer.analysis:
        if a.statement not in answer.summary:
            st.caption(a.statement)
    if answer.facts:
        source_links(answer)
        downloads(answer, "cmb_answer")


def source_links(result):
    links = dict.fromkeys(
        f"[{s.year} 年报 · 第 {s.page} 页]({s.name})" if s.page else f"[政策来源]({s.name})"
        for s in result.sources
    )
    st.caption("依据　" + "　".join(links))
