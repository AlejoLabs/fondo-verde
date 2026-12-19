"""Generador de PDF del Fondo de Ahorro."""
import io
from datetime import datetime
from reportlab.lib.pagesizes import letter, A4
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer,
    PageBreak, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.pdfgen import canvas

# Brand colors (matching the UI)
DARK_GREEN = colors.HexColor("#13294B")
MEDIUM_GREEN = colors.HexColor("#24508A")
LIGHT_GREEN_BG = colors.HexColor("#E9EEF6")
WARM_TAN = colors.HexColor("#FBF3E0")
BROWN = colors.HexColor("#8A6A1F")
TEXT_DARK = colors.HexColor("#16213A")
MUTED = colors.HexColor("#5B6B84")
BORDER = colors.HexColor("#E5E3DB")
CREAM = colors.HexColor("#F9F8F6")
GOLD = colors.HexColor("#C9A54A")
ACCENT = colors.HexColor("#9C7A2E")


def fmt_cop(amount):
    """Format Colombian Peso amount."""
    try:
        n = float(amount or 0)
    except (TypeError, ValueError):
        n = 0
    return f"$ {n:,.0f}".replace(",", ".")


def fmt_pct(rate):
    """0.12 -> 12%, 0.125 -> 12,5%"""
    n = round((rate or 0) * 100, 2)
    return f"{n:.0f}%" if n == int(n) else f"{n:.1f}%".replace(".", ",")


def fmt_date(d):
    if not d:
        return "-"
    if isinstance(d, str):
        try:
            d = datetime.fromisoformat(d.replace("Z", "+00:00"))
        except ValueError:
            return d
    return d.strftime("%d/%m/%Y")


def fmt_datetime(d):
    if not d:
        return "-"
    if isinstance(d, str):
        try:
            d = datetime.fromisoformat(d.replace("Z", "+00:00"))
        except ValueError:
            return d
    return d.strftime("%d/%m/%Y %H:%M")


# ---------- Page chrome ----------
def _draw_header_footer(canvas_obj, doc):
    """Draws header and footer on each page."""
    canvas_obj.saveState()
    page_w, page_h = doc.pagesize

    # Header bar
    canvas_obj.setFillColor(DARK_GREEN)
    canvas_obj.rect(0, page_h - 60, page_w, 60, fill=1, stroke=0)
    # Sello "JE"
    cx, cy = 2 * cm + 16, page_h - 30
    canvas_obj.setStrokeColor(GOLD)
    canvas_obj.setLineWidth(1.2)
    canvas_obj.circle(cx, cy, 17, stroke=1, fill=0)
    canvas_obj.setLineWidth(0.5)
    canvas_obj.circle(cx, cy, 14, stroke=1, fill=0)
    canvas_obj.setFillColor(GOLD)
    canvas_obj.setFont("Times-Italic", 14)
    canvas_obj.drawCentredString(cx, cy - 5, "JE")
    canvas_obj.setFillColor(colors.white)
    canvas_obj.setFont("Times-Italic", 20)
    canvas_obj.drawString(2 * cm + 42, page_h - 37, "Fondo de Ahorro")
    canvas_obj.setFillColor(GOLD)
    canvas_obj.rect(0, page_h - 62, page_w, 2, fill=1, stroke=0)
    canvas_obj.setFillColor(colors.white)
    canvas_obj.setFont("Helvetica", 9)
    canvas_obj.drawRightString(page_w - 2 * cm, page_h - 35, datetime.now().strftime("Generado: %d/%m/%Y"))
    canvas_obj.drawRightString(page_w - 2 * cm, page_h - 50, datetime.now().strftime("%H:%M"))

    # Footer
    canvas_obj.setFillColor(MUTED)
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.drawString(2 * cm, 1.5 * cm, "Fondo de Ahorro - Reporte confidencial")
    canvas_obj.drawRightString(page_w - 2 * cm, 1.5 * cm, f"Página {doc.page}")

    # Bottom line
    canvas_obj.setStrokeColor(BORDER)
    canvas_obj.line(2 * cm, 1.8 * cm, page_w - 2 * cm, 1.8 * cm)

    canvas_obj.restoreState()


def _build_doc(buf, title):
    return SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=2 * cm,
        rightMargin=2 * cm,
        topMargin=2.5 * cm,
        bottomMargin=2.5 * cm,
        title=title,
        author="Fondo de Ahorro"
    )


