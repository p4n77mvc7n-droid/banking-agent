"""Combine comparable columns of one verified disclosure with dated policy events."""

import csv
import json
from datetime import date
from decimal import Decimal
from pathlib import Path

from data.clean import RATIOS, F, pct

from .schemas import AgentOutput, Analysis, Fact, Source

TOPICS = {
    "经营概览": ("nim", "nii", "revenue", "parent_profit"),
    "净息差": ("nim", "earning_assets", "nii", "nii_change"),
    "盈利能力": ("parent_profit", "profit", "weighted_roe", "roaa"),
    "成本效率": ("cost_income", "admin", "revenue", "pretax"),
    "资产质量": ("npl", "coverage", "credit", "profit"),
    "收入结构": ("revenue", "nii", "fees", "other"),
    "政策对照": ("nim", "rate", "earning_assets", "nii"),
}
LABELS = {
    **F,
    "parent_profit": "归母净利润",
    "weighted_roe": "加权 ROE",
    "roaa": "ROAA",
    "rate": "利率影响",
    "volume": "规模影响",
    "nii_change": "净利息收入增量",
    "fees": "净手续费及佣金",
}
POLICIES = Path(__file__).resolve().parents[1] / "data/data catch/policies.json"
LIMIT = "各年度同比均依据同一份招商银行 A 股集团年报的两期数据，程序已核验，原始字段待人工复核。"


def policies(year):
    return [
        p
        for p in json.loads(POLICIES.read_text(encoding="utf8"))
        if date.fromisoformat(p["date"]).year == year
    ]


def evidence(folder):
    with (folder / "evidence.csv").open(encoding="utf-8-sig") as f:
        return {(int(r["report_year"]), int(r["period"]), r["field"]): r for r in csv.DictReader(f)}


def value(rows, year, key, mode="value"):
    now = Decimal(rows[year, year, key]["value"])
    if mode == "value":
        return f"{now:.2f}%" if key in RATIOS else f"{now / 100:.2f} 亿元"
    base = Decimal(rows[year, year - 1, key]["value"])
    delta = now - base
    if key in RATIOS:
        if key in ("nim", "npl"):
            return f"{delta * 100:+.0f} 基点"
        return f"{delta:+.2f} 个百分点"
    if mode == "growth":
        return f"{pct(delta, base):+.2f}%"
    return f"{delta / 100:+.2f} 亿元"


def add_fact(out, rows, year, key, mode="value"):
    row = rows[year, year, key]
    suffix = {"value": "", "growth": "同比增幅", "delta": "同比增量"}[mode]
    if mode != "value" and key in RATIOS:
        suffix = "同比变动"
    fact = Fact(
        statement=f"招商银行 {year} 年 {F[key]}{suffix}",
        value=value(rows, year, key, mode),
        source=row["url"],
        page=int(row["pdf_page"]),
    )
    out.facts.append(fact)
    source = Source(name=fact.source, year=year, kind="annual_report", page=fact.page)
    if source not in out.sources:
        out.sources.append(source)
    return fact.value


def report(folder, year, topic, rows=None):
    if rows is None:
        rows = evidence(folder)
    out = AgentOutput(query=f"招商银行 {year} 年{topic}", task_type=topic, limitations=[LIMIT])

    def take(key, mode="value"):
        return add_fact(out, rows, year, key, mode)

    current = {k: take(k) for k in TOPICS[topic]}
    if topic == "经营概览":
        summary = f"营收同比 {take('revenue', 'growth')}，归母净利润同比 {take('parent_profit', 'growth')}。净息差变动 {take('nim', 'delta')}，净利息收入同比 {take('nii', 'growth')}。"
    elif topic == "净息差":
        summary = f"净利息收入同比 {take('nii', 'growth')}，生息资产平均余额同比 {take('earning_assets', 'growth')}。净息差按净利息收入除以生息资产平均余额复算，本年变动 {take('nim', 'delta')}。规模影响 {take('volume')}，利率影响 {take('rate')}。"
    elif topic == "盈利能力":
        summary = f"归母净利润同比 {take('parent_profit', 'growth')}，加权 ROE 变动 {take('weighted_roe', 'delta')}。前者反映归母利润规模，后者衡量普通股股东权益回报。"
    elif topic == "成本效率":
        summary = f"营业收入同比 {take('revenue', 'growth')}，成本收入比变动 {take('cost_income', 'delta')}。业务及管理费按利润表列示为负数，计算成本收入比时取相反数。"
    elif topic == "资产质量":
        summary = f"不良贷款率变动 {take('npl', 'delta')}，拨备覆盖率变动 {take('coverage', 'delta')}。信用减值损失按利润表符号列示。本页未单独提取贷款减值，无法据此判断贷款损失规模。"
    elif topic == "收入结构":
        summary = f"净利息收入变动 {take('nii', 'delta')}，净手续费及佣金收入变动 {take('fees', 'delta')}，其他净收入变动 {take('other', 'delta')}。合计营收变动 {take('revenue', 'delta')}。"
    else:
        events = policies(year)
        summary = (
            " ".join(p["date"] + " " + p["title"] + "。" + p["detail"] for p in events)
            or "该年尚未收录政策。"
        )
        observation = f"同期净息差变动 {take('nim', 'delta')}。年报披露的利率影响为 {current['rate']}，无法从年度汇总数识别单项政策的贡献。"
        summary += " " + observation
        out.analysis.append(
            Analysis(statement=observation, evidence=[folder.name], confidence="high")
        )
        for p in events:
            out.sources.append(Source(kind="other", name=p["url"], year=year))
        if events:
            out.analysis.append(
                Analysis(
                    statement="贷款重定价可能改变资产收益率。存款成本、资产结构和合同重定价时间也会影响净息差。",
                    evidence=[p["date"] for p in events],
                )
            )
    out.summary = summary
    out.trace = [{"step": "verified_snapshot", "version": folder.name}]
    return out
