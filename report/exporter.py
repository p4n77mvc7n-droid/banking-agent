"""报告导出模块。

支持 PDF 与 Excel，内容含：任务说明、数据范围、核心指标、分析结论、
证据来源、局限性与计算口径。图表标题与单位明确，仅接受已核验真实数据。
"""

from __future__ import annotations

from pathlib import Path

from agent.schemas import AgentOutput

try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
except ImportError:  # pragma: no cover
    Workbook = None


def _ensure_dir(path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def export_excel(out: AgentOutput, path: str | Path = "reports/output/analysis.xlsx") -> Path:
    """导出 Excel 报告：概览、事实、分析、来源、口径。"""
    if Workbook is None:
        raise RuntimeError("缺少 openpyxl，请先 pip install openpyxl")
    if not out.facts or any(f.is_demo for f in [*out.facts, *out.sources]):
        raise ValueError("仅允许导出有真实证据的报告")
    path = _ensure_dir(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "分析概览"
    ws.append(["Banking Agent · 银行年度经营分析"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append(["任务类型", out.task_type])
    ws.append(["用户问题", out.query])
    ws.append(["生成耗时(ms)", out.elapsed_ms])
    ws.append(["结论摘要", out.summary])
    ws.append(["数据性质", "招商银行 A 股年报，集团合并口径"])
    ws["B3"].data_type = "s"
    ws.append([])

    ws2 = wb.create_sheet("可核验事实")
    ws2.append(["事实陈述", "数值/原文", "来源", "页码"])
    for f in out.facts:
        ws2.append([f.statement, f.value, f.source, f.page if f.page is not None else ""])
    _style_header(ws2)

    ws3 = wb.create_sheet("分析")
    ws3.append(["解释/推论", "置信度", "依据"])
    for a in out.analysis:
        ws3.append([a.statement, a.confidence, ", ".join(a.evidence)])
    _style_header(ws3)

    ws4 = wb.create_sheet("来源")
    ws4.append(["来源名称", "类别", "年度", "页码"])
    for s in out.sources:
        ws4.append([s.name, s.kind, s.year or "", s.page or ""])
    _style_header(ws4)

    ws5 = wb.create_sheet("局限与口径")
    ws5.append(["局限性说明"])
    for lim in out.limitations:
        ws5.append([lim])
    ws5.append([])
    ws5.append(["集团合并口径，净利息收益率采用披露值。"])
    ws5.append(["按 PDF 封面起算物理页码。"])
    _style_header(ws5)

    for w in (ws, ws2, ws3, ws4, ws5):
        w.column_dimensions["A"].width = 55
        w.column_dimensions["B"].width = 22
        w.column_dimensions["C"].width = 22
    wb.save(path)
    return path


def _style_header(ws):
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")


def _register_chinese_font(pdfmetrics):
    """注册中文字体，返回 (常规字体名, 粗体名)。失败时用内置 STSong-Light。"""
    candidates = [
        ("C:/Windows/Fonts/simhei.ttf", "SimHei"),
        ("C:/Windows/Fonts/msyh.ttc", "MSYaHei"),
        ("C:/Windows/Fonts/simsun.ttc", "SimSun"),
    ]
    for fp, name in candidates:
        if Path(fp).exists():
            try:
                pdfmetrics.registerFont(__import__("reportlab").pdfbase.ttfonts.TTFont(name, fp))
                return name, name
            except Exception:  # noqa: BLE001
                continue
    try:
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
        return "STSong-Light", "STSong-Light"
    except Exception:  # noqa: BLE001
        return "Helvetica", "Helvetica"


def export_pdf(out: AgentOutput, path: str | Path = "reports/output/analysis.pdf") -> Path:
    """导出 PDF 报告（含中文），文本自动换行。"""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.pdfbase import pdfmetrics
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    if not out.facts or any(f.is_demo for f in [*out.facts, *out.sources]):
        raise ValueError("仅允许导出有真实证据的报告")
    path = _ensure_dir(path)
    cn_font, cn_bold = _register_chinese_font(pdfmetrics)
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Heading1"], fontName=cn_bold, fontSize=16, spaceAfter=8)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], fontName=cn_bold, fontSize=12, spaceBefore=10, spaceAfter=5)
    body = ParagraphStyle("body", parent=styles["Normal"], fontName=cn_font, fontSize=9, leading=13)
    small = ParagraphStyle("small", parent=styles["Normal"], fontName=cn_font, fontSize=8, leading=11, textColor=colors.grey)

    doc = SimpleDocTemplate(str(path), pagesize=A4, topMargin=15 * mm, bottomMargin=15 * mm)
    story = []
    story.append(Paragraph("Banking Agent · 银行年度经营分析", h1))
    story.append(Paragraph(f"任务类型：{out.task_type} ｜ 耗时：{out.elapsed_ms} ms", small))
    story.append(Paragraph(f"用户问题：{_esc(out.query)}", body))
    story.append(Spacer(1, 6))
    story.append(Paragraph("一、分析结论", h2))
    story.append(Paragraph(_esc(out.summary), body))

    story.append(Paragraph("二、可核验事实", h2))
    fact_data = [["事实", "数值/原文", "来源", "页码"]]
    for f in out.facts:
        fact_data.append([
            Paragraph(_esc(f.statement), small), Paragraph(_esc(f.value), small),
            Paragraph(_esc(f.source), small), str(f.page) if f.page is not None else "—",
        ])
    if len(fact_data) > 1:
        t = Table(fact_data, colWidths=[230, 100, 110, 30])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTNAME", (0, 0), (-1, 0), cn_bold),
        ]))
        story.append(t)

    if out.analysis:
        story.append(Paragraph("三、分析与解释", h2))
    else:
        story.append(Paragraph("三、计算依据", h2))
        story.append(Paragraph("金额以人民币亿元列示。同比采用年报同表比较期，变动额为本期减上期。",body))
    for a in out.analysis:
        story.append(Paragraph(f"• {_esc(a.statement)}（置信度：{a.confidence}）", body))

    story.append(Paragraph("四、局限性", h2))
    for lim in out.limitations:
        story.append(Paragraph(f"• {_esc(lim)}", body))

    story.append(Paragraph("五、来源", h2))
    for s in out.sources:
        story.append(Paragraph(f"• {_esc(s.name)}（{s.kind}）", small))

    story.append(Paragraph("六、数据口径", h2))
    story.append(Paragraph("集团合并口径，净利息收益率采用披露值，页码从 PDF 封面起算。", small))

    doc.build(story)
    return path


def _esc(text: str) -> str:
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
