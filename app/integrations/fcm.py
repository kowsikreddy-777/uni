"""Firebase Cloud Messaging (FCM) — push notifications for mobile apps (SOW Tech Stack)."""
import httpx
from app.core.config import settings
from app.core.logging import logger


class FCMClient:
    FCM_URL = "https://fcm.googleapis.com/fcm/send"

    def __init__(self):
        self.server_key = getattr(settings, "FCM_SERVER_KEY", "")

    def _headers(self) -> dict:
        return {
            "Authorization": f"key={self.server_key}",
            "Content-Type": "application/json",
        }

    async def send_to_device(self, device_token: str, title: str, body: str, data: dict | None = None) -> dict:
        """Send push notification to a single device."""
        if not self.server_key:
            logger.warning("[FCM MOCK] push → %s: %s", device_token[:10], title)
            return {"success": 1, "mock": True}

        payload = {
            "to": device_token,
            "notification": {"title": title, "body": body},
            "data": data or {},
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(self.FCM_URL, json=payload, headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    async def send_to_topic(self, topic: str, title: str, body: str, data: dict | None = None) -> dict:
        """Send push notification to a topic (e.g. tenant-specific topic)."""
        if not self.server_key:
            logger.warning("[FCM MOCK] topic push → %s: %s", topic, title)
            return {"success": 1, "mock": True}

        payload = {
            "to": f"/topics/{topic}",
            "notification": {"title": title, "body": body},
            "data": data or {},
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(self.FCM_URL, json=payload, headers=self._headers())
            resp.raise_for_status()
            return resp.json()

    async def send_multicast(self, tokens: list[str], title: str, body: str, data: dict | None = None) -> dict:
        """Send to multiple devices at once."""
        if not self.server_key:
            logger.warning("[FCM MOCK] multicast push to %d devices: %s", len(tokens), title)
            return {"success": len(tokens), "mock": True}

        payload = {
            "registration_ids": tokens,
            "notification": {"title": title, "body": body},
            "data": data or {},
        }
        async with httpx.AsyncClient() as client:
            resp = await client.post(self.FCM_URL, json=payload, headers=self._headers())
            resp.raise_for_status()
            return resp.json()
