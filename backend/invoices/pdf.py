from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from django.conf import settings
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from orders.services.money import format_amount, format_kopecks

_FONTS_READY = False


def _candidate_paths(explicit, directory, filename):
    paths = []
    if explicit:
        paths.append(Path(explicit))
    if directory:
        paths.append(Path(directory) / filename)
    paths.extend(
        [
            Path("/usr/share/fonts/truetype/dejavu") / filename,
            Path("/usr/share/fonts/dejavu") / filename,
            Path("/usr/share/fonts/truetype/liberation") / filename.replace("DejaVuSans", "LiberationSans"),
        ]
    )
    return paths


def _find_font(explicit, directory, filename):
    for path in _candidate_paths(explicit, directory, filename):
        if path.exists() and path.is_file():
            return path
    return None


def _ensure_fonts():
    global _FONTS_READY
    if _FONTS_READY:
        return
    regular = _find_font(settings.PDF_FONT_REGULAR, settings.PDF_FONT_DIR, "DejaVuSans.ttf")
    if regular is None:
        regular = _find_font("", settings.PDF_FONT_DIR, "LiberationSans-Regular.ttf")
    bold = _find_font(settings.PDF_FONT_BOLD, settings.PDF_FONT_DIR, "DejaVuSans-Bold.ttf")
    if bold is None:
        bold = _find_font("", settings.PDF_FONT_DIR, "LiberationSans-Bold.ttf")
    if regular is None:
        raise RuntimeError("no cyrillic font found; install fonts-dejavu-core")
    if bold is None:
        bold = regular
    pdfmetrics.registerFont(TTFont("PlazmaSans", str(regular)))
    pdfmetrics.registerFont(TTFont("PlazmaSans-Bold", str(bold)))
    _FONTS_READY = True


def render_invoice_pdf(snapshot):
    _ensure_fonts()
    buffer = BytesIO()
    invoice_number = snapshot.get("invoiceNumber", "")
    order_number = snapshot.get("orderNumber", "")
    kind = snapshot.get("kind", "full")
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"Демо-счёт {invoice_number}",
        author="plazma",
    )

    title_style = ParagraphStyle(
        "PlazmaTitle",
        fontName="PlazmaSans-Bold",
        fontSize=18,
        leading=22,
        textColor=colors.HexColor("#111827"),
        spaceAfter=3,
    )
    sub_style = ParagraphStyle(
        "PlazmaSub",
        fontName="PlazmaSans",
        fontSize=10.5,
        leading=14,
        textColor=colors.HexColor("#374151"),
        spaceAfter=8,
    )
    warning_style = ParagraphStyle(
        "PlazmaWarning",
        fontName="PlazmaSans-Bold",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#92400e"),
        backColor=colors.HexColor("#fffbeb"),
        borderColor=colors.HexColor("#f59e0b"),
        borderWidth=0.8,
        borderPadding=5,
        spaceBefore=4,
        spaceAfter=10,
    )
    body_style = ParagraphStyle(
        "PlazmaBody",
        fontName="PlazmaSans",
        fontSize=9,
        leading=12.5,
        textColor=colors.HexColor("#111827"),
    )
    cell_style = ParagraphStyle(
        "PlazmaCell",
        fontName="PlazmaSans",
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#111827"),
    )
    note_style = ParagraphStyle(
        "PlazmaNote",
        fontName="PlazmaSans",
        fontSize=8.2,
        leading=11,
        textColor=colors.HexColor("#374151"),
        spaceAfter=3,
    )
    footer_style = ParagraphStyle(
        "PlazmaFooter",
        fontName="PlazmaSans",
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#6b7280"),
        spaceBefore=12,
    )
    total_style = ParagraphStyle(
        "PlazmaTotal",
        fontName="PlazmaSans-Bold",
        fontSize=13,
        leading=17,
        alignment=2,
        textColor=colors.HexColor("#111827"),
        spaceBefore=10,
        spaceAfter=6,
    )

    story = []
    story.append(Paragraph("ДЕМО-СЧЁТ", title_style))
    story.append(Paragraph(escape(f"{invoice_number} / Заявка №{order_number}"), sub_style))
    story.append(Paragraph("ВЫМЫШЛЕННЫЕ ДАННЫЕ. НЕ ДЛЯ РЕАЛЬНЫХ ПЛАТЕЖЕЙ.", warning_style))

    payer = snapshot.get("payer", {})
    story.append(Paragraph("Поставщик: ООО Демо поставщик (вымышленная организация).", body_style))
    story.append(Paragraph(escape(f"Плательщик: {payer.get('name', '')}"), body_style))
    story.append(Paragraph(escape(f"ИНН {payer.get('inn', '')} / КПП {payer.get('kpp', '')}"), body_style))
    story.append(Paragraph(escape(f"{payer.get('address', '')} / {payer.get('email', '')}"), body_style))
    story.append(Paragraph("Банковские реквизиты не указаны: это демо-документ.", body_style))
    story.append(Spacer(1, 8))

    header = [
        Paragraph("№", cell_style),
        Paragraph("Товар поставщика", cell_style),
        Paragraph("Кол-во", cell_style),
        Paragraph("Цена, руб.", cell_style),
        Paragraph("Сумма, руб.", cell_style),
    ]
    data = [header]
    for item in snapshot.get("items", []):
        data.append(
            [
                Paragraph(str(item.get("id", "")), cell_style),
                Paragraph(escape(str(item.get("supplierName") or item.get("clientName") or "")), cell_style),
                Paragraph(escape(f"{item.get('quantity', '')} {item.get('unit', '')}"), cell_style),
                Paragraph(escape(format_amount(item.get("unitPriceKopecks"))), cell_style),
                Paragraph(escape(format_amount(item.get("lineTotalKopecks"))), cell_style),
            ]
        )
    table = Table(data, colWidths=[22, 238, 56, 92, 102], repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (3, 1), (4, -1), "RIGHT"),
                ("ALIGN", (0, 0), (0, -1), "LEFT"),
                ("LINEBELOW", (0, 0), (-1, 0), 1.2, colors.HexColor("#111827")),
                ("LINEBELOW", (0, 1), (-1, -1), 0.5, colors.HexColor("#e5e7eb")),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(table)
    story.append(Paragraph(escape(f"Итого к оплате: {format_kopecks(snapshot.get('totalKopecks'))}"), total_style))

    matched_count = snapshot.get("matchedCount", 0)
    total_count = snapshot.get("totalCount", 0)
    pending = snapshot.get("pendingLineNos") or []
    if kind == "preliminary":
        story.append(Paragraph(escape(f"Предварительный счёт: включены {matched_count} из {total_count} позиций."), note_style))
    else:
        story.append(Paragraph(escape(f"Демо-режим: в счёт включены {matched_count} позиций."), note_style))
    if pending:
        joined = ", ".join(str(value) for value in pending)
        story.append(Paragraph(escape(f"Позиции {joined} ожидают подбора и не включены в итог."), note_style))
    story.append(Paragraph("Демо-сумма; отдельное начисление НДС не предусмотрено.", note_style))
    story.append(Paragraph("Демо-документ / Вымышленные реквизиты / Не для реальных платежей.", note_style))
    story.append(Paragraph("Сформировано для демо-прототипа plazma. Не является платёжным документом.", footer_style))

    doc.build(story)
    return buffer.getvalue()
