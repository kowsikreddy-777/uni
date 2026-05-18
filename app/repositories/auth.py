import hashlib
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.auth import RefreshToken, PasswordResetToken
from app.repositories.base import BaseRepository


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class RefreshTokenRepository(BaseRepository[RefreshToken]):
    def __init__(self, db: AsyncSession):
        super().__init__(RefreshToken, db)

    async def store(
        self,
        user_id: UUID,
        token: str,
        expires_at: datetime,
        ip: str | None = None,
        device: str | None = None,
        tenant_id: UUID | None = None,
    ) -> RefreshToken:
        return await self.create(
            user_id=user_id,
            tenant_id=tenant_id,
            token_hash=_hash_token(token),
            expires_at=expires_at,
            ip_address=ip,
            device_info=device,
        )

    async def get_valid(self, token: str) -> RefreshToken | None:
        token_hash = _hash_token(token)
        stmt = select(RefreshToken).where(
            RefreshToken.token_hash == token_hash,
            RefreshToken.is_revoked == False,
            RefreshToken.expires_at > datetime.now(timezone.utc),
            RefreshToken.is_deleted == False,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def revoke(self, token_id: UUID):
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.id == token_id)
            .values(is_revoked=True)
        )

    async def revoke_by_token(self, token: str):
        token_hash = _hash_token(token)
        await self.db.execute(
            update(RefreshToken)
            .where(RefreshToken.token_hash == token_hash)
            .values(is_revoked=True)
        )


class PasswordResetTokenRepository(BaseRepository[PasswordResetToken]):
    def __init__(self, db: AsyncSession):
        super().__init__(PasswordResetToken, db)

    async def store(self, user_id: UUID, token: str, expires_at: datetime) -> PasswordResetToken:
        # Invalidate any existing unused tokens for this user
        await self.db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.user_id == user_id, PasswordResetToken.is_used == False)
            .values(is_used=True)
        )
        return await self.create(
            user_id=user_id,
            token_hash=_hash_token(token),
            expires_at=expires_at,
        )

    async def get_valid(self, token: str) -> PasswordResetToken | None:
        token_hash = _hash_token(token)
        stmt = select(PasswordResetToken).where(
            PasswordResetToken.token_hash == token_hash,
            PasswordResetToken.is_used == False,
            PasswordResetToken.expires_at > datetime.now(timezone.utc),
            PasswordResetToken.is_deleted == False,
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def consume(self, token_id: UUID):
        await self.db.execute(
            update(PasswordResetToken)
            .where(PasswordResetToken.id == token_id)
            .values(is_used=True)
        )