def _styles():
    styles = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle(
            "H1", parent=styles["Heading1"],
            fontSize=22, leading=26, textColor=DARK_GREEN,
            fontName="Helvetica-Bold", spaceAfter=4, alignment=TA_LEFT
        ),
        "subtitle": ParagraphStyle(
            "SubTitle", parent=styles["Normal"],
            fontSize=11, leading=14, textColor=MUTED,
            spaceAfter=18, alignment=TA_LEFT
        ),
        "h2": ParagraphStyle(
            "H2", parent=styles["Heading2"],
            fontSize=14, leading=18, textColor=DARK_GREEN,
            fontName="Helvetica-Bold", spaceBefore=12, spaceAfter=8
        ),
        "body": ParagraphStyle(
            "Body", parent=styles["Normal"],
            fontSize=10, leading=14, textColor=TEXT_DARK
        ),
        "muted": ParagraphStyle(
            "Muted", parent=styles["Normal"],
            fontSize=9, leading=12, textColor=MUTED
        ),
        "cell": ParagraphStyle(
            "Cell", parent=styles["Normal"],
            fontSize=9, leading=12, textColor=TEXT_DARK
        ),
        "cell_bold": ParagraphStyle(
            "CellBold", parent=styles["Normal"],
            fontSize=9, leading=12, textColor=TEXT_DARK,
            fontName="Helvetica-Bold"
        ),
    }


def _kpi_card(label, value, color, value_color=None):
    value_color = value_color or color
    table = Table(
        [
            [Paragraph(f'<font color="{color.hexval()}" size="8"><b>{label.upper()}</b></font>', _styles()["muted"])],
            [Paragraph(f'<font color="{value_color.hexval()}" size="16"><b>{value}</b></font>', _styles()["body"])],
        ],
        colWidths=[None],
    )
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), CREAM),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return table


def _kpi_row(kpis):
    """kpis = list of dicts {label, value, color, value_color?}"""
    cells = [_kpi_card(k["label"], k["value"], k["color"], k.get("value_color")) for k in kpis]
    table = Table([cells], colWidths=[(17 * cm) / len(cells)] * len(cells))
    table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def _base_table_style(header_bg=DARK_GREEN, header_fg=colors.white, zebra_bg=CREAM):
    return TableStyle([
        # Header
        ("BACKGROUND", (0, 0), (-1, 0), header_bg),
        ("TEXTCOLOR", (0, 0), (-1, 0), header_fg),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("BOTTOMPADDING", (0, 0), (-1, 0), 8),
        ("LEFTPADDING", (0, 0), (-1, 0), 8),
        ("RIGHTPADDING", (0, 0), (-1, 0), 8),
        # Body
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("TEXTCOLOR", (0, 1), (-1, -1), TEXT_DARK),
        ("TOPPADDING", (0, 1), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 1), (-1, -1), 6),
        ("LEFTPADDING", (0, 1), (-1, -1), 8),
        ("RIGHTPADDING", (0, 1), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        # Zebra
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, zebra_bg]),
        # Lines
        ("LINEBELOW", (0, 0), (-1, 0), 0.5, MEDIUM_GREEN),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
    ])


# ============== REPORTS ==============

