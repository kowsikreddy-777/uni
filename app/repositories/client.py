from uuid import UUID
from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.client import Client
from app.repositories.base import BaseRepository


class ClientRepository(BaseRepository[Client]):
    def __init__(self, db: AsyncSession):
        super().__init__(Client, db)

    async def search(
        self,
        tenant_id: str,
        search: str | None = None,
        status: str | None = None,
        client_type: str | None = None,
        assigned_to: UUID | None = None,
        page: int = 1,
        page_size: int = 20,
        sort_by: str = "created_at",
        sort_order: str = "desc",
        client_group: str | None = None,
        file_number: str | None = None,
    ) -> tuple[list[Client], int]:
        stmt = select(Client).where(
            Client.tenant_id == tenant_id,
            Client.is_deleted == False,
        )
        count_stmt = select(func.count()).select_from(Client).where(
            Client.tenant_id == tenant_id,
            Client.is_deleted == False,
        )

        if search:
            like = f"%{search}%"
            search_filter = or_(
                Client.display_name.ilike(like),
                Client.email.ilike(like),
                Client.phone.ilike(like),
                Client.pan.ilike(like),
                Client.gstin.ilike(like),
                Client.file_number.ilike(like),
            )
            stmt = stmt.where(search_filter)
            count_stmt = count_stmt.where(search_filter)

        if status:
            stmt = stmt.where(Client.status == status)
            count_stmt = count_stmt.where(Client.status == status)

        if client_type:
            stmt = stmt.where(Client.client_type == client_type)
            count_stmt = count_stmt.where(Client.client_type == client_type)

        if assigned_to:
            stmt = stmt.where(Client.assigned_to == assigned_to)
            count_stmt = count_stmt.where(Client.assigned_to == assigned_to)

        if client_group:
            stmt = stmt.where(Client.client_group == client_group)
            count_stmt = count_stmt.where(Client.client_group == client_group)

        if file_number:
            stmt = stmt.where(Client.file_number.ilike(f"%{file_number}%"))
            count_stmt = count_stmt.where(Client.file_number.ilike(f"%{file_number}%"))

        # Sorting
        sort_col = getattr(Client, sort_by, Client.created_at)
        stmt = stmt.order_by(sort_col.desc() if sort_order == "desc" else sort_col.asc())

        total = (await self.db.execute(count_stmt)).scalar_one()
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(stmt)
        return result.scalars().all(), total

    async def get_by_pan(self, pan: str, tenant_id: str) -> Client | None:
        stmt = select(Client).where(
            Client.pan == pan,
            Client.tenant_id == tenant_id,
            Client.is_deleted == False,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
