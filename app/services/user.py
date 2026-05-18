from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.user import UserRepository
from app.schemas.user import UserCreate, UserUpdate, UserResponse
from app.core.security import hash_password
from app.core.exceptions import NotFoundError, ConflictError


class UserService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = UserRepository(db)

    async def list_users(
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
    ) -> dict:
        users, total = await self.repo.search(
            tenant_id=tenant_id,
            search=search,
            role=role,
            department=department,
            is_active=is_active,
            sort_by=sort_by,
            sort_order=sort_order,
            page=page,
            page_size=page_size,
        )
        return {
            "items": [UserResponse.model_validate(u).model_dump(mode="json") for u in users],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    async def create_user(self, tenant_id: str, payload: UserCreate) -> UserResponse:
        if payload.email:
            existing = await self.repo.get_by_email(payload.email, tenant_id)
            if existing:
                raise ConflictError("User with this email already exists")
        user = await self.repo.create(
            tenant_id=tenant_id,
            full_name=payload.full_name,
            email=payload.email,
            phone=payload.phone,
            role=payload.role,
            department=payload.department,
            designation=payload.designation,
            hashed_password=hash_password(payload.password) if payload.password else None,
        )
        return UserResponse.model_validate(user)

    async def update_user(self, user_id: UUID, tenant_id: str, payload: UserUpdate) -> UserResponse:
        data = payload.model_dump(exclude_none=True)
        if "password" in data:
            data["hashed_password"] = hash_password(data.pop("password"))
        user = await self.repo.update(user_id, tenant_id, **data)
        if not user:
            raise NotFoundError("User not found")
        return UserResponse.model_validate(user)

    async def deactivate_user(self, user_id: UUID, tenant_id: str):
        user = await self.repo.update(user_id, tenant_id, is_active=False)
        if not user:
            raise NotFoundError("User not found")


    async def get_workload(self, tenant_id: str) -> list:
        """Return task counts per status per user for workload view."""
        from sqlalchemy import select, func, case as sa_case
        from app.models.task import Task, TaskStatus
        from app.models.user import User as UserModel
        stmt = (
            select(
                UserModel.id,
                UserModel.full_name,
                UserModel.designation,
                func.count(Task.id).label("total"),
                func.sum(sa_case((Task.status == TaskStatus.TODO, 1), else_=0)).label("todo"),
                func.sum(sa_case((Task.status == TaskStatus.IN_PROGRESS, 1), else_=0)).label("in_progress"),
                func.sum(sa_case((Task.status == TaskStatus.IN_REVIEW, 1), else_=0)).label("in_review"),
                func.sum(sa_case((Task.status == TaskStatus.COMPLETED, 1), else_=0)).label("completed"),
            )
            .outerjoin(Task, (Task.assigned_to == UserModel.id) & (Task.is_deleted == False) & (Task.tenant_id == tenant_id))
            .where(UserModel.tenant_id == tenant_id, UserModel.is_deleted == False, UserModel.is_active == True)
            .group_by(UserModel.id, UserModel.full_name, UserModel.designation)
        )
        result = await self.db.execute(stmt)
        return [{
            "user_id": str(r.id),
            "full_name": r.full_name,
            "designation": r.designation,
            "todo": int(r.todo or 0),
            "in_progress": int(r.in_progress or 0),
            "in_review": int(r.in_review or 0),
            "completed": int(r.completed or 0),
            "total": int(r.total or 0),
            "open_tasks": int((r.todo or 0) + (r.in_progress or 0) + (r.in_review or 0)),
        } for r in result]
