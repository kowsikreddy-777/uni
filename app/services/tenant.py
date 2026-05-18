from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.base import BaseRepository
from app.models.tenant import Tenant
from app.schemas.tenant import TenantCreate, TenantUpdate, TenantResponse
from app.core.exceptions import NotFoundError, ConflictError
from app.db.redis import RedisCache

cache = RedisCache(prefix="tenant")


class TenantService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = BaseRepository(Tenant, db)

    async def list_tenants(self) -> list[TenantResponse]:
        tenants, _ = await self.repo.list()
        return [TenantResponse.model_validate(t) for t in tenants]

    async def get_tenant(self, tenant_id: UUID) -> TenantResponse:
        tenant = await self.repo.get_by_id(tenant_id)
        if not tenant:
            raise NotFoundError("Tenant not found")
        return TenantResponse.model_validate(tenant)

    async def create_tenant(self, payload: TenantCreate) -> TenantResponse:
        tenant = await self.repo.create(**payload.model_dump(exclude_none=True))
        # Warm cache
        await cache.set(f"slug:{tenant.slug}", str(tenant.id))
        if tenant.domain:
            await cache.set(f"domain:{tenant.domain}", str(tenant.id))
        return TenantResponse.model_validate(tenant)

    async def update_tenant(self, tenant_id: UUID, payload: TenantUpdate) -> TenantResponse:
        tenant = await self.repo.update(tenant_id, **payload.model_dump(exclude_none=True))
        if not tenant:
            raise NotFoundError("Tenant not found")
        return TenantResponse.model_validate(tenant)
