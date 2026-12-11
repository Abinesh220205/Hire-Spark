"""PDF receipts and report documents (reportlab)."""
import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def money(paise: int, currency: str = "INR") -> str:
    sym = "Rs." if currency == "INR" else currency + " "
    return f"{sym} {paise / 100:,.2f}"


def receipt_pdf(*, invoice_no: str, issued: datetime | None, buyer: str, email: str, company: str | None, title: str, amount_paise: int,
                currency: str, payment_id: str | None, gateway: str, seller: str, gstin: str | None, address: str | None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=18 * mm, title=f"Receipt {invoice_no}")
    st = getSampleStyleSheet()
    gst_base = round(amount_paise / 1.18)
    rows = [["Description", "Amount"], [title, money(amount_paise, currency)]]
    info = [Paragraph(f"<b>{seller}</b>", st["Title"])]
    if address:
        info.append(Paragraph(address, st["Normal"]))
    if gstin:
        info.append(Paragraph(f"GSTIN: {gstin}", st["Normal"]))
    info += [Spacer(1, 8), Paragraph("<b>Payment receipt</b>", st["Heading2"]),
             Paragraph(f"Receipt no: <b>{invoice_no}</b><br/>Date: {issued:%d %b %Y} <br/>Payment ref: {payment_id or '-'} ({gateway})"
                       + ("<br/><font color='#B45309'>TEST MODE: no real payment was made</font>" if gateway == "test" else ""), st["Normal"]),
             Spacer(1, 8), Paragraph(f"Billed to: <b>{buyer}</b><br/>{email}" + (f"<br/>{company}" if company else ""), st["Normal"]), Spacer(1, 14)]
    t = Table(rows, colWidths=[110 * mm, 50 * mm])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                           ("ALIGN", (1, 0), (1, -1), "RIGHT"), ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")), ("PADDING", (0, 0), (-1, -1), 7)]))
    info += [t, Spacer(1, 8), Paragraph(f"Includes 18% GST: taxable value {money(gst_base, currency)}, GST {money(amount_paise - gst_base, currency)}.", st["Normal"]),
             Spacer(1, 4), Paragraph(f"<b>Total paid: {money(amount_paise, currency)}</b>", st["Heading3"])]
    doc.build(info)
    return buf.getvalue()


def table_pdf(title: str, subtitle: str, headers: list[str], rows: list[list], widths: list[float] | None = None) -> bytes:
    """A landscape A4 table report with a header band."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=12 * mm, rightMargin=12 * mm, topMargin=12 * mm, bottomMargin=12 * mm, title=title)
    st = getSampleStyleSheet()
    cell = st["BodyText"]
    cell.fontSize = 8
    cell.leading = 10
    data = [headers] + [[Paragraph(str(c if c is not None else "-"), cell) for c in r] for r in rows]
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#111827")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("FONTSIZE", (0, 0), (-1, 0), 8),
                           ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F4F6")]), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D1D5DB")),
                           ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    doc.build([Paragraph(title, st["Title"]), Paragraph(subtitle, st["Normal"]), Spacer(1, 8), t])
    return buf.getvalue()