def participants_pdf(participants, settings):
    buf = io.BytesIO()
    doc = _build_doc(buf, "Listado de Participantes - Fondo de Ahorro")
    styles = _styles()
    story = []

    story.append(Paragraph(f"Listado de Participantes · Ciclo {settings.get('anio', '')}", styles["h1"]))
    story.append(Paragraph(
        f"Tasa anual: {settings['interes_rate'] * 100:.1f}% · "
        f"Ciclo: {settings.get('semanas_ciclo', 52)} semanas · "
        f"Total: {len(participants)} participantes",
        styles["subtitle"]
    ))

    total_pagado_global = sum(p.get("total_pagado", 0) for p in participants)
    total_a_recibir_global = sum(p.get("total_a_recibir", 0) for p in participants)

    story.append(_kpi_row([
        {"label": "Participantes", "value": str(len(participants)), "color": MEDIUM_GREEN},
        {"label": "Total Ahorrado", "value": fmt_cop(total_pagado_global), "color": MEDIUM_GREEN},
        {"label": "Total a Entregar", "value": fmt_cop(total_a_recibir_global), "color": BROWN},
    ]))
    story.append(Spacer(1, 18))

    # Table
    headers = ["Cédula", "Nombre", "Teléfono", "Cuota/Sem", "Ahorrado", "Ganancia", "A Recibir"]
    data = [headers]
    for p in participants:
        data.append([
            p.get("cedula", "-"),
            p.get("nombre", "-")[:32],
            p.get("telefono") or "-",
            fmt_cop(p.get("cuota_semanal", 0)),
            fmt_cop(p.get("total_pagado", 0)),
            fmt_cop(p.get("ganancia_final", 0)),
            fmt_cop(p.get("total_a_recibir", 0)),
        ])

    col_widths = [2 * cm, 4.2 * cm, 2.6 * cm, 2.2 * cm, 2.3 * cm, 2 * cm, 2.3 * cm]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    style = _base_table_style()
    style.add("ALIGN", (3, 1), (-1, -1), "RIGHT")
    style.add("FONTNAME", (-1, 1), (-1, -1), "Helvetica-Bold")
    style.add("TEXTCOLOR", (-1, 1), (-1, -1), MEDIUM_GREEN)
    table.setStyle(style)
    story.append(table)

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    buf.seek(0)
    return buf


def payments_pdf(payments, anio=None):
    buf = io.BytesIO()
    doc = _build_doc(buf, f"Pagos del Ciclo {anio or ''} - Fondo de Ahorro")
    styles = _styles()
    story = []

    story.append(Paragraph(f"Pagos del Ciclo {anio or ''}", styles["h1"]))
    total_monto = sum(p.get("monto", 0) for p in payments)
    story.append(Paragraph(
        f"{len(payments)} pagos · Total recaudado: <b>{fmt_cop(total_monto)}</b>",
        styles["subtitle"]
    ))

    headers = ["Fecha", "Participante", "Cédula", "Monto", "Semanas", "Recibido por"]
    data = [headers]
    for pm in payments:
        semanas = pm.get("semanas_cubiertas", [])
        if pm.get("es_abono_parcial"):
            sem_txt = f"Abono S.{semanas[0] if semanas else '?'}"
        elif semanas:
            sem_txt = ", ".join(map(str, semanas[:6]))
            if len(semanas) > 6:
                sem_txt += "..."
        else:
            sem_txt = "-"
        data.append([
            fmt_date(pm.get("fecha")),
            (pm.get("participante", {}).get("nombre") or "-")[:24],
            pm.get("participante", {}).get("cedula", "-"),
            fmt_cop(pm.get("monto", 0)),
            sem_txt,
            (pm.get("encargado", {}).get("name") or "-")[:20],
        ])

    col_widths = [2.3 * cm, 4.2 * cm, 2 * cm, 2.4 * cm, 2.8 * cm, 3.9 * cm]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    style = _base_table_style()
    style.add("ALIGN", (3, 1), (3, -1), "RIGHT")
    style.add("FONTNAME", (3, 1), (3, -1), "Helvetica-Bold")
    style.add("TEXTCOLOR", (3, 1), (3, -1), MEDIUM_GREEN)
    table.setStyle(style)
    story.append(table)

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    buf.seek(0)
    return buf


def cycles_pdf(cycles):
    buf = io.BytesIO()
    doc = _build_doc(buf, "Historial de Entregas - Fondo de Ahorro")
    styles = _styles()
    story = []

    story.append(Paragraph("Historial de Entregas", styles["h1"]))
    total_entregado = sum(c.get("monto_entregado", 0) for c in cycles)
    story.append(Paragraph(
        f"{len(cycles)} entregas · Total: <b>{fmt_cop(total_entregado)}</b>",
        styles["subtitle"]
    ))

    headers = ["Fecha", "Participante", "Cédula", "Año", "Ahorrado", "Ganancia", "Entregado", "Por"]
    data = [headers]
    for c in cycles:
        data.append([
            fmt_date(c.get("fecha_entrega")),
            (c.get("participante", {}).get("nombre") or "-")[:20],
            c.get("participante", {}).get("cedula", "-"),
            str(c.get("anio") or c.get("ciclo_numero", "-")),
            fmt_cop(c.get("total_pagado", 0)),
            fmt_cop(c.get("ganancia", 0)),
            fmt_cop(c.get("monto_entregado", 0)),
            (c.get("entregado_por") or "-")[:14],
        ])

    col_widths = [2.2 * cm, 3.2 * cm, 1.6 * cm, 1.4 * cm, 2.1 * cm, 1.9 * cm, 2.2 * cm, 2.4 * cm]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    style = _base_table_style()
    style.add("ALIGN", (4, 1), (6, -1), "RIGHT")
    style.add("ALIGN", (3, 1), (3, -1), "CENTER")
    style.add("FONTNAME", (6, 1), (6, -1), "Helvetica-Bold")
    style.add("TEXTCOLOR", (6, 1), (6, -1), BROWN)
    table.setStyle(style)
    story.append(table)

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    buf.seek(0)
    return buf


