"""Microsoft Outlook Calendar integration — SOW: Google Calendar / Outlook sync."""
import httpx
from app.core.config import settings
from app.core.logging import logger


class OutlookCalendarClient:
    GRAPH_URL = "https://graph.microsoft.com/v1.0"

    def __init__(self):
        self.access_token = getattr(settings, "OUTLOOK_ACCESS_TOKEN", "")
        self.tenant_azure_id = getattr(settings, "OUTLOOK_TENANT_ID", "")

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.access_token}",
            "Content-Type": "application/json",
        }

    async def create_event(self, user_email: str, event: dict) -> dict:
        """Create a calendar event for a user."""
        if not self.access_token:
            logger.warning("[OUTLOOK MOCK] create_event for %s", user_email)
            return {"id": "mock_outlook_event_id", **event}

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.GRAPH_URL}/users/{user_email}/events",
                json=event,
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json()

    async def list_events(self, user_email: str, start: str, end: str) -> list:
        """List calendar events in a date range."""
        if not self.access_token:
            logger.warning("[OUTLOOK MOCK] list_events for %s", user_email)
            return []

        async with httpx.AsyncClient() as client:
            resp = await client.get(
                f"{self.GRAPH_URL}/users/{user_email}/calendarView",
                params={"startDateTime": start, "endDateTime": end},
                headers=self._headers(),
            )
            resp.raise_for_status()
            return resp.json().get("value", [])

    async def delete_event(self, user_email: str, event_id: str) -> bool:
        if not self.access_token:
            logger.warning("[OUTLOOK MOCK] delete_event %s", event_id)
            return True

        async with httpx.AsyncClient() as client:
            resp = await client.delete(
                f"{self.GRAPH_URL}/users/{user_email}/events/{event_id}",
                headers=self._headers(),
            )
            return resp.status_code == 204
