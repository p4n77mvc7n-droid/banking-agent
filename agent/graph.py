"""仅对已验证快照执行字段问答，无网络或模型回退。"""
from __future__ import annotations

import csv
import re
import time
from decimal import Decimal
from typing import TypedDict
from langgraph.graph import StateGraph, START, END

from data.clean import F, RATIOS
from data.pipeline import resolve
from .schemas import AgentOutput, Fact, Source, Analysis

ALIASES = {**{v:k for k,v in F.items()}, "净息差":"nim", "营收":"revenue",
           "归母净利润":"parent_profit", "加权ROE":"weighted_roe", "ROE":"weighted_roe",
           "ROAA":"roaa", "手续费净收入":"fees", "净利息收入规模影响":"volume",
           "净利息收入利率影响":"rate"}


class State(TypedDict, total=False):
    query: str
    requested: list[str]
    years: list[int]
    result: AgentOutput


def plan(state):
    text = re.sub(r"\s+", "", state["query"]).upper()
    years = sorted(set(map(int, re.findall(r"(?:19|20)\d{2}", text))))
    if len(years)==2 and re.search("到|至|—|-", text):
        years = list(range(years[0],years[-1]+1))
    fields = []
    for label in sorted(ALIASES, key=len, reverse=True):
        if label in text:
            fields.append(ALIASES[label])
            text = text.replace(label, "")
    text = re.sub(r"招商银行股份有限公司|招商银行|招行|600036|(?:19|20)\d{2}|请问|是多少|多少|什么|查询|查看|分析|对比|比较|年度报告|年报|年|的|分别|和|与|及|到|至|趋势|为|是|[、，,。?？：:—-]", "", text)
    if text or not fields:
        fields = []
    return {"years":years, "requested":list(dict.fromkeys(fields))}


def retrieve(state):
    out = AgentOutput(query=state["query"], task_type="metric_query")
    out.limitations = ["仅覆盖招商银行已收录的 A 股集团年报。字段经程序核验，待人工复核。"]
    out.trace = [{"step":"plan","fields":state["requested"],"years":state["years"]}]
    if not state["requested"]:
        out.summary = "暂不支持此问题。请输入招商银行、报告年度和披露指标，如“2025年净息差”。"
        return {"result":out}
    folder, warning = resolve()
    if warning:
        out.limitations.append(warning)
    with (folder/"evidence.csv").open(encoding="utf-8-sig") as f:
        rows = {(int(r["period"]),r["field"]):r for r in csv.DictReader(f)
                if r["period"] == r["report_year"]}
    years = state["years"] or [max(y for y,k in rows)]
    keys = [(y,k) for y in years for k in state["requested"]]
    if not all(pair in rows for pair in keys):
        out.summary = "不支持所选年份或字段，无法提供完整证据。"
        return {"result":out}
    for y, k in keys:
        r = rows[y,k]
        value = r["value"]+"%" if k in RATIOS else f"{Decimal(r['value'])/100:.2f} 亿元"
        page = int(r["pdf_page"])
        out.facts.append(Fact(statement=f"招商银行 {y} 年 {F[k]}", value=value, source=r["url"], page=page))
        out.sources.append(Source(name=r["url"], year=y, kind="annual_report", page=page))
    out.summary = "。".join(f"{f.statement}为 {f.value}" for f in out.facts)+"。"
    out.analysis = [Analysis(statement="金额按人民币百万元除以 100 换算为亿元，比率取披露值。",
                             evidence=[folder.name], confidence="high")]
    out.trace.append({"step":"verified_snapshot","version":folder.name})
    return {"result":out}


graph = StateGraph(State)
graph.add_node("plan", plan)
graph.add_node("retrieve", retrieve)
graph.add_edge(START, "plan")
graph.add_edge("plan", "retrieve")
graph.add_edge("retrieve", END)
workflow = graph.compile()


def run_agent(question: str):
    start = time.monotonic()
    out = workflow.invoke({"query":question})["result"]
    out.elapsed_ms = round((time.monotonic()-start)*1000)
    return out
