import io
import os
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from app.models import Recording
from app.services.evidence import fmt_ts

_FONT_CANDIDATES = [
    os.environ.get("PDF_FONT_PATH", ""),
    "/usr/share/fonts/truetype/noto/NotoSansMalayalam-Regular.ttf",
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
]


def _font() -> str:
    for p in _FONT_CANDIDATES:
        if p and Path(p).exists():
            try:
                pdfmetrics.registerFont(TTFont("ReportUnicode", p))
                return "ReportUnicode"
            except Exception:
                continue
    return "Helvetica"


def _safe(text: str, font: str) -> str:
    """Helvetica cannot render Malayalam; replace unsupported glyphs rather than crash."""
    t = escape(text or "")
    return t if font != "Helvetica" else t.encode("latin-1", "replace").decode("latin-1")


def _score(c) -> str:
    s = c.human_score if c.human_score is not None else c.score
    return "Not Assessable" if s is None else f"{s:g} / 5"


def build_pdf(rec: Recording) -> bytes:
    ev, itv = rec.evaluation, rec.interview
    font = _font()
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontName=font, fontSize=9, leading=12)
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=18)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=12, spaceBefore=10)
    P = lambda t, st=body: Paragraph(_safe(t, font), st)  # noqa: E731
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="Interviewer Evaluation Report")
    el = [Paragraph("Interviewer Evaluation Report", h1)]

    info = [["Reviewer", itv.reviewer.full_name, "Reviewer ID", itv.reviewer.reviewer_code],
            ["Interview ID", itv.interview_code, "Job role", itv.job_role],
            ["Candidate ref", itv.candidate_ref, "Date", str(itv.interview_date or "")],
            ["Language", rec.language_detected or itv.language, "Model", ev.model]]
    t = Table([[P(str(c)) for c in row] for row in info], colWidths=[28 * mm, 55 * mm, 28 * mm, 55 * mm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                           ("BACKGROUND", (0, 0), (0, -1), colors.whitesmoke),
                           ("BACKGROUND", (2, 0), (2, -1), colors.whitesmoke)]))
    el += [t, Spacer(1, 8)]

    final = ev.final_normalized_score
    el.append(Paragraph("Overall Score", h2))
    el.append(P(f"{final:g} / 100" if final is not None else "Not assessable"))
    el.append(P(f"Rubric coverage: {int(ev.coverage * 100)}%. Score is normalized over assessable categories. "
                f"Review status: {ev.review_status}."))
    if ev.needs_human_review:
        el.append(P("Human review required: " + "; ".join(ev.review_reasons)))
    el.append(Paragraph("Summary", h2))
    el.append(P(ev.summary))

    rows = [[P("Category"), P("Score"), P("Max"), P("Weighted"), P("Confidence")]]
    for c in ev.categories:
        s = c.human_score if c.human_score is not None else c.score
        w = None if s is None else round(s / 5 * c.max_score, 2)
        rows.append([P(c.name), P(_score(c)), P(str(c.max_score)), P("-" if w is None else f"{w:g}"), P(c.confidence)])
    el.append(Paragraph("Category Scores", h2))
    t = Table(rows, colWidths=[70 * mm, 30 * mm, 18 * mm, 25 * mm, 25 * mm], repeatRows=1)
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, colors.lightgrey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef9"))]))
    el.append(t)

    for c in ev.categories:
        el.append(Paragraph(f"{c.name} - {_score(c)}", h2))
        el.append(P(c.explanation))
        if c.human_score is not None:
            el.append(P(f"Human override: {c.human_score:g}/5. Reason: {c.override_reason}"))
        for e in c.evidence:
            el.append(P(f"[{fmt_ts(e.timestamp_sec)}] \"{e.quote}\" - {e.note}"))
        if c.strengths:
            el.append(P("Strengths: " + "; ".join(map(str, c.strengths))))
        if c.improvements:
            el.append(P("Improve: " + "; ".join(map(str, c.improvements))))
    el.append(Paragraph("Overall Strengths", h2))
    el += [P("- " + str(s)) for s in ev.strengths]
    el.append(Paragraph("Improvement Recommendations", h2))
    el += [P("- " + str(s)) for s in ev.improvements]
    if ev.human_notes:
        el.append(Paragraph("Reviewer Notes (management)", h2))
        el.append(P(ev.human_notes))
    doc.build(el)
    return buf.getvalue()


def _sheet(ws, headers, rows):
    ws.append(headers)
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="2F4A8A")
    for r in rows:
        ws.append(r)
    for i, h in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(14, min(60, len(h) + 6))
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"


def build_excel(recs: list[Recording]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Reviewer Summary"
    by_rev: dict[int, list[Recording]] = {}
    for r in recs:
        by_rev.setdefault(r.interview.reviewer_id, []).append(r)
    summ = []
    for rs in by_rev.values():
        scores = [r.evaluation.final_normalized_score for r in rs if r.evaluation and r.evaluation.final_normalized_score is not None]
        rv = rs[0].interview.reviewer
        summ.append([rv.reviewer_code, rv.full_name, rv.department, len(rs), len(scores),
                     round(sum(scores) / len(scores), 1) if scores else None,
                     max(scores) if scores else None, min(scores) if scores else None])
    _sheet(ws, ["Reviewer ID", "Name", "Department", "Interviews", "Evaluated", "Avg score", "Highest", "Lowest"], summ)

    _sheet(wb.create_sheet("Interview Scores"),
           ["Interview ID", "Reviewer", "Candidate ref", "Job role", "Date", "Overall (normalized /100)",
            "Raw score", "Coverage %", "Human review", "Review status"],
           [[r.interview.interview_code, r.interview.reviewer.full_name, r.interview.candidate_ref, r.interview.job_role,
             str(r.interview.interview_date or ""), r.evaluation.final_normalized_score if r.evaluation else None,
             r.evaluation.final_raw_score if r.evaluation else None,
             int(r.evaluation.coverage * 100) if r.evaluation else None,
             "Required" if r.evaluation and r.evaluation.needs_human_review else "No",
             r.evaluation.review_status if r.evaluation else None] for r in recs])

    cat_rows, ev_rows = [], []
    for r in recs:
        if not r.evaluation:
            continue
        for c in r.evaluation.categories:
            s = c.human_score if c.human_score is not None else c.score
            cat_rows.append([r.interview.interview_code, c.name, c.max_score,
                             "Not Assessable" if s is None else s,
                             None if s is None else round(s / 5 * c.max_score, 2), c.confidence, c.explanation,
                             "; ".join(map(str, c.strengths)), "; ".join(map(str, c.improvements))])
            for e in c.evidence:
                ev_rows.append([r.interview.interview_code, c.name, fmt_ts(e.timestamp_sec), e.quote, e.note])
    _sheet(wb.create_sheet("Category Scores"),
           ["Interview ID", "Category", "Max", "Score (0-5)", "Weighted", "Confidence", "Explanation",
            "Strengths", "Improvements"], cat_rows)
    _sheet(wb.create_sheet("Evidence"), ["Interview ID", "Category", "Timestamp", "Quote", "Note"], ev_rows)
    _sheet(wb.create_sheet("Processing Status"), ["Interview ID", "Status", "Message", "Updated"],
           [[r.interview.interview_code, r.status, r.status_message or "", str(r.updated_at)] for r in recs])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
