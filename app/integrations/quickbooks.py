"""QuickBooks Online integration — SOW Third-Party Integrations."""
import httpx
from app.core.config import settings
from app.core.logging import logger


class QuickBooksClient:
    BASE_URL = "https://quickbooks.api.intuit.com/v3/company"

    def __init__(self):
        self.client_id = getattr(settings, "QUICKBOOKS_CLIENT_ID", "")
        self.client_secret = getattr(settings, "QUICKBOOKS_CLIENT_SECRET", "")
        self.realm_id = getattr(settings, "QUICKBOOKS_REALM_ID", "")
        self.access_token = getattr(settings, "QUICKBOOKS_ACCESS_TOKEN", "")

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    async def create_invoice(self, invoice_data: dict) -> dict:
        if not self.access_token:
            logger.warning("[QUICKBOOKS MOCK] create_invoice")
            return {"Invoice": {"Id": "mock_qb_invoice_id", **invoice_data}}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/{self.realm_id}/invoice",
                json=invoice_data,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def create_customer(self, customer_data: dict) -> dict:
        if not self.access_token:
            logger.warning("[QUICKBOOKS MOCK] create_customer")
            return {"Customer": {"Id": "mock_qb_customer_id", **customer_data}}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/{self.realm_id}/customer",
                json=customer_data,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def sync_payment(self, payment_data: dict) -> dict:
        if not self.access_token:
            logger.warning("[QUICKBOOKS MOCK] sync_payment")
            return {"Payment": {"Id": "mock_qb_payment_id"}}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/{self.realm_id}/payment",
                json=payment_data,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()