def atrasados_pdf(data):
    buf = io.BytesIO()
    doc = _build_doc(buf, "Participantes Atrasados - Fondo de Ahorro")
    styles = _styles()
    story = []

    story.append(Paragraph("Participantes Atrasados", styles["h1"]))
    story.append(Paragraph(
        f"Listado de quienes deben dinero al fondo actualmente.",
        styles["subtitle"]
    ))

    story.append(_kpi_row([
        {"label": "Atrasados", "value": str(data.get("total_atrasados", 0)), "color": BROWN},
        {"label": "Deuda Total", "value": fmt_cop(data.get("deuda_total", 0)), "color": ACCENT},
    ]))
    story.append(Spacer(1, 18))

    atrasados = data.get("atrasados", [])
    if not atrasados:
        story.append(Paragraph(
            '<para align="center"><font color="#24508A" size="14"><b>¡Todos al día!</b></font></para>',
            styles["body"]
        ))
    else:
        header_style = ParagraphStyle(
            "TableHeader",
            fontName="Helvetica-Bold",
            fontSize=9,
            textColor=colors.white,
            alignment=1,  # center
            leading=11,
        )
        def _h(txt):
            return Paragraph(txt, header_style)
        headers = [_h("Cédula"), _h("Nombre"), _h("Teléfono"), _h("Cuota /<br/>Sem"),
                   _h("Sem.<br/>atraso"), _h("Pagado"), _h("Esperado"), _h("Debe")]
        d = [headers]
        for a in atrasados:
            d.append([
                a.get("cedula", "-"),
                (a.get("nombre") or "-")[:22],
                a.get("telefono") or "-",
                fmt_cop(a.get("cuota_semanal", 0)),
                str(a.get("semanas_atrasado", 0)),
                fmt_cop(a.get("total_pagado", 0)),
                fmt_cop(a.get("total_esperado", 0)),
                fmt_cop(a.get("deuda", 0)),
            ])
        col_widths = [1.5 * cm, 3.2 * cm, 2.2 * cm, 2.0 * cm, 1.5 * cm, 2.0 * cm, 2.2 * cm, 2.4 * cm]
        table = Table(d, colWidths=col_widths, repeatRows=1)
        style = _base_table_style()
        style.add("ALIGN", (3, 1), (-1, -1), "RIGHT")
        style.add("ALIGN", (4, 1), (4, -1), "CENTER")
        style.add("FONTNAME", (-1, 1), (-1, -1), "Helvetica-Bold")
        style.add("TEXTCOLOR", (-1, 1), (-1, -1), ACCENT)
        table.setStyle(style)
        story.append(table)

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    buf.seek(0)
    return buf


