from io import BytesIO
from typing import Optional
from xml.sax.saxutils import escape

from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.models.analytics import GlobalFilterSpec
from app.models.forecasting import ForecastFrequency
from app.models.insights import InsightsRequest
from app.services.analytics.domain_kpis import compute_overview_analytics
from app.services.forecasting.forecaster import run_forecast
from app.services.insights.engine import generate_smart_insights
from app.services.profiling.service import build_table_profile


class ReportExportRequest(BaseModel):
    include_insights: bool = True
    include_forecast: bool = False
    forecast_frequency: ForecastFrequency = "M"
    forecast_horizon: int = Field(default=6, ge=1, le=24)
    filters: GlobalFilterSpec = Field(default_factory=GlobalFilterSpec)


def _safe_p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)), style)


def build_executive_pdf(
    session_id: str,
    table_id: str,
    req: ReportExportRequest,
    *,
    overview_override_title: Optional[str] = None,
) -> tuple[bytes, str]:
    """Generate a structured multi-section executive PDF report using ReportLab."""
    profile = build_table_profile(session_id, table_id)
    overview = compute_overview_analytics(
        session_id,
        table_id,
        req.filters,
    )

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
    )
    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    h2_style = styles["Heading2"]
    body_style = styles["BodyText"]
    small_style = ParagraphStyle(
        "SmallBody",
        parent=body_style,
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#334155"),
    )

    story: list[object] = []

    report_title = overview_override_title or f"Data Lens Executive Report: {profile.display_name}"
    story.append(_safe_p(report_title, title_style))
    if profile.is_demo_data:
        story.append(_safe_p("NOTICE: DEMO DATA — Loaded from built-in sample dataset.", h2_style))

    meta_lines = (
        f"Domain: {profile.domain.label} ({profile.domain.confidence * 100:.0f}% confidence) | "
        f"Total Rows: {profile.row_count:,} | Filtered Rows Used: {overview.meta.rows_used:,} | "
        f"Columns: {profile.column_count}"
    )
    story.append(_safe_p(meta_lines, small_style))
    if overview.meta.filters_applied:
        story.append(_safe_p(f"Filters Applied: {overview.meta.filters_applied}", small_style))
    story.append(Spacer(1, 0.18 * inch))

    # Section 1: Data Quality Score
    story.append(_safe_p("1. Data Quality Assessment", h2_style))
    q = profile.quality
    q_rows = [
        ["Metric", "Score (0-100)", "Weight"],
        ["Overall Data Quality", f"{q.overall_score:.1f} ({q.grade})", "100%"],
        ["Completeness", f"{q.completeness_score:.1f}", "35%"],
        ["Uniqueness", f"{q.uniqueness_score:.1f}", "25%"],
        ["Validity", f"{q.validity_score:.1f}", "25%"],
        ["Consistency", f"{q.consistency_score:.1f}", "15%"],
    ]
    q_table = Table(q_rows, colWidths=[2.8 * inch, 2.0 * inch, 1.5 * inch])
    q_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
            ]
        )
    )
    story.append(q_table)
    story.append(Spacer(1, 0.18 * inch))

    # Section 2: Domain-Adaptive KPIs
    story.append(_safe_p("2. Key Performance Indicators", h2_style))
    if overview.kpis:
        kpi_rows = [["KPI Label", "Value", "Calculation Scope"]]
        for kpi in overview.kpis[:10]:
            kpi_rows.append(
                [
                    kpi.label[:40],
                    kpi.formatted_value,
                    kpi.calculation_description[:55],
                ]
            )
        kpi_table = Table(kpi_rows, colWidths=[2.1 * inch, 1.4 * inch, 3.3 * inch])
        kpi_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#312e81")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ]
            )
        )
        story.append(kpi_table)
    else:
        story.append(_safe_p("No numeric KPIs were eligible for the active column roles.", body_style))
    story.append(Spacer(1, 0.18 * inch))

    # Section 3: Smart Insights & Recommendations
    if req.include_insights:
        story.append(_safe_p("3. Smart Insights & Recommended Actions", h2_style))
        ins_resp = generate_smart_insights(session_id, table_id, InsightsRequest(filters=req.filters))
        if ins_resp.insights:
            for idx, card in enumerate(ins_resp.insights[:8], start=1):
                story.append(_safe_p(f"{idx}. [{card.category.upper()}] {card.title}", body_style))
                story.append(
                    _safe_p(
                        f"Finding: {card.explanation} | Implication: {card.business_implication} | "
                        f"Action: {card.suggested_action} ({card.evidence_note})",
                        small_style,
                    )
                )
                story.append(Spacer(1, 0.08 * inch))
        else:
            story.append(_safe_p("No significant anomalies or insights triggered for current filters.", body_style))
        story.append(Spacer(1, 0.14 * inch))

    # Section 4: Optional Statistical Forecast
    if req.include_forecast:
        story.append(_safe_p("4. Statistical Forecast Summary", h2_style))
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
            story.append(_safe_p(f"Forecast omitted: {fc_resp.unavailable_reason}", small_style))
        else:
            story.append(_safe_p(f"Disclaimer: {fc_resp.disclaimer}", small_style))
            story.append(
                _safe_p(
                    f"Metric: {fc_resp.metric_column} | Frequency: {fc_resp.frequency} | "
                    f"Champion Model: {fc_resp.champion_model} | {fc_resp.leakage_check_note}",
                    small_style,
                )
            )
            fc_rows = [["Period", "Forecast", "Lower 95%", "Upper 95%"]]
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
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                    ]
                )
            )
            story.append(Spacer(1, 0.08 * inch))
            story.append(fc_table)
        story.append(Spacer(1, 0.14 * inch))

    # Audit footer
    story.append(
        _safe_p(
            f"Audit Trail: {overview.meta.calculation_description} | "
            f"Columns used: {', '.join(overview.meta.columns_used[:12])}",
            small_style,
        )
    )

    doc.build(story)
    safe_name = "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in profile.display_name)
    return buffer.getvalue(), f"{safe_name}_report.pdf"
