from io import BytesIO
from pathlib import Path
from typing import Optional
from xml.sax.saxutils import escape

from pydantic import BaseModel, Field
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, Polygon
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.analytics import GlobalFilterSpec
from app.models.forecasting import ForecastFrequency
from app.models.insights import InsightsRequest
from app.services.analytics.domain_kpis import compute_overview_analytics
from app.services.forecasting.forecaster import run_forecast
from app.services.insights.engine import generate_smart_insights
from app.services.profiling.service import build_table_profile

# Canonical Beige + Orange + Brown Brand Tokens (matching frontend globals.css & tokens.ts)
COLOR_BG = colors.HexColor("#F5EBDD")
COLOR_CARD = colors.HexColor("#FBF5EC")
COLOR_BORDER = colors.HexColor("#E6D5BD")
COLOR_ORANGE = colors.HexColor("#E8742A")
COLOR_ORANGE_DARK = colors.HexColor("#B94E0F")
COLOR_BROWN = colors.HexColor("#3B2A1E")
COLOR_MUTED = colors.HexColor("#7A6652")

FONTS_DIR = Path(__file__).resolve().parents[2] / "assets" / "fonts"
_FONTS_REGISTERED = False


def _ensure_fonts_registered() -> tuple[str, str, str]:
    """Register Poppins and Nunito Sans TTFs in ReportLab once; fallback safely if missing."""
    global _FONTS_REGISTERED
    heading_font = "Helvetica-Bold"
    body_font = "Helvetica"
    body_bold_font = "Helvetica-Bold"

    poppins_bold = FONTS_DIR / "Poppins-Bold.ttf"
    nunito_reg = FONTS_DIR / "NunitoSans-Regular.ttf"
    nunito_bold = FONTS_DIR / "NunitoSans-Bold.ttf"

    if not _FONTS_REGISTERED:
        try:
            if poppins_bold.exists():
                pdfmetrics.registerFont(TTFont("Poppins-Bold", str(poppins_bold)))
            if nunito_reg.exists():
                pdfmetrics.registerFont(TTFont("NunitoSans-Regular", str(nunito_reg)))
            if nunito_bold.exists():
                pdfmetrics.registerFont(TTFont("NunitoSans-Bold", str(nunito_bold)))
            _FONTS_REGISTERED = True
        except Exception:
            _FONTS_REGISTERED = False

    if "Poppins-Bold" in pdfmetrics.getRegisteredFontNames():
        heading_font = "Poppins-Bold"
    if "NunitoSans-Regular" in pdfmetrics.getRegisteredFontNames():
        body_font = "NunitoSans-Regular"
    if "NunitoSans-Bold" in pdfmetrics.getRegisteredFontNames():
        body_bold_font = "NunitoSans-Bold"

    return heading_font, body_font, body_bold_font


def _build_pdf_logo_mark(size: float = 34.0) -> Drawing:
    """Render the canonical datalens-icon.svg mark inside ReportLab using brand orange."""
    scale = size / 64.0
    d = Drawing(size, size)
    # Lens circle (cx=27, cy=64-27=37, r=18)
    d.add(
        Circle(
            27 * scale,
            (64 - 27) * scale,
            18 * scale,
            strokeColor=COLOR_ORANGE,
            strokeWidth=5.5 * scale,
            fillColor=None,
        )
    )
    # Handle
    d.add(
        Line(
            40.5 * scale,
            (64 - 40.5) * scale,
            54 * scale,
            (64 - 54) * scale,
            strokeColor=COLOR_ORANGE,
            strokeWidth=6.5 * scale,
            strokeLineCap=1,
        )
    )
    # 3 rising rounded bars inside lens (y converted from SVG top-left to ReportLab bottom-left)
    bars = [(18.0, 29.0, 4.4, 8.0), (24.8, 23.5, 4.4, 13.5), (31.6, 17.5, 4.4, 19.5)]
    for bx, by, bw, bh in bars:
        d.add(
            Rect(
                bx * scale,
                (64 - (by + bh)) * scale,
                bw * scale,
                bh * scale,
                rx=2.0 * scale,
                ry=2.0 * scale,
                fillColor=COLOR_ORANGE,
                strokeColor=None,
            )
        )
    # 4-point spark at top right
    pts = [
        52 * scale, (64 - 5) * scale,
        54 * scale, (64 - 10) * scale,
        59 * scale, (64 - 12) * scale,
        54 * scale, (64 - 14) * scale,
        52 * scale, (64 - 19) * scale,
        50 * scale, (64 - 14) * scale,
        45 * scale, (64 - 12) * scale,
        50 * scale, (64 - 10) * scale,
    ]
    d.add(Polygon(pts, fillColor=COLOR_ORANGE, strokeColor=None))
    return d


