from sqlalchemy import select, func, or_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    def __init__(self, db: AsyncSession):
        super().__init__(User, db)

    async def search(
        self,
        tenant_id: str,
        search: str | None = None,
        role: str | None = None,
        department: str | None = None,
        is_active: bool | None = None,
        sort_by: str = "full_name",
        sort_order: str = "asc",
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[User], int]:
        stmt = select(User).where(
            User.tenant_id == tenant_id,
            User.is_deleted == False,
            User.role != 'client',  # exclude portal-only users
        )
        count_stmt = select(func.count()).select_from(User).where(
            User.tenant_id == tenant_id,
            User.is_deleted == False,
            User.role != 'client',
        )

        if search:
            like = f"%{search}%"
            f = or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                User.phone.ilike(like),
                User.department.ilike(like),
                User.designation.ilike(like),
            )
            stmt = stmt.where(f)
            count_stmt = count_stmt.where(f)

        if role:
            stmt = stmt.where(User.role == role)
            count_stmt = count_stmt.where(User.role == role)

        if department:
            stmt = stmt.where(User.department.ilike(f"%{department}%"))
            count_stmt = count_stmt.where(User.department.ilike(f"%{department}%"))

        if is_active is not None:
            stmt = stmt.where(User.is_active == is_active)
            count_stmt = count_stmt.where(User.is_active == is_active)

        # Sorting
        sort_col = getattr(User, sort_by, User.full_name)
        stmt = stmt.order_by(sort_col.desc() if sort_order == "desc" else sort_col.asc())

        total = (await self.db.execute(count_stmt)).scalar_one()
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(stmt)
        return result.scalars().all(), total

    async def get_by_email(self, email: str, tenant_id: str) -> User | None:
        try:
            from uuid import UUID as _UUID
            tid = _UUID(str(tenant_id).strip())
        except (ValueError, AttributeError):
            return None
        stmt = select(User).where(
            User.email == email.strip().lower(),
            User.tenant_id == tid,
            User.is_deleted == False,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_phone(self, phone: str, tenant_id: str) -> User | None:
        try:
            from uuid import UUID as _UUID
            tid = _UUID(str(tenant_id).strip())
        except (ValueError, AttributeError):
            return None
        stmt = select(User).where(
            User.phone == phone.strip(),
            User.tenant_id == tid,
            User.is_deleted == False,
        )
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: str, tenant_id: str | None = None) -> User | None:
        stmt = select(User).where(User.id == user_id, User.is_deleted == False)
        if tenant_id and tenant_id != "super_admin":
            stmt = stmt.where(User.tenant_id == tenant_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
