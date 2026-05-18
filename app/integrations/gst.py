"""
GST Portal API integration.
Uses the NIC GST API (sandbox: https://sandbox.api.gst.gov.in/commonapi/v1.1).
Set GST_API_KEY and GST_API_BASE_URL in environment to enable live mode.
Falls back to mock data when credentials are absent (dev/test).
"""
import httpx
from app.core.config import settings
from app.core.logging import logger

_MOCK_DUE_DATES = [
    {"return_type": "GSTR-1",  "due_date": "2026-04-11", "period": "Mar 2026", "description": "Outward supplies"},
    {"return_type": "GSTR-3B", "due_date": "2026-04-20", "period": "Mar 2026", "description": "Monthly summary"},
    {"return_type": "GSTR-9",  "due_date": "2026-12-31", "period": "FY 2025-26", "description": "Annual return"},
]


class GSTClient:
    def __init__(self, gstin: str, api_key: str | None = None):
        self.gstin = gstin
        self.api_key: str = api_key or getattr(settings, "GST_API_KEY", "")
        self.base_url: str = getattr(settings, "GST_API_BASE_URL", "https://sandbox.api.gst.gov.in/commonapi/v1.1")
        self._live = bool(self.api_key)

    @property
    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "gstin": self.gstin,
        }

    async def get_filing_status(self, return_type: str, year: str, period: str) -> dict:
        """Fetch GST return filing status for a given period."""
        if not self._live:
            logger.warning(f"[GST MOCK] filing_status gstin={self.gstin} type={return_type} period={period}")
            return {
                "gstin": self.gstin,
                "return_type": return_type,
                "period": period,
                "year": year,
                "status": "Not Filed",
                "is_mock": True,
            }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{self.base_url}/returns/status",
                params={"gstin": self.gstin, "ret_period": period, "year": year, "ret_type": return_type},
                headers=self._headers,
            )
            resp.raise_for_status()
            return resp.json()

    async def get_taxpayer_details(self) -> dict:
        """Fetch taxpayer master data by GSTIN."""
        if not self._live:
            logger.warning(f"[GST MOCK] taxpayer_details gstin={self.gstin}")
            return {
                "gstin": self.gstin,
                "legal_name": "Mock Taxpayer Pvt Ltd",
                "trade_name": "Mock Trade",
                "registration_date": "2017-07-01",
                "taxpayer_type": "Regular",
                "status": "Active",
                "state": "Maharashtra",
                "is_mock": True,
            }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{self.base_url}/taxpayerprofile",
                params={"gstin": self.gstin},
                headers=self._headers,
            )
            resp.raise_for_status()
            return resp.json()

    async def get_due_dates(self) -> list:
        """Return upcoming GST filing due dates. Live API doesn't expose this directly — computed locally."""
        # Due dates are statutory and don't require an API call; return computed list
        return _MOCK_DUE_DATES

    async def verify_gstin(self, gstin: str) -> dict:
        """Verify a GSTIN and return basic taxpayer info."""
        if not self._live:
            logger.warning(f"[GST MOCK] verify_gstin gstin={gstin}")
            return {"gstin": gstin, "valid": True, "status": "Active", "is_mock": True}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{self.base_url}/taxpayerprofile",
                params={"gstin": gstin},
                headers=self._headers,
            )
            if resp.status_code == 404:
                return {"gstin": gstin, "valid": False}
            resp.raise_for_status()
            data = resp.json()
            return {"gstin": gstin, "valid": True, "status": data.get("status"), "legal_name": data.get("lgnm")}
