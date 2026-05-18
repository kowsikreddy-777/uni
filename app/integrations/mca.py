"""
MCA (Ministry of Corporate Affairs) V3 API integration.
Set MCA_API_KEY and MCA_API_BASE_URL in environment to enable live mode.
Falls back to mock data when credentials are absent (dev/test).

MCA V3 API docs: https://www.mca.gov.in/content/mca/global/en/mca/master-data/MDS.html
"""
import httpx
from app.core.config import settings
from app.core.logging import logger


class MCAClient:
    def __init__(self, api_key: str | None = None):
        self.api_key: str = api_key or getattr(settings, "MCA_API_KEY", "")
        self.base_url: str = getattr(settings, "MCA_API_BASE_URL", "https://api.mca.gov.in/v3")
        self._live = bool(self.api_key)

    @property
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

    async def get_company_details(self, cin: str) -> dict:
        """Fetch company master data by CIN."""
        if not self._live:
            logger.warning(f"[MCA MOCK] get_company_details CIN={cin}")
            return {
                "cin": cin,
                "company_name": "Mock Company Pvt Ltd",
                "status": "Active",
                "date_of_incorporation": "2015-04-01",
                "registered_office": "Mumbai, Maharashtra",
                "authorized_capital": 1000000,
                "paid_up_capital": 500000,
                "company_category": "Company limited by Shares",
                "company_sub_category": "Non-govt company",
                "is_mock": True,
            }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{self.base_url}/company/{cin}", headers=self._headers)
            resp.raise_for_status()
            return resp.json()

    async def get_filing_due_dates(self, cin: str) -> list:
        """Return upcoming ROC filing due dates (statutory calendar — no live API call needed)."""
        logger.info(f"[MCA] filing_due_dates CIN={cin} (statutory calendar)")
        return [
            {"form": "MGT-7",     "description": "Annual Return",           "due_date": "2026-11-29", "penalty_per_day": 100},
            {"form": "AOC-4",     "description": "Financial Statements",    "due_date": "2026-10-29", "penalty_per_day": 100},
            {"form": "DIR-3 KYC", "description": "Director KYC",            "due_date": "2026-09-30", "penalty_per_day": 5000},
            {"form": "ADT-1",     "description": "Auditor Appointment",     "due_date": "2026-10-14", "penalty_per_day": 300},
            {"form": "MSME-1",    "description": "MSME Outstanding Report", "due_date": "2026-10-31", "penalty_per_day": 0},
        ]

    async def check_din_status(self, din: str) -> dict:
        """Check Director Identification Number status."""
        if not self._live:
            logger.warning(f"[MCA MOCK] check_din_status DIN={din}")
            return {"din": din, "status": "Approved", "name": "Mock Director", "is_mock": True}
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{self.base_url}/director/{din}", headers=self._headers)
            resp.raise_for_status()
            return resp.json()

    async def search_company(self, name: str, page: int = 1) -> dict:
        """Search companies by name."""
        if not self._live:
            logger.warning(f"[MCA MOCK] search_company name={name}")
            return {
                "results": [{"cin": "U12345MH2015PTC123456", "company_name": f"{name} Pvt Ltd", "status": "Active"}],
                "total": 1,
                "is_mock": True,
            }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{self.base_url}/company/search",
                params={"company_name": name, "page": page},
                headers=self._headers,
            )
            resp.raise_for_status()
            return resp.json()

    async def get_charges(self, cin: str) -> list:
        """Fetch registered charges (loans/mortgages) for a company."""
        if not self._live:
            logger.warning(f"[MCA MOCK] get_charges CIN={cin}")
            return []
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{self.base_url}/company/{cin}/charges", headers=self._headers)
            resp.raise_for_status()
            return resp.json().get("charges", [])
