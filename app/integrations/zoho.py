"""
Zoho Books integration via Zoho Books API v3.
Docs: https://www.zoho.com/books/api/v3/
Replace mock responses with live API calls after OAuth2 setup.
"""
import httpx
from app.core.config import settings
from app.core.logging import logger


class ZohoClient:
    BASE_URL = "https://www.zohoapis.in/books/v3"

    def __init__(self, access_token: str = "", organization_id: str = ""):
        self.access_token = access_token
        self.organization_id = organization_id
        self.headers = {
            "Authorization": f"Zoho-oauthtoken {access_token}",
            "Content-Type": "application/json",
        }

    async def create_contact(self, contact_data: dict) -> dict:
        """Create a contact (client) in Zoho Books."""
        if not self.access_token:
            logger.warning("[ZOHO MOCK] create_contact")
            return {"contact_id": "mock_contact_id", "contact_name": contact_data.get("contact_name")}
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/contacts",
                json=contact_data,
                headers=self.headers,
                params={"organization_id": self.organization_id},
            )
            resp.raise_for_status()
            return resp.json().get("contact", {})

    async def create_invoice(self, invoice_data: dict) -> dict:
        """Push an invoice to Zoho Books."""
        if not self.access_token:
            logger.warning("[ZOHO MOCK] create_invoice")
            return {"invoice_id": "mock_invoice_id", "invoice_number": invoice_data.get("invoice_number")}
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/invoices",
                json=invoice_data,
                headers=self.headers,
                params={"organization_id": self.organization_id},
            )
            resp.raise_for_status()
            return resp.json().get("invoice", {})

    async def get_payment_list(self) -> list:
        """Fetch recent payments from Zoho Books."""
        logger.warning("[ZOHO MOCK] get_payment_list")
        return []