def monthly_report_pdf(data):
    buf = io.BytesIO()
    doc = _build_doc(buf, "Reporte Mensual - Fondo de Ahorro")
    styles = _styles()
    story = []

    months_es = ["Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
                 "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre"]
    month_label = months_es[data.get("month", 1) - 1] if 1 <= data.get("month", 1) <= 12 else str(data.get("month", 1))

    story.append(Paragraph(f"Reporte Mensual · {month_label} {data.get('year', '')}", styles["h1"]))
    story.append(Paragraph(
        f"Resumen de operaciones del mes",
        styles["subtitle"]
    ))

    # KPIs
    story.append(_kpi_row([
        {"label": "Pagos", "value": str(data.get("num_pagos", 0)), "color": MEDIUM_GREEN},
        {"label": "Participantes", "value": str(data.get("participantes_que_pagaron", 0)), "color": DARK_GREEN},
        {"label": "Recaudado", "value": fmt_cop(data.get("total_recaudado", 0)), "color": MEDIUM_GREEN},
    ]))
    story.append(Spacer(1, 10))

    if data.get("entregas_realizadas", 0) > 0:
        story.append(_kpi_row([
            {"label": "Entregas Realizadas", "value": str(data["entregas_realizadas"]), "color": BROWN},
            {"label": "Total Entregado", "value": fmt_cop(data.get("total_entregado", 0)), "color": BROWN},
        ]))
        story.append(Spacer(1, 14))

    # Encargados resumen
    encargados = data.get("encargados_resumen", [])
    if encargados:
        story.append(Paragraph("Recaudación por Encargado", styles["h2"]))
        d = [["Encargado", "Monto Recaudado"]]
        for e in encargados:
            d.append([e["nombre"], fmt_cop(e["monto_recaudado"])])
        table = Table(d, colWidths=[10 * cm, 7 * cm], repeatRows=1)
        style = _base_table_style()
        style.add("ALIGN", (1, 1), (1, -1), "RIGHT")
        style.add("FONTNAME", (1, 1), (1, -1), "Helvetica-Bold")
        style.add("TEXTCOLOR", (1, 1), (1, -1), MEDIUM_GREEN)
        table.setStyle(style)
        story.append(table)
        story.append(Spacer(1, 18))

    # Pagos detalle
    pagos = data.get("pagos_detalle", [])
    if pagos:
        story.append(Paragraph(f"Detalle de Pagos ({len(pagos)})", styles["h2"]))
        d = [["Fecha", "Participante", "Cédula", "Monto", "Recibido por"]]
        for p in pagos:
            d.append([
                fmt_date(p.get("fecha")),
                (p.get("participante") or "-")[:24],
                p.get("cedula", "-"),
                fmt_cop(p.get("monto", 0)),
                (p.get("encargado") or "-")[:18],
            ])
        col_widths = [2.3 * cm, 5 * cm, 2 * cm, 2.5 * cm, 5.2 * cm]
        table = Table(d, colWidths=col_widths, repeatRows=1)
        style = _base_table_style()
        style.add("ALIGN", (3, 1), (3, -1), "RIGHT")
        style.add("FONTNAME", (3, 1), (3, -1), "Helvetica-Bold")
        style.add("TEXTCOLOR", (3, 1), (3, -1), MEDIUM_GREEN)
        table.setStyle(style)
        story.append(table)

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    buf.seek(0)
    return buf


# ============== INDIVIDUAL PARTICIPANT (extra polish) ==============

