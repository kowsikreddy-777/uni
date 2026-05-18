from typing import Generic, TypeVar, Type, Any
from uuid import UUID
from datetime import datetime, timezone

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import BaseModel

ModelType = TypeVar("ModelType", bound=BaseModel)


class BaseRepository(Generic[ModelType]):
    """
    Generic async repository implementing common CRUD operations.
    All queries are automatically scoped to tenant_id where applicable.
    """

    def __init__(self, model: Type[ModelType], db: AsyncSession):
        self.model = model
        self.db = db

    async def get_by_id(self, id: UUID | str, tenant_id: str | None = None) -> ModelType | None:
        try:
            from uuid import UUID as _UUID
            obj_id = _UUID(str(id)) if not isinstance(id, _UUID) else id
        except (ValueError, AttributeError):
            return None
        stmt = select(self.model).where(
            self.model.id == obj_id,
            self.model.is_deleted == False,
        )
        if tenant_id and hasattr(self.model, "tenant_id"):
            try:
                from uuid import UUID as _UUID
                tid = _UUID(str(tenant_id)) if not isinstance(tenant_id, _UUID) else tenant_id
                stmt = stmt.where(self.model.tenant_id == tid)
            except (ValueError, AttributeError):
                return None
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def list(
        self,
        tenant_id: str | None = None,
        page: int = 1,
        page_size: int = 20,
        filters: dict[str, Any] | None = None,
    ) -> tuple[list[ModelType], int]:
        stmt = select(self.model).where(self.model.is_deleted == False)
        count_stmt = select(func.count()).select_from(self.model).where(self.model.is_deleted == False)

        if tenant_id and hasattr(self.model, "tenant_id"):
            stmt = stmt.where(self.model.tenant_id == tenant_id)
            count_stmt = count_stmt.where(self.model.tenant_id == tenant_id)

        if filters:
            for key, value in filters.items():
                if value is not None and hasattr(self.model, key):
                    stmt = stmt.where(getattr(self.model, key) == value)
                    count_stmt = count_stmt.where(getattr(self.model, key) == value)

        total = (await self.db.execute(count_stmt)).scalar_one()
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(stmt)
        return result.scalars().all(), total

    async def create(self, **kwargs) -> ModelType:
        obj = self.model(**kwargs)
        self.db.add(obj)
        await self.db.flush()
        await self.db.refresh(obj)
        return obj

    async def update(self, id: UUID | str, tenant_id: str | None = None, **kwargs) -> ModelType | None:
        kwargs["updated_at"] = datetime.now(timezone.utc)
        stmt = (
            update(self.model)
            .where(self.model.id == id, self.model.is_deleted == False)
            .values(**kwargs)
            .execution_options(synchronize_session=False)
        )
        if tenant_id and hasattr(self.model, "tenant_id"):
            stmt = stmt.where(self.model.tenant_id == tenant_id)
        result = await self.db.execute(stmt)
        if result.rowcount == 0:
            return None
        await self.db.flush()
        # Re-fetch the updated object
        obj = await self.get_by_id(id, tenant_id)
        return obj

    async def soft_delete(self, id: UUID | str, tenant_id: str | None = None) -> bool:
        obj = await self.get_by_id(id, tenant_id)
        if not obj:
            return False
        obj.is_deleted = True
        obj.deleted_at = datetime.now(timezone.utc)
        await self.db.flush()
        return True
