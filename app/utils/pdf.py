"""
PDF generation using ReportLab.
Generates invoice and receipt PDFs — returns bytes.
"""
from io import BytesIO
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_RIGHT, TA_CENTER, TA_LEFT


PRIMARY = colors.HexColor("#4F46E5")
LIGHT_BG = colors.HexColor("#F8F7FF")
GRAY = colors.HexColor("#6B7280")
DARK = colors.HexColor("#111827")
GREEN = colors.HexColor("#059669")
RED = colors.HexColor("#DC2626")


def _styles():
    s = getSampleStyleSheet()
    s.add(ParagraphStyle("Title2", parent=s["Title"], textColor=PRIMARY, fontSize=22, spaceAfter=2))
    s.add(ParagraphStyle("Sub", parent=s["Normal"], textColor=GRAY, fontSize=9))
    s.add(ParagraphStyle("Bold", parent=s["Normal"], fontName="Helvetica-Bold", fontSize=10))
    s.add(ParagraphStyle("Right", parent=s["Normal"], alignment=TA_RIGHT, fontSize=10))
    s.add(ParagraphStyle("RightBold", parent=s["Normal"], alignment=TA_RIGHT, fontName="Helvetica-Bold", fontSize=11))
    s.add(ParagraphStyle("Center", parent=s["Normal"], alignment=TA_CENTER, fontSize=9, textColor=GRAY))
    return s


