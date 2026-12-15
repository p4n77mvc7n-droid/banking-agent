"""仅对已验证快照执行字段问答，无网络或模型回退。"""

from __future__ import annotations

import re
import time
from pathlib import Path
from typing import TypedDict

from data.clean import RATIOS, F
from data.pipeline import resolve
from langgraph.graph import END, START, StateGraph

from .research import LIMIT, TOPICS, add_fact, evidence, report
from .schemas import AgentOutput, Analysis

ALIASES = {
    **{v: k for k, v in F.items()},
    "净息差": "nim",
    "营收": "revenue",
    "归母净利润": "parent_profit",
    "加权ROE": "weighted_roe",
    "ROE": "weighted_roe",
    "ROAA": "roaa",
    "手续费净收入": "fees",
    "净利息收入规模影响": "volume",
    "净利息收入利率影响": "rate",
}


class State(TypedDict, total=False):
    query: str
    snapshot: Path
    requested: list[str]
    years: list[int]
    mode: str
    topic: str
    result: AgentOutput


def plan(state):
    text = re.sub(r"\s+", "", state["query"]).upper().replace("600036", "")
    years = sorted(set(map(int, re.findall(r"(?:19|20)\d{2}", text))))
    if len(years) == 2 and re.search("到|至|—|-", text):
        years = list(range(years[0], years[-1] + 1))
    text = re.sub(r"招商银行股份有限公司|招商银行|招行|(?:19|20)\d{2}年?|请问|[。?？]", "", text)
    topic = ""
    if re.fullmatch(
        r"(?:当年)?(?:降息|政策变化|利率政策|政策|LPR)(?:对净息差)?(?:有何|有什么|的)?(?:影响|对照|分析)",
        text,
    ):
        topic = "政策对照"
    elif re.fullmatch(
        r"(?:为什么净息差下降|净息差(?:为何|为什么)?(?:变化|下降|上升|分析)(?:原因)?)", text
    ):
        topic = "净息差"
    elif text.removesuffix("分析") in TOPICS and text != "净息差":
        topic = text.removesuffix("分析")
    fields = []
    for label in sorted(ALIASES, key=len, reverse=True):
        if label in text:
            fields.append(ALIASES[label])
            text = text.replace(label, "")
    mode = "value"
    if re.search("增量|变动额|多少亿元|增加额|增减额", text):
        mode = "delta"
    elif re.search("同比|增长率|增速|涨幅", text):
        mode = "growth"
    elif re.search("变化|变动|增加|增长|下降", text):
        mode = "delta"
    text = re.sub(
        r"同比|增长率|增速|涨幅|增量|变动额|增减额|增加额|变化|变动|增加|增长|下降|亿元|是多少|多少|什么|查询|查看|分析|对比|比较|年度报告|年报|年|的|分别|和|与|及|到|至|趋势|为|是|[、，,：:—-]",
        "",
        text,
    )
    if text or ("亿元" in state["query"] and any(k in RATIOS for k in fields)):
        fields = []
    return {"years": years, "requested": list(dict.fromkeys(fields)), "mode": mode, "topic": topic}


def retrieve(state):
    topic, mode = state["topic"], state["mode"]
    out = AgentOutput(query=state["query"], task_type="metric_query", limitations=[LIMIT])
    out.trace = [
        {
            "step": "plan",
            "fields": state["requested"],
            "years": state["years"],
            "mode": mode,
            "topic": topic,
        }
    ]
    if not state["requested"] and not topic:
        out.summary = "暂不支持此问题。可尝试“营业收入同比”“净息差分析”或“降息对净息差有什么影响”。"
        return {"result": out}
    folder, warning = (state["snapshot"], "") if "snapshot" in state else resolve()
    if warning:
        out.limitations.append(warning)
    rows = evidence(folder)
    available = {y for y, _, _ in rows}
    years = state["years"] or [max(available)]
    if not set(years) <= available or (topic and len(years) != 1):
        out.summary = "请使用已收录的报告年度，专题解读每次选择一个年度。"
        return {"result": out}
    if topic:
        result = report(folder, years[0], topic, rows)
        result.query = state["query"]
        result.trace = out.trace + result.trace
        result.limitations = out.limitations
        return {"result": result}
    try:
        for year in years:
            for key in state["requested"]:
                add_fact(out, rows, year, key, mode)
    except (KeyError, ValueError):
        out.facts.clear()
        out.sources.clear()
        out.summary = "缺少可比列或基期非正，无法按所选口径计算。"
        return {"result": out}
    out.summary = "。".join(f"{f.statement}为 {f.value}" for f in out.facts) + "。"
    out.analysis = [
        Analysis(
            statement="金额由百万元换算为亿元。比率变化以基点或百分点表示，金额增幅采用同份报告的上期值为基期。",
            evidence=[folder.name],
            confidence="high",
        )
    ]
    out.trace.append({"step": "verified_snapshot", "version": folder.name})
    return {"result": out}


graph = StateGraph(State)
graph.add_node("plan", plan)
graph.add_node("retrieve", retrieve)
graph.add_edge(START, "plan")
graph.add_edge("plan", "retrieve")
graph.add_edge("retrieve", END)
workflow = graph.compile()


def run_agent(question: str, *, snapshot: Path | None = None):
    start = time.monotonic()
    state = State(query=question)
    if snapshot is not None:
        state["snapshot"] = snapshot
    out = workflow.invoke(state)["result"]
    out.elapsed_ms = round((time.monotonic() - start) * 1000)
    return out
