"""Slack integration — SOW Third-Party Integrations."""
import httpx
from app.core.config import settings
from app.core.logging import logger


class SlackClient:
    def __init__(self, token: str | None = None):
        self.webhook_url = getattr(settings, "SLACK_WEBHOOK_URL", "")
        self.bot_token = token or getattr(settings, "SLACK_BOT_TOKEN", "")

    async def test_connection(self) -> dict:
        """Test Slack connection by calling auth.test."""
        if not self.bot_token:
            return {"ok": True, "mock": True, "message": "No token configured"}
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://slack.com/api/auth.test",
                headers={"Authorization": f"Bearer {self.bot_token}"},
            )
            data = resp.json()
            return {"ok": data.get("ok", False), "team": data.get("team", ""), "user": data.get("user", "")}

    async def send_message(self, channel: str, text: str, blocks: list | None = None) -> dict:
        if not self.bot_token:
            logger.warning("[SLACK MOCK] send_message: %s → %s", channel, text)
            return {"ok": True, "mock": True}

        payload: dict = {"channel": channel, "text": text}
        if blocks:
            payload["blocks"] = blocks

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://slack.com/api/chat.postMessage",
                json=payload,
                headers={"Authorization": f"Bearer {self.bot_token}"},
            )
            resp.raise_for_status()
            return resp.json()

    async def send_webhook(self, text: str) -> bool:
        """Send a simple message via Incoming Webhook."""
        if not self.webhook_url:
            logger.warning("[SLACK MOCK] webhook: %s", text)
            return True

        async with httpx.AsyncClient() as client:
            resp = await client.post(self.webhook_url, json={"text": text})
            return resp.status_code == 200
