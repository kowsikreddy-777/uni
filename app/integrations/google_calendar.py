"""
Google Calendar integration via Google Calendar API v3.
Docs: https://developers.google.com/calendar/api/v3/reference
Used for syncing compliance due dates and task deadlines to Google Calendar.
Replace mock responses with live API calls after OAuth2 / Service Account setup.
"""
import httpx
from app.core.logging import logger


class GoogleCalendarClient:
    BASE_URL = "https://www.googleapis.com/calendar/v3"

    def __init__(self, access_token: str = ""):
        self.access_token = access_token
        self.headers = {"Authorization": f"Bearer {access_token}"}

    async def create_event(
        self,
        calendar_id: str,
        summary: str,
        description: str,
        start_datetime: str,
        end_datetime: str,
        attendees: list[str] | None = None,
    ) -> dict:
        """Create a calendar event."""
        if not self.access_token:
            logger.warning(f"[GCAL MOCK] create_event: {summary}")
            return {"id": "mock_event_id", "summary": summary, "htmlLink": "https://calendar.google.com/mock"}

        body = {
            "summary": summary,
            "description": description,
            "start": {"dateTime": start_datetime, "timeZone": "Asia/Kolkata"},
            "end": {"dateTime": end_datetime, "timeZone": "Asia/Kolkata"},
        }
        if attendees:
            body["attendees"] = [{"email": e} for e in attendees]

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.BASE_URL}/calendars/{calendar_id}/events",
                json=body,
                headers=self.headers,
            )
            resp.raise_for_status()
            return resp.json()

    async def update_event(self, calendar_id: str, event_id: str, updates: dict) -> dict:
        """Update an existing calendar event."""
        if not self.access_token:
            logger.warning(f"[GCAL MOCK] update_event: {event_id}")
            return {"id": event_id, "updated": True}
        async with httpx.AsyncClient() as client:
            resp = await client.patch(
                f"{self.BASE_URL}/calendars/{calendar_id}/events/{event_id}",
                json=updates,
                headers=self.headers,
            )
            resp.raise_for_status()
            return resp.json()

    async def delete_event(self, calendar_id: str, event_id: str) -> bool:
        """Delete a calendar event."""
        if not self.access_token:
            logger.warning(f"[GCAL MOCK] delete_event: {event_id}")
            return True
        async with httpx.AsyncClient() as client:
            resp = await client.delete(
                f"{self.BASE_URL}/calendars/{calendar_id}/events/{event_id}",
                headers=self.headers,
            )
            return resp.status_code == 204

    async def sync_compliance_due_date(self, task_title: str, due_datetime: str, attendee_emails: list[str]) -> dict:
        """Convenience method — sync a compliance deadline to Google Calendar."""
        return await self.create_event(
            calendar_id="primary",
            summary=f"[Compliance] {task_title}",
            description=f"Compliance deadline: {task_title}",
            start_datetime=due_datetime,
            end_datetime=due_datetime,
            attendees=attendee_emails,
        )