def participant_statement_pdf(participant, settings):
    """A personal statement-style PDF for a single participant."""
    buf = io.BytesIO()
    doc = _build_doc(buf, f"Estado de Cuenta - {participant.get('nombre', '')}")
    styles = _styles()
    story = []

    story.append(Paragraph(f"Estado de Cuenta · Ciclo {participant.get('anio', '')}", styles["h1"]))
    story.append(Paragraph(
        f"<b>{participant.get('nombre', '-')}</b> · Cédula: {participant.get('cedula', '-')}"
        + (f" · Tel: {participant.get('telefono')}" if participant.get('telefono') else ""),
        styles["subtitle"]
    ))

    if participant.get("entregado"):
        tipo = "Retiro anticipado (sin intereses)" if participant.get("tipo_entrega") == "anticipado" else "Entrega final"
        story.append(Paragraph(
            f'<font color="#8A6A1F"><b>{tipo}</b> el {fmt_date(participant.get("fecha_entrega"))} · '
            f'Entregado: <b>{fmt_cop(participant.get("monto_entregado", 0))}</b></font>', styles["body"]))
        story.append(Spacer(1, 10))
    story.append(_kpi_row([
        {"label": "Ahorrado", "value": fmt_cop(participant.get("total_pagado", 0)), "color": DARK_GREEN},
        {"label": f"Ganancia ({fmt_pct(participant.get('interes_rate', settings['interes_rate']))})", "value": fmt_cop(participant.get("ganancia_final", 0)), "color": MEDIUM_GREEN},
        {"label": "Entregado" if participant.get("entregado") else "Total a Recibir", "value": fmt_cop(participant.get("total_a_recibir", 0)), "color": BROWN},
    ]))
    story.append(Spacer(1, 18))

    payments = participant.get("payments", [])
    if payments:
        story.append(Paragraph(f"Pagos del Ciclo {participant.get('anio', '')} ({len(payments)})", styles["h2"]))
        cell_style = styles["cell"]
        d = [["Fecha", "Monto", "Semanas Cubiertas", "Recibido por"]]
        for pm in payments:
            semanas = pm.get("semanas_cubiertas", [])
            if pm.get("es_abono_parcial"):
                sem_txt = f"Abono parcial S.{semanas[0] if semanas else '?'}"
            elif semanas:
                sem_txt = ", ".join(map(str, semanas))
            else:
                sem_txt = "-"
            encargado_txt = (pm.get("encargado", {}).get("name") or "-") if isinstance(pm.get("encargado"), dict) else "-"
            d.append([
                fmt_date(pm.get("fecha")),
                fmt_cop(pm.get("monto", 0)),
                Paragraph(sem_txt, cell_style),
                Paragraph(encargado_txt, cell_style),
            ])
        table = Table(d, colWidths=[3 * cm, 3 * cm, 5 * cm, 6 * cm], repeatRows=1)
        style = _base_table_style()
        style.add("ALIGN", (1, 1), (1, -1), "RIGHT")
        style.add("FONTNAME", (1, 1), (1, -1), "Helvetica-Bold")
        style.add("TEXTCOLOR", (1, 1), (1, -1), MEDIUM_GREEN)
        table.setStyle(style)
        story.append(table)
        story.append(Spacer(1, 14))

    cycles = participant.get("cycles", [])
    if cycles:
        story.append(Paragraph(f"Entregas ({len(cycles)})", styles["h2"]))
        d = [["Año", "Fecha Entrega", "Ahorrado", "Ganancia", "Recibido"]]
        for c in cycles:
            d.append([
                str(c.get("anio") or c.get("ciclo_numero", "?")),
                fmt_date(c.get("fecha_entrega")),
                fmt_cop(c.get("total_pagado", 0)),
                fmt_cop(c.get("ganancia", 0)),
                fmt_cop(c.get("monto_entregado", 0)),
            ])
        table = Table(d, colWidths=[2.2 * cm, 3.5 * cm, 3.5 * cm, 3.5 * cm, 4.3 * cm], repeatRows=1)
        style = _base_table_style()
        style.add("ALIGN", (2, 1), (-1, -1), "RIGHT")
        style.add("ALIGN", (0, 1), (0, -1), "CENTER")
        style.add("FONTNAME", (-1, 1), (-1, -1), "Helvetica-Bold")
        style.add("TEXTCOLOR", (-1, 1), (-1, -1), BROWN)
        table.setStyle(style)
        story.append(table)

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    buf.seek(0)
    return buf


# ============== COMPROBANTE DE ENTREGA ==============

def comprobante_entrega_pdf(participant, cfg):
    """Hoja para firmar cuando se entrega el ahorro: lo pagado, la ganancia y lo entregado."""
    buf = io.BytesIO()
    doc = _build_doc(buf, f"Comprobante de Entrega - {participant.get('nombre', '')}")
    styles = _styles()
    story = []
    anticipado = participant.get("tipo_entrega") == "anticipado"

    story.append(Paragraph(f"Comprobante de Entrega · Ciclo {participant.get('anio', '')}", styles["h1"]))
    story.append(Paragraph(
        ("Retiro anticipado (sin intereses)" if anticipado else "Entrega final del ahorro")
        + f" · {fmt_date(participant.get('fecha_entrega'))}",
        styles["subtitle"]
    ))

    datos = [
        ["Participante", participant.get("nombre", "-")],
        ["Cédula", participant.get("cedula") or "-"],
        ["Código", participant.get("codigo") or "-"],
        ["Cuota semanal", fmt_cop(participant.get("cuota_semanal", 0))],
        ["Pagos registrados", str(len(participant.get("payments", [])))],
        ["Total ahorrado", fmt_cop(participant.get("total_pagado", 0))],
        [f"Ganancia ({fmt_pct(participant.get('interes_rate', 0))})", fmt_cop(participant.get("ganancia_final", 0))],
        ["TOTAL ENTREGADO", fmt_cop(participant.get("total_a_recibir", 0))],
        ["Entregado por", participant.get("entregado_por") or "-"],
    ]
    table = Table(datos, colWidths=[6 * cm, 11 * cm])
    table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 11),
        ("TEXTCOLOR", (0, 0), (0, -1), MUTED),
        ("TEXTCOLOR", (1, 0), (1, -1), TEXT_DARK),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, CREAM]),
        ("BACKGROUND", (0, 7), (-1, 7), WARM_TAN),
        ("FONTNAME", (0, 7), (-1, 7), "Helvetica-Bold"),
        ("FONTSIZE", (0, 7), (-1, 7), 14),
        ("TEXTCOLOR", (0, 7), (-1, 7), BROWN),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(table)
    story.append(Spacer(1, 70))

    firmas = Table(
        [["_" * 34, "_" * 34],
         [f"Recibí conforme: {participant.get('nombre', '')}", "Entregó: Fondo de Ahorro"],
         [f"C.C. {participant.get('cedula') or ''}", ""]],
        colWidths=[8.5 * cm, 8.5 * cm],
    )
    firmas.setStyle(TableStyle([
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, 1), (-1, -1), MUTED),
    ]))
    story.append(firmas)

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    buf.seek(0)
    return buf


