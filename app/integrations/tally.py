"""
Tally ERP integration via Tally XML Gateway.
Tally exposes a local HTTP server (default port 9000) that accepts XML requests.
Replace mock responses with real XML payloads when Tally is available.
"""
import httpx
from app.core.logging import logger


class TallyClient:
    def __init__(self, host: str = "localhost", port: int = 9000):
        self.base_url = f"http://{host}:{port}"

    async def _post_xml(self, xml_body: str) -> str:
        """Send XML request to Tally gateway."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    self.base_url,
                    content=xml_body,
                    headers={"Content-Type": "application/xml"},
                )
                return resp.text
        except Exception as e:
            logger.error(f"Tally connection failed: {e}")
            return ""

    async def get_ledger_list(self, company_name: str) -> list:
        """Fetch ledger list from Tally company."""
        logger.warning(f"[TALLY MOCK] get_ledger_list company={company_name}")
        return [
            {"name": "Sales Account", "group": "Sales Accounts"},
            {"name": "Purchase Account", "group": "Purchase Accounts"},
            {"name": "Cash", "group": "Cash-in-Hand"},
        ]

    async def create_voucher(self, voucher_data: dict) -> dict:
        """Push a voucher (invoice/payment) to Tally."""
        logger.warning(f"[TALLY MOCK] create_voucher type={voucher_data.get('type')}")
        return {"status": "success", "voucher_number": "MOCK-001", "message": "Voucher created in Tally"}

    async def sync_invoice(self, invoice_number: str, amount: float, client_name: str) -> dict:
        """Sync an invoice to Tally as a sales voucher."""
        logger.warning(f"[TALLY MOCK] sync_invoice {invoice_number}")
        return {"synced": True, "tally_voucher": f"SV-{invoice_number}"}


def generate_tally_xml(tenant, invoices: list, clients_map: dict) -> str:
    """
    Generate Tally-compatible XML for invoice export.
    Format: TALLYMESSAGE with VOUCHER entries for each invoice.
    """
    from xml.etree.ElementTree import Element, SubElement, tostring
    import xml.etree.ElementTree as ET
    from datetime import datetime

    def _tally_date(dt) -> str:
        if dt:
            return dt.strftime("%Y%m%d")
        return datetime.now().strftime("%Y%m%d")

    root = Element("ENVELOPE")
    header = SubElement(root, "HEADER")
    SubElement(header, "TALLYREQUEST").text = "Import Data"

    body = SubElement(root, "BODY")
    import_data = SubElement(body, "IMPORTDATA")
    request_desc = SubElement(import_data, "REQUESTDESC")
    SubElement(request_desc, "REPORTNAME").text = "Vouchers"
    SubElement(request_desc, "STATICVARIABLES")

    request_data = SubElement(import_data, "REQUESTDATA")

    for invoice in invoices:
        client = clients_map.get(str(invoice.client_id))
        client_name = client.display_name if client else "Unknown"

        msg = SubElement(request_data, "TALLYMESSAGE", attrib={"xmlns:UDF": "TallyUDF"})
        voucher = SubElement(msg, "VOUCHER", attrib={
            "VCHTYPE": "Sales",
            "ACTION": "Create",
            "OBJVIEW": "Invoice Voucher View",
        })
        SubElement(voucher, "DATE").text = _tally_date(invoice.issue_date)
        SubElement(voucher, "VOUCHERTYPENAME").text = "Sales"
        SubElement(voucher, "VOUCHERNUMBER").text = invoice.invoice_number
        SubElement(voucher, "PARTYLEDGERNAME").text = client_name
        SubElement(voucher, "NARRATION").text = f"Invoice {invoice.invoice_number} for {client_name}"

        # Debit entry (party)
        debit = SubElement(voucher, "ALLLEDGERENTRIES.LIST")
        SubElement(debit, "LEDGERNAME").text = client_name
        SubElement(debit, "ISDEEMEDPOSITIVE").text = "Yes"
        SubElement(debit, "AMOUNT").text = f"-{float(invoice.total_amount):.2f}"

        # Credit entry (sales)
        credit = SubElement(voucher, "ALLLEDGERENTRIES.LIST")
        SubElement(credit, "LEDGERNAME").text = "Sales Account"
        SubElement(credit, "ISDEEMEDPOSITIVE").text = "No"
        SubElement(credit, "AMOUNT").text = f"{float(invoice.subtotal):.2f}"

        if float(invoice.tax_amount) > 0:
            tax_entry = SubElement(voucher, "ALLLEDGERENTRIES.LIST")
            SubElement(tax_entry, "LEDGERNAME").text = "GST"
            SubElement(tax_entry, "ISDEEMEDPOSITIVE").text = "No"
            SubElement(tax_entry, "AMOUNT").text = f"{float(invoice.tax_amount):.2f}"

    xml_str = ET.tostring(root, encoding="unicode", xml_declaration=False)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{xml_str}'