def generate_invoice_pdf(invoice: dict, line_items: list, tenant: dict, client: dict) -> bytes:
    """
    Generate a professional invoice PDF.
    invoice: {invoice_number, status, issue_date, due_date, subtotal, tax_amount, discount_amount, total_amount, paid_amount, currency, notes, terms}
    line_items: [{description, quantity, unit_price, tax_rate, amount}]
    tenant: {name, email, phone, address, gstin}
    client: {display_name, email, phone, address, gstin, pan}
    """
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=15*mm, rightMargin=15*mm,
                            topMargin=15*mm, bottomMargin=15*mm)
    s = _styles()
    story = []

    # ── Header ────────────────────────────────────────────────────────────────
    header_data = [
        [Paragraph(tenant.get("name", "Your Firm"), s["Title2"]),
         Paragraph(f"<b>INVOICE</b>", ParagraphStyle("INV", parent=s["Normal"],
                   fontSize=28, textColor=PRIMARY, alignment=TA_RIGHT))],
        [Paragraph(f"{tenant.get('email','')}<br/>{tenant.get('phone','')}<br/>{tenant.get('address','')}", s["Sub"]),
         Paragraph(f"<b>#{invoice.get('invoice_number','')}</b>", ParagraphStyle("INum", parent=s["Normal"],
                   fontSize=12, alignment=TA_RIGHT, textColor=DARK))],
    ]
    header_table = Table(header_data, colWidths=[95*mm, 85*mm])
    header_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 4*mm))
    story.append(HRFlowable(width="100%", thickness=2, color=PRIMARY))
    story.append(Spacer(1, 4*mm))

    # ── Bill To + Invoice Details ─────────────────────────────────────────────
    status = invoice.get("status", "").upper()
    status_hex = "#059669" if status == "PAID" else ("#DC2626" if status == "OVERDUE" else "#4F46E5")
    details_data = [
        [Paragraph("<b>BILL TO</b>", ParagraphStyle("LabelGray", parent=s["Normal"], textColor=GRAY, fontSize=8)),
         Paragraph("<b>INVOICE DETAILS</b>", ParagraphStyle("LabelGray2", parent=s["Normal"], textColor=GRAY, fontSize=8))],
        [Paragraph(f"<b>{client.get('display_name','')}</b>", s["Bold"]),
         Paragraph(f"Issue Date: <b>{invoice.get('issue_date','')}</b>", s["Normal"])],
        [Paragraph(client.get("email") or "", s["Sub"]),
         Paragraph(f"Due Date: <b>{invoice.get('due_date','N/A')}</b>", s["Normal"])],
        [Paragraph(client.get("phone") or "", s["Sub"]),
         Paragraph(f"Status: <font color='{status_hex}'><b>{status}</b></font>", s["Normal"])],
        [Paragraph(f"GSTIN: {client.get('gstin') or 'N/A'}", s["Sub"]),
         Paragraph(f"Currency: <b>{invoice.get('currency','INR')}</b>", s["Normal"])],
    ]
    details_table = Table(details_data, colWidths=[95*mm, 85*mm])
    details_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(details_table)
    story.append(Spacer(1, 6*mm))

    # ── Line Items ────────────────────────────────────────────────────────────
    currency = invoice.get("currency", "INR")
    li_header = ["#", "Description", "Qty", "Unit Price", "Tax %", "Amount"]
    li_rows = [li_header]
    for i, item in enumerate(line_items, 1):
        li_rows.append([
            str(i),
            item.get("description", ""),
            str(item.get("quantity", 1)),
            f"{currency} {float(item.get('unit_price', 0)):,.2f}",
            f"{float(item.get('tax_rate', 0)):.1f}%",
            f"{currency} {float(item.get('amount', 0)):,.2f}",
        ])

    li_table = Table(li_rows, colWidths=[10*mm, 70*mm, 15*mm, 30*mm, 20*mm, 35*mm])
    li_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("ALIGN", (2, 0), (-1, -1), "RIGHT"),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
        ("FONTSIZE", (0, 1), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(li_table)
    story.append(Spacer(1, 6*mm))

    # ── Totals ────────────────────────────────────────────────────────────────
    subtotal = float(invoice.get("subtotal", 0))
    tax = float(invoice.get("tax_amount", 0))
    discount = float(invoice.get("discount_amount", 0))
    total = float(invoice.get("total_amount", 0))
    paid = float(invoice.get("paid_amount", 0))
    balance = total - paid

    # GST breakdown (CGST/SGST for intra-state, IGST for inter-state)
    cgst = float(invoice.get("cgst_amount", 0))
    sgst = float(invoice.get("sgst_amount", 0))
    igst = float(invoice.get("igst_amount", 0))
    supply_type = invoice.get("supply_type", "intra")  # "intra" or "inter"

    totals_data = [["", "Subtotal:", f"{currency} {subtotal:,.2f}"]]
    if supply_type == "inter" and igst > 0:
        totals_data.append(["", "IGST:", f"{currency} {igst:,.2f}"])
    elif cgst > 0 or sgst > 0:
        totals_data.append(["", "CGST:", f"{currency} {cgst:,.2f}"])
        totals_data.append(["", "SGST:", f"{currency} {sgst:,.2f}"])
    else:
        totals_data.append(["", "Tax:", f"{currency} {tax:,.2f}"])
    totals_data += [
        ["", "Discount:", f"- {currency} {discount:,.2f}"],
        ["", "TOTAL:", f"{currency} {total:,.2f}"],
        ["", "Paid:", f"{currency} {paid:,.2f}"],
        ["", "BALANCE DUE:", f"{currency} {balance:,.2f}"],
    ]
    total_row_idx = len(totals_data) - 3
    balance_row_idx = len(totals_data) - 1
    totals_table = Table(totals_data, colWidths=[110*mm, 40*mm, 30*mm])
    totals_table.setStyle(TableStyle([
        ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (1, 0), (-1, total_row_idx - 1), GRAY),
        ("FONTNAME", (1, total_row_idx), (-1, total_row_idx), "Helvetica-Bold"),
        ("FONTNAME", (1, balance_row_idx), (-1, balance_row_idx), "Helvetica-Bold"),
        ("TEXTCOLOR", (1, total_row_idx), (-1, total_row_idx), DARK),
        ("TEXTCOLOR", (1, balance_row_idx), (-1, balance_row_idx), RED if balance > 0 else GREEN),
        ("FONTSIZE", (1, total_row_idx), (-1, total_row_idx), 11),
        ("FONTSIZE", (1, balance_row_idx), (-1, balance_row_idx), 11),
        ("LINEABOVE", (1, total_row_idx), (-1, total_row_idx), 1, PRIMARY),
        ("LINEABOVE", (1, balance_row_idx), (-1, balance_row_idx), 1, colors.HexColor("#E5E7EB")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(totals_table)

    # ── Notes / Terms ─────────────────────────────────────────────────────────
    if invoice.get("notes"):
        story.append(Spacer(1, 6*mm))
        story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#E5E7EB")))
        story.append(Spacer(1, 3*mm))
        story.append(Paragraph("<b>Notes</b>", s["Bold"]))
        story.append(Paragraph(invoice["notes"], s["Sub"]))

    if invoice.get("terms"):
        story.append(Spacer(1, 3*mm))
        story.append(Paragraph("<b>Terms & Conditions</b>", s["Bold"]))
        story.append(Paragraph(invoice["terms"], s["Sub"]))

    # ── Footer ────────────────────────────────────────────────────────────────
    story.append(Spacer(1, 8*mm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#E5E7EB")))
    story.append(Spacer(1, 2*mm))
    story.append(Paragraph("Thank you for your business!", s["Center"]))
    if tenant.get("gstin"):
        story.append(Paragraph(f"GSTIN: {tenant['gstin']}", s["Center"]))

    doc.build(story)
    return buf.getvalue()


def generate_receipt_pdf(receipt: dict, payment: dict, invoice: dict, tenant: dict, client: dict) -> bytes:
    """Generate a payment receipt PDF."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=20*mm, rightMargin=20*mm,
                            topMargin=20*mm, bottomMargin=20*mm)
    s = _styles()
    story = []

    story.append(Paragraph(tenant.get("name", "Your Firm"), s["Title2"]))
    story.append(Paragraph("PAYMENT RECEIPT", ParagraphStyle("RH", parent=s["Normal"],
                 fontSize=18, textColor=PRIMARY, spaceAfter=4)))
    story.append(HRFlowable(width="100%", thickness=2, color=PRIMARY))
    story.append(Spacer(1, 6*mm))

    data = [
        ["Receipt Number:", receipt.get("receipt_number", "")],
        ["Date:", receipt.get("issued_at", "")],
        ["Client:", client.get("display_name", "")],
        ["Invoice Number:", invoice.get("invoice_number", "")],
        ["Payment Method:", payment.get("payment_method", "").replace("_", " ").title()],
        ["Amount Paid:", f"{receipt.get('currency','INR')} {float(receipt.get('amount',0)):,.2f}"],
    ]
    t = Table(data, colWidths=[60*mm, 110*mm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, LIGHT_BG]),
        ("TEXTCOLOR", (0, 5), (-1, 5), GREEN),
        ("FONTNAME", (0, 5), (-1, 5), "Helvetica-Bold"),
        ("FONTSIZE", (0, 5), (-1, 5), 12),
    ]))
    story.append(t)
    story.append(Spacer(1, 8*mm))
    story.append(Paragraph("✓ Payment received successfully", ParagraphStyle(
        "OK", parent=s["Normal"], textColor=GREEN, fontSize=12, fontName="Helvetica-Bold")))
    story.append(Spacer(1, 6*mm))
    story.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#E5E7EB")))
    story.append(Spacer(1, 3*mm))
    story.append(Paragraph("This is a computer-generated receipt and does not require a signature.", s["Center"]))

    doc.build(story)
    return buf.getvalue()


def generate_compliance_report_pdf(items: list) -> bytes:
    """Generate a compliance report PDF."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
                            leftMargin=15*mm, rightMargin=15*mm,
                            topMargin=15*mm, bottomMargin=15*mm)
    s = _styles()
    story = []

    story.append(Paragraph("Compliance Report", s["Title2"]))
    story.append(Paragraph(f"Generated: {datetime.now().strftime('%d %b %Y')}", s["Sub"]))
    story.append(Spacer(1, 6*mm))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY))
    story.append(Spacer(1, 4*mm))

    if not items:
        story.append(Paragraph("No compliance items found.", s["Normal"]))
    else:
        header = ["#", "Title", "Type", "Status", "Due Date"]
        rows = [header]
        for i, item in enumerate(items, 1):
            status = str(item.status).upper() if item.status else ""
            due = item.due_date.strftime("%d %b %Y") if item.due_date else "—"
            rows.append([str(i), str(item.title), str(item.form_type or ""), status, due])

        t = Table(rows, colWidths=[10*mm, 80*mm, 35*mm, 30*mm, 25*mm])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
        ]))
        story.append(t)

    doc.build(story)
    return buf.getvalue()
