import json
from typing import Any, Optional
import redis.asyncio as aioredis
from app.core.config import settings

_redis_client: Optional[aioredis.Redis] = None


def _reset_client():
    global _redis_client
    _redis_client = None


async def get_redis() -> Optional[aioredis.Redis]:
    """Return a Redis client, or None if Redis is unavailable."""
    global _redis_client
    if _redis_client is None:
        try:
            client = aioredis.from_url(
                settings.REDIS_URL,
                encoding="utf-8",
                decode_responses=True,
                socket_connect_timeout=1,
                socket_timeout=1,
            )
            # Ping to verify connection before caching the client
            await client.ping()
            _redis_client = client
        except Exception:
            return None
    return _redis_client


class RedisCache:
    """
    Redis cache wrapper with graceful degradation.
    All operations are no-ops when Redis is unavailable —
    the app continues to work without caching.
    """

    def __init__(self, prefix: str = "cache"):
        self.prefix = prefix

    def _key(self, key: str) -> str:
        return f"{self.prefix}:{key}"

    async def get(self, key: str) -> Optional[Any]:
        try:
            r = await get_redis()
            if r is None:
                return None
            value = await r.get(self._key(key))
            return json.loads(value) if value else None
        except Exception:
            _reset_client()
            return None

    async def set(self, key: str, value: Any, ttl: int = settings.CACHE_TTL_SECONDS):
        try:
            r = await get_redis()
            if r is None:
                return
            await r.setex(self._key(key), ttl, json.dumps(value, default=str))
        except Exception:
            _reset_client()

    async def delete(self, key: str):
        try:
            r = await get_redis()
            if r is None:
                return
            await r.delete(self._key(key))
        except Exception:
            _reset_client()

    async def delete_pattern(self, pattern: str):
        try:
            r = await get_redis()
            if r is None:
                return
            keys = await r.keys(self._key(pattern))
            if keys:
                await r.delete(*keys)
        except Exception:
            _reset_client()
