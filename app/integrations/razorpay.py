import httpx
from app.core.config import settings
from app.core.logging import logger


class RazorpayClient:
    BASE_URL = "https://api.razorpay.com/v1"

    def __init__(self, tenant_id: str | None = None):
        self.tenant_id = tenant_id
        self.auth = (settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET)
        self._keys_resolved = False

    async def _resolve_keys(self):
        if self._keys_resolved or not self.tenant_id:
            return
        try:
            from app.db.session import AsyncSessionLocal
            from app.models.integration import TenantIntegration
            from app.utils.encryption import decrypt
            from sqlalchemy import select
            async with AsyncSessionLocal() as db:
                stmt = select(TenantIntegration).where(
                    TenantIntegration.tenant_id == self.tenant_id,
                    TenantIntegration.name == "razorpay",
                    TenantIntegration.is_deleted == False,
                )
                integ = (await db.execute(stmt)).scalar_one_or_none()
                if integ and integ.api_key and integ.api_secret:
                    key = decrypt(integ.api_key)
                    secret = decrypt(integ.api_secret)
                    if key and secret:
                        self.auth = (key, secret)
                        logger.info(f"Using tenant-specific Razorpay keys for {self.tenant_id}")
        except Exception as e:
            logger.warning(f"Failed to resolve Razorpay keys for tenant {self.tenant_id}: {e}")
        self._keys_resolved = True

    async def create_order(self, amount: int, currency: str = "INR", receipt: str = "") -> dict:
        """amount in paise (smallest unit)."""
        await self._resolve_keys()
        if not self.auth[0]:
            logger.warning("[RAZORPAY MOCK] create_order")
            return {"id": "mock_order_id", "amount": amount, "currency": currency}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/orders",
                json={"amount": amount, "currency": currency, "receipt": receipt},
                auth=self.auth,
            )
            resp.raise_for_status()
            return resp.json()

    async def create_payment_link(self, amount: int, currency: str, description: str, reference_id: str) -> dict:
        await self._resolve_keys()
        if not self.auth[0]:
            logger.warning("[RAZORPAY MOCK] create_payment_link")
            return {"id": "mock_link_id", "short_url": "https://rzp.io/mock"}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/payment_links",
                json={
                    "amount": amount,
                    "currency": currency,
                    "description": description,
                    "reference_id": reference_id,
                    "notify": {"sms": True, "email": True},
                    "reminder_enable": True,
                },
                auth=self.auth,
            )
            resp.raise_for_status()
            return resp.json()

    async def verify_payment(self, order_id: str, payment_id: str, signature: str) -> bool:
        import hmac
        import hashlib
        expected = hmac.new(
            settings.RAZORPAY_KEY_SECRET.encode(),
            f"{order_id}|{payment_id}".encode(),
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