# ============== CIERRE DEL CICLO ==============

def cierre_ciclo_pdf(data):
    """Resumen de la liquidación de un año: quién recibió, cuánto, cuándo y quién falta."""
    buf = io.BytesIO()
    anio = data.get("anio", "")
    doc = _build_doc(buf, f"Cierre del Ciclo {anio} - Fondo de Ahorro")
    styles = _styles()
    story = []
    r = data["resumen"]

    story.append(Paragraph(f"Cierre del Ciclo {anio}", styles["h1"]))
    story.append(Paragraph(
        f"{r.get('total_participantes', 0)} participantes · entregados {r.get('participantes_entregados', 0)} · "
        f"por entregar {r.get('participantes_por_entregar', 0)}",
        styles["subtitle"]
    ))
    story.append(_kpi_row([
        {"label": "Recaudado", "value": fmt_cop(r.get("total_recaudado", 0)), "color": DARK_GREEN},
        {"label": "Total a entregar", "value": fmt_cop(r.get("total_a_entregar", 0)), "color": BROWN},
    ]))
    story.append(Spacer(1, 8))
    story.append(_kpi_row([
        {"label": "Ya entregado", "value": fmt_cop(r.get("total_entregado", 0)), "color": MEDIUM_GREEN},
        {"label": "Falta por entregar", "value": fmt_cop(r.get("pendiente_por_entregar", 0)), "color": ACCENT},
    ]))
    story.append(Spacer(1, 16))

    estados = {"entregado": "Entregado", "retirado": "Retiro antes", "congelado": "Congelado", "activo": "Por entregar"}
    header_style = ParagraphStyle("TH", fontName="Helvetica-Bold", fontSize=8, textColor=colors.white, alignment=1, leading=10)
    cell = ParagraphStyle("TD", fontName="Helvetica", fontSize=8, leading=10, textColor=TEXT_DARK)
    d = [[Paragraph(t, header_style) for t in ("Participante", "Cédula", "Ahorrado", "Ganancia", "Total", "Estado", "Fecha entrega")]]
    filas_entregadas = []
    for p in data["participantes"]:
        d.append([
            Paragraph((p.get("nombre") or "-")[:30], cell),
            p.get("cedula") or "-",
            fmt_cop(p.get("total_pagado", 0)),
            fmt_cop(p.get("ganancia_final", 0)),
            fmt_cop(p.get("total_a_recibir", 0)),
            estados.get(p.get("estado"), p.get("estado", "-")),
            fmt_date(p.get("fecha_entrega")) if p.get("entregado") else "-",
        ])
        if p.get("entregado"):
            filas_entregadas.append(len(d) - 1)
    table = Table(d, colWidths=[4.2 * cm, 2 * cm, 2.3 * cm, 2 * cm, 2.4 * cm, 2 * cm, 2.1 * cm], repeatRows=1)
    style = _base_table_style()
    style.add("FONTSIZE", (0, 1), (-1, -1), 8)
    style.add("ALIGN", (2, 1), (4, -1), "RIGHT")
    style.add("FONTNAME", (4, 1), (4, -1), "Helvetica-Bold")
    for fila in filas_entregadas:
        style.add("TEXTCOLOR", (5, fila), (5, fila), MEDIUM_GREEN)
    table.setStyle(style)
    story.append(table)

    doc.build(story, onFirstPage=_draw_header_footer, onLaterPages=_draw_header_footer)
    buf.seek(0)
    return buf
