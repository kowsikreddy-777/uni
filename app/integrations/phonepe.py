"""
PhonePe Payment Gateway integration.
Docs: https://developer.phonepe.com/v1/reference/pay-api
"""
import hashlib
import base64
import json
import httpx
from app.core.logging import logger


class PhonePeClient:
    BASE_URL = "https://api.phonepe.com/apis/hermes"
    UAT_URL = "https://api-preprod.phonepe.com/apis/pg-sandbox"

    def __init__(
        self,
        merchant_id: str = "",
        salt_key: str = "",
        salt_index: int = 1,
        sandbox: bool = True,
    ):
        self.merchant_id = merchant_id
        self.salt_key = salt_key
        self.salt_index = salt_index
        self.base_url = self.UAT_URL if sandbox else self.BASE_URL

    def _checksum(self, payload_b64: str, endpoint: str) -> str:
        """Compute X-VERIFY header: SHA256(base64_payload + endpoint + salt_key) + ### + salt_index"""
        raw = payload_b64 + endpoint + self.salt_key
        sha = hashlib.sha256(raw.encode()).hexdigest()
        return f"{sha}###{self.salt_index}"

    async def create_order(
        self,
        amount: int,          # in paise
        merchant_transaction_id: str,
        redirect_url: str = "",
        callback_url: str = "",
        mobile_number: str = "",
    ) -> dict:
        """Initiate a PhonePe payment. Returns redirectUrl for checkout."""
        endpoint = "/pg/v1/pay"
        payload = {
            "merchantId": self.merchant_id,
            "merchantTransactionId": merchant_transaction_id,
            "amount": amount,
            "redirectUrl": redirect_url,
            "redirectMode": "REDIRECT",
            "callbackUrl": callback_url,
            "mobileNumber": mobile_number,
            "paymentInstrument": {"type": "PAY_PAGE"},
        }
        payload_b64 = base64.b64encode(json.dumps(payload).encode()).decode()
        checksum = self._checksum(payload_b64, endpoint)

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(
                    f"{self.base_url}{endpoint}",
                    json={"request": payload_b64},
                    headers={
                        "Content-Type": "application/json",
                        "X-VERIFY": checksum,
                    },
                )
                data = resp.json()
                if data.get("success"):
                    redirect = (
                        data.get("data", {})
                        .get("instrumentResponse", {})
                        .get("redirectInfo", {})
                        .get("url", "")
                    )
                    return {
                        "success": True,
                        "merchant_transaction_id": merchant_transaction_id,
                        "redirect_url": redirect,
                        "raw": data,
                    }
                return {"success": False, "error": data.get("message", "PhonePe order failed"), "raw": data}
        except Exception as e:
            logger.error(f"PhonePe create_order failed: {e}")
            return {"success": False, "error": str(e)}

    async def verify_payment(self, merchant_transaction_id: str) -> dict:
        """Check payment status by merchant transaction ID."""
        endpoint = f"/pg/v1/status/{self.merchant_id}/{merchant_transaction_id}"
        checksum = self._checksum("", endpoint)

        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.get(
                    f"{self.base_url}{endpoint}",
                    headers={
                        "Content-Type": "application/json",
                        "X-VERIFY": checksum,
                        "X-MERCHANT-ID": self.merchant_id,
                    },
                )
                data = resp.json()
                return {
                    "success": data.get("success", False),
                    "status": data.get("code", "UNKNOWN"),
                    "transaction_id": merchant_transaction_id,
                    "raw": data,
                }
        except Exception as e:
            logger.error(f"PhonePe verify_payment failed: {e}")
            return {"success": False, "error": str(e)}