class ReportExportRequest(BaseModel):
    include_insights: bool = True
    include_forecast: bool = False
    forecast_frequency: ForecastFrequency = "M"
    forecast_horizon: int = Field(default=6, ge=1, le=24)
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)


def _safe_p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def _draw_page_backdrop(canvas_obj: object, _doc: object) -> None:
    """Paint warm beige background bar on every PDF page."""
    c = canvas_obj
    width, height = letter
    c.saveState()  # type: ignore[attr-defined]
    c.setFillColor(COLOR_CARD)  # type: ignore[attr-defined]
    c.rect(0, 0, width, height, stroke=0, fill=1)  # type: ignore[attr-defined]
    c.setFillColor(COLOR_BG)  # type: ignore[attr-defined]
    c.rect(0, height - 12, width, 12, stroke=0, fill=1)  # type: ignore[attr-defined]
    c.restoreState()  # type: ignore[attr-defined]


def build_executive_pdf(
    session_id: str,
    table_id: str,
    req: ReportExportRequest,
    *,
    overview_override_title: Optional[str] = None,
) -> tuple[bytes, str]:
    """Generate a warm beige & orange ReportLab PDF report with embedded website fonts."""
    profile = build_table_profile(session_id, table_id)
    overview = compute_overview_analytics(
        session_id,
        table_id,
        req.filters,
    )

    heading_font, body_font, body_bold_font = _ensure_fonts_registered()

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    base_styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DLTitle",
        parent=base_styles["Title"],
        fontName=heading_font,
        fontSize=20,
        leading=24,
        textColor=COLOR_BROWN,
        alignment=0,
    )
    subtitle_style = ParagraphStyle(
        "DLSubtitle",
        parent=base_styles["BodyText"],
        fontName=body_bold_font,
        fontSize=10,
        leading=14,
        textColor=COLOR_ORANGE_DARK,
    )
    h2_style = ParagraphStyle(
        "DLHeading2",
        parent=base_styles["Heading2"],
        fontName=heading_font,
        fontSize=13,
        leading=17,
        textColor=COLOR_BROWN,
        spaceBefore=8,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "DLBody",
        parent=base_styles["BodyText"],
        fontName=body_font,
        fontSize=10,
        leading=15,
        textColor=COLOR_BROWN,
    )
    small_style = ParagraphStyle(
        "DLSmall",
        parent=body_style,
        fontName=body_font,
        fontSize=8.8,
        leading=12.5,
        textColor=COLOR_MUTED,
    )

    story: list[object] = []

    report_title = overview_override_title or f"Data Lens Report: {profile.display_name}"
    header_tbl = Table(
        [[_build_pdf_logo_mark(38), [_safe_p(report_title, title_style), _safe_p("See your data clearly.", subtitle_style)]]],
        colWidths=[0.7 * inch, 6.2 * inch],
    )
    header_tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(header_tbl)

    if profile.is_demo_data:
        story.append(_safe_p("SAMPLE DATA: Built using a practice dataset.", subtitle_style))

    meta_lines = (
        f"Type of data: {profile.domain.label} | "
        f"Total rows: {profile.row_count:,} | Rows included: {overview.meta.rows_used:,} | "
        f"Columns: {profile.column_count}"
    )
    story.append(_safe_p(meta_lines, small_style))
    if overview.meta.filters_applied:
        story.append(_safe_p(f"Filters used: {overview.meta.filters_applied}", small_style))
    story.append(Spacer(1, 0.16 * inch))

    # Section 1: Data cleanliness score
    story.append(_safe_p("1. How Clean Is Your Data?", h2_style))
    q = profile.quality
    q_rows = [
        ["Check", "Score (out of 100)", "Share of Score"],
        ["Overall Cleanliness", f"{q.overall_score:.1f} ({q.grade})", "100%"],
        ["Filled-in Cells (Completeness)", f"{q.completeness_score:.1f}", "35%"],
        ["No Extra Copies (Uniqueness)", f"{q.uniqueness_score:.1f}", "25%"],
        ["Matching Formats (Validity)", f"{q.validity_score:.1f}", "25%"],
        ["Steady Rules (Consistency)", f"{q.consistency_score:.1f}", "15%"],
    ]
    q_table = Table(q_rows, colWidths=[2.9 * inch, 2.0 * inch, 1.5 * inch])
    q_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), COLOR_BROWN),
                ("TEXTCOLOR", (0, 0), (-1, 0), COLOR_CARD),
                ("FONTNAME", (0, 0), (-1, 0), body_bold_font),
                ("FONTNAME", (0, 1), (-1, -1), body_font),
                ("TEXTCOLOR", (0, 1), (-1, -1), COLOR_BROWN),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, COLOR_BORDER),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [COLOR_CARD, COLOR_BG]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(q_table)
    story.append(Spacer(1, 0.16 * inch))

    # Section 2: Key numbers
    story.append(_safe_p("2. Key Numbers", h2_style))
    if overview.kpis:
        kpi_rows = [["Measure", "Value", "How it was calculated"]]
        for kpi in overview.kpis[:10]:
            kpi_rows.append(
                [
                    kpi.label[:40],
                    kpi.formatted_value,
                    kpi.calculation_description[:58],
                ]
            )
        kpi_table = Table(kpi_rows, colWidths=[2.1 * inch, 1.4 * inch, 3.3 * inch])
        kpi_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), COLOR_ORANGE),
                    ("TEXTCOLOR", (0, 0), (-1, 0), COLOR_BROWN),
                    ("FONTNAME", (0, 0), (-1, 0), body_bold_font),
                    ("FONTNAME", (0, 1), (-1, -1), body_font),
                    ("TEXTCOLOR", (0, 1), (-1, -1), COLOR_BROWN),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.8),
                    ("GRID", (0, 0), (-1, -1), 0.5, COLOR_BORDER),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [COLOR_CARD, COLOR_BG]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ]
            )
        )
        story.append(kpi_table)
    else:
        story.append(_safe_p("No number columns were available to summarize.", body_style))
    story.append(Spacer(1, 0.16 * inch))

    # Section 3: What we found & suggested actions
    if req.include_insights:
        story.append(_safe_p("3. What We Found & What To Do", h2_style))
        ins_resp = generate_smart_insights(session_id, table_id, InsightsRequest(filters=req.filters))
        if ins_resp.insights:
            for idx, card in enumerate(ins_resp.insights[:8], start=1):
                story.append(_safe_p(f"{idx}. {card.title}", ParagraphStyle("InsT", parent=body_style, fontName=body_bold_font)))
                story.append(
                    _safe_p(
                        f"{card.explanation} Next step: {card.suggested_action} ({card.evidence_note})",
                        small_style,
                    )
                )
                story.append(Spacer(1, 0.08 * inch))
        else:
            story.append(_safe_p("No unusual jumps or drops stood out for these rows.", body_style))
        story.append(Spacer(1, 0.14 * inch))

    # Section 4: Future prediction summary
    if req.include_forecast:
        story.append(_safe_p("4. Future Prediction Summary", h2_style))
        fc_resp = run_forecast(
            session_id=session_id,
            table_id=table_id,
            date_column=req.filters.date_column,
            metric_column=None,
            frequency=req.forecast_frequency,
            horizon=req.forecast_horizon,
            filters=req.filters,
        )
        if not fc_resp.available:
            story.append(_safe_p(f"Future prediction skipped: {fc_resp.unavailable_reason}", small_style))
        else:
            story.append(_safe_p("Note: Estimates, not guarantees. Past patterns may change.", small_style))
            if fc_resp.trend_note:
                story.append(_safe_p(fc_resp.trend_note, subtitle_style))
            story.append(
                _safe_p(
                    f"Column predicted: {fc_resp.metric_column} | Step: {fc_resp.frequency} | "
                    f"Best matching method: {fc_resp.champion_model}",
                    small_style,
                )
            )
            fc_rows = [["Period", "Predicted Value", "Low Range", "High Range"]]
            for pt in [p for p in fc_resp.series if p.actual is None]:
                fc_rows.append(
                    [
                        pt.period,
                        f"{pt.forecast:,.2f}" if pt.forecast is not None else "N/A",
                        f"{pt.lower_95:,.2f}" if pt.lower_95 is not None else "N/A",
                        f"{pt.upper_95:,.2f}" if pt.upper_95 is not None else "N/A",
                    ]
                )
            fc_table = Table(fc_rows, colWidths=[1.6 * inch, 1.6 * inch, 1.6 * inch, 1.6 * inch])
            fc_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), COLOR_BROWN),
                        ("TEXTCOLOR", (0, 0), (-1, 0), COLOR_CARD),
                        ("FONTNAME", (0, 0), (-1, 0), body_bold_font),
                        ("FONTNAME", (0, 1), (-1, -1), body_font),
                        ("TEXTCOLOR", (0, 1), (-1, -1), COLOR_BROWN),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.5, COLOR_BORDER),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [COLOR_CARD, COLOR_BG]),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ]
                )
            )
            story.append(Spacer(1, 0.08 * inch))
            story.append(fc_table)
        story.append(Spacer(1, 0.14 * inch))

    # Footer proof note
    story.append(
        _safe_p(
            f"How this report was calculated: {overview.meta.calculation_description} | "
            f"Columns checked: {', '.join(overview.meta.columns_used[:12])}",
            small_style,
        )
    )

    doc.build(story, onFirstPage=_draw_page_backdrop, onLaterPages=_draw_page_backdrop)
    safe_name = "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in profile.display_name)
    return buffer.getvalue(), f"{safe_name}_report.pdf"
