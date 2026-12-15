"""招商银行 A 股年报适配器。金额保持人民币百万元，百分数保持百分点数值。"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pdfplumber

BANK = "招商银行"
AMOUNT = "人民币百万元"
F = {
    "revenue": "营业收入", "profit": "净利润", "parent_profit": "归属于本行股东的净利润",
    "roaa": "归属于本行股东的平均总资产收益率",
    "weighted_roe": "归属于本行普通股股东的加权平均净资产收益率",
    "nim": "净利息收益率", "cost_income": "成本收入比", "npl": "不良贷款率", "coverage": "拨备覆盖率",
    "nii": "净利息收入", "fees": "净手续费及佣金收入", "other": "其他净收入",
    "admin": "业务及管理费", "surtax": "税金及附加", "credit": "信用减值损失",
    "impairment": "其他资产减值损失", "business_cost": "其他业务成本", "nonop": "营业外收支净额",
    "pretax": "利润总额", "tax": "所得税费用", "earning_assets": "生息资产平均余额",
    "volume": "净利息收入变动（规模）", "rate": "净利息收入变动（利率）", "nii_change": "净利息收入变动（净值）",
}
RATIOS = {"roaa", "weighted_roe", "nim", "cost_income", "npl", "coverage"}
BRIDGE = ("volume", "rate", "nii_change")
COSTS = ("admin", "surtax", "credit", "impairment", "business_cost", "nonop")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def compact(s):
    return "".join(unicodedata.normalize("NFKC", s).split())


def number(raw, ratio=False):
    require(not re.search(r"\d\s+\d", raw), "疑似两列合并")
    value = compact(raw).replace("−", "-")
    if value.startswith("(") and value.endswith(")"):
        value = "-" + value[1:-1]
    pattern = r"-?\d+\.\d{2}" if ratio else r"-?(?:\d{1,3}(?:,\d{3})+|\d+)"
    require(re.fullmatch(pattern, value), f"缺失或数值格式异常 {raw!r}")
    return Decimal(value.replace(",", ""))


def unique(items, label):
    require(len(items) == 1, f"{label} 匹配数 {len(items)}，请检查版式")
    return items[0]


def row(lines, label, count):
    matches = []
    pattern = r"\s*".join(map(re.escape, label))
    for line in lines:
        match = re.fullmatch(pattern + r"(?:\(\d+\))?\s+(.+)", unicodedata.normalize("NFKC", line))
        if match:
            cells = match[1].split()
            require(len(cells) == count, f"列数变化 {line}")
            matches.append((line, cells))
    return unique(matches, label)


def extract(pages, report):
    y = report["year"]
    values = {y: {}, y-1: {}}
    evidence = []
    headers = f"{y}年{y-1}年"

    def locate(anchor, *expected):
        legacy = y == 2022 and anchor.startswith(("2.1", "2.2"))
        if legacy:
            anchor = anchor.replace("本集团", "")
        scope = "第二章会计数据和财务指标摘要" if legacy else "本集团"
        p, text = unique([(p, t) for p, t in pages.items() if anchor in compact(t)], anchor)
        for part in ("招商银行股份有限公司", f"{y}年度报告(A股)", scope, *expected):
            require(part in compact(text), f"PDF {p} 页身份、单位或表头不符，缺少 {part}")
        return p, text.splitlines()

    def save(key, period, p, table, line, token, column):
        value = number(token, key in RATIOS)
        require(key not in values[period], f"重复字段 {key}")
        values[period][key] = value
        evidence.append(dict(report_year=y, period=period, field=key, label=F[key],
                             value=str(value), unit="%" if key in RATIOS else AMOUNT,
                             column=column, scope="集团合并", table=table, pdf_page=p,
                             original_line=line, token=token, url=report["url"] + f"#page={p}",
                             sha256=report["sha256"], review="待人工复核", is_demo=False))

    def pair(keys, p, lines, table, width):
        for key in keys:
            line, cells = row(lines, F[key], width)
            if width == 3:
                require(number(cells[0])-number(cells[1]) == number(cells[2]), f"{key} 变动额不符")
            for i in (0, 1):
                save(key, y-i, p, table, line, cells[i], str(y-i))

    p, lines = locate("2.1本集团主要会计数据和财务指标", AMOUNT, headers+"增减(%)", "财务比率(%)")
    pair(["revenue", "profit", "parent_profit", "roaa", "weighted_roe"], p, lines, "2.1 主要会计数据和财务指标", 4)
    p, lines = locate("2.2本集团补充财务比率", "财务比率(%)"+headers, "资产质量指标(%)", "12月31日")
    pair(["nim", "cost_income", "npl", "coverage"], p, lines, "2.2 补充财务比率", 4)

    p, lines = locate("3.2.1财务业绩摘要", f"({AMOUNT})"+headers)
    width = 3 if headers+"变动额" in compact("".join(lines)) else 2
    pair(["nii", "fees", "other", *COSTS, "pretax", "tax"], p, lines, "3.2.1 财务业绩摘要", width)
    for key in ("profit", "parent_profit"):
        _, cells = row(lines, F[key], width)
        for i in (0, 1):
            require(values[y-i][key] == number(cells[i]), f"{y-i} {key} 跨表不符")

    p, lines = locate("3.2.5净利息收入", headers, AMOUNT, "平均余额利息收入收益率%")
    line, cells = row(lines[lines.index("生息资产")+1:lines.index("计息负债")], "合计", 6)
    for i in (0, 1):
        save("earning_assets", y-i, p, "3.2.5 生息资产合计", line, cells[i*3], f"{y-i} 平均余额")

    p, lines = locate("规模变化和利率变化", f"{y}年对比{y-1}年", f"({AMOUNT})规模利率增(减)净值")
    line, cells = row(lines, "净利息收入变动", 3)
    for key, token, col in zip(BRIDGE, cells, ("规模", "利率", "增减净值"), strict=True):
        save(key, y, p, "3.2.5 规模与利率分解", line, token, col)
    return values, evidence


def parse_pdf(path: Path, report):
    import pypdfium2 as pdfium
    with pdfplumber.open(path) as doc:
        require(len(doc.pages) > 100, "疑似年报摘要")
        pages = {i+1: doc.pages[i].extract_text() for i in range(9, 26)}
        try:
            return extract(pages, report)
        except ValueError as first_error:
            # 不拼接不同解析器的单元格。对整份报告改用 PDFium，仍需通过全部校验。
            with pdfium.PdfDocument(path) as alt:
                text = {i+1: alt[i].get_textpage().get_text_bounded() for i in range(5,min(40,len(alt)))}
            try:
                return extract(text, report)
            except ValueError as exc:
                raise ValueError(f"{path.name} 两套解析均未通过。{first_error} / {exc}") from exc


def pct(a, b):
    require(b > 0, "基期或分母非正，需复核")
    return (a * 100 / b).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def reconcile(year, data, previous):
    now, base = data[year], data[year-1]
    checks = []

    def check(label, a, b):
        require(a == b, f"{year} {label} 核验不符 {a} / {b}")
        checks.append(dict(report_year=year, check=label, calculated=str(a), expected=str(b)))

    for period, r in data.items():
        check(f"{period} 营业收入", r["nii"] + r["fees"] + r["other"], r["revenue"])
        check(f"{period} 利润总额", r["revenue"] + sum(r[k] for k in COSTS), r["pretax"])
        check(f"{period} 集团净利润", r["pretax"] + r["tax"], r["profit"])
        check(f"{period} 成本收入比", pct(-r["admin"], r["revenue"]), r["cost_income"])
        check(f"{period} 净利息收益率", pct(r["nii"], r["earning_assets"]), r["nim"])
    check("规模与利率", now["volume"] + now["rate"], now["nii_change"])
    check("净利息收入同比增量", now["nii"]-base["nii"], now["nii_change"])
    if previous is not None:
        for k, value in base.items():
            check(f"上年比较列 {F[k]}", value, previous[k])
    return checks
