from uuid import UUID
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.base import BaseRepository
from app.models.task import Task, TaskComment
from app.schemas.task import TaskCreate, TaskUpdate, TaskResponse, TaskListResponse
from app.core.exceptions import NotFoundError


class TaskService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = BaseRepository(Task, db)

    async def list_tasks(self, tenant_id: str, page: int, page_size: int, current_user, **filters) -> TaskListResponse:
        from sqlalchemy import select, func, or_
        from datetime import datetime, timezone

        stmt = select(Task).where(Task.tenant_id == tenant_id, Task.is_deleted == False)
        count_stmt = select(func.count()).select_from(Task).where(Task.tenant_id == tenant_id, Task.is_deleted == False)

        status = filters.get("status")
        priority = filters.get("priority")
        assigned_to = filters.get("assigned_to")
        client_id = filters.get("client_id")
        search = filters.get("search")
        due_before = filters.get("due_before")

        if status == "overdue":
            now = datetime.now(timezone.utc)
            stmt = stmt.where(Task.due_date < now, Task.status != "COMPLETED")
            count_stmt = count_stmt.where(Task.due_date < now, Task.status != "COMPLETED")
        elif status:
            stmt = stmt.where(Task.status == status.upper())
            count_stmt = count_stmt.where(Task.status == status.upper())

        if priority:
            stmt = stmt.where(Task.priority == priority.upper())
            count_stmt = count_stmt.where(Task.priority == priority.upper())

        if assigned_to:
            stmt = stmt.where(Task.assigned_to == assigned_to)
            count_stmt = count_stmt.where(Task.assigned_to == assigned_to)

        if client_id:
            stmt = stmt.where(Task.client_id == client_id)
            count_stmt = count_stmt.where(Task.client_id == client_id)

        if search:
            like = f"%{search}%"
            f = or_(Task.title.ilike(like), Task.description.ilike(like))
            stmt = stmt.where(f)
            count_stmt = count_stmt.where(f)

        if due_before:
            stmt = stmt.where(Task.due_date <= due_before)
            count_stmt = count_stmt.where(Task.due_date <= due_before)

        is_unbilled = filters.get("is_unbilled")
        if is_unbilled is not None:
            stmt = stmt.where(Task.is_unbilled == is_unbilled)
            count_stmt = count_stmt.where(Task.is_unbilled == is_unbilled)

        stmt = stmt.order_by(Task.created_at.desc())
        total = (await self.db.execute(count_stmt)).scalar_one()
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        result = await self.db.execute(stmt)
        tasks = result.scalars().all()

        return TaskListResponse(
            items=[TaskResponse.model_validate(t) for t in tasks],
            total=total, page=page, page_size=page_size,
        )

    async def get_task(self, task_id: UUID, tenant_id: str) -> TaskResponse:
        task = await self.repo.get_by_id(task_id, tenant_id)
        if not task:
            raise NotFoundError("Task not found")
        return TaskResponse.model_validate(task)

    async def create_task(self, tenant_id: str, payload: TaskCreate, created_by: UUID) -> TaskResponse:
        data = payload.model_dump(exclude_none=True)
        if "priority" in data:
            data["priority"] = data["priority"].upper()
        if "status" in data:
            data["status"] = data["status"].upper()
        task = await self.repo.create(
            tenant_id=tenant_id,
            created_by=created_by,
            **data,
        )
        return TaskResponse.model_validate(task)

    async def update_task(self, task_id: UUID, tenant_id: str, payload: TaskUpdate, updated_by: UUID) -> TaskResponse:
        from datetime import datetime, timezone
        data = payload.model_dump(exclude_none=True)
        if "status" in data:
            data["status"] = data["status"].upper()
        if "priority" in data:
            data["priority"] = data["priority"].upper()
        if data.get("status") == "COMPLETED" and "completed_at" not in data:
            data["completed_at"] = datetime.now(timezone.utc)
        task = await self.repo.update(task_id, tenant_id, **data)
        if not task:
            raise NotFoundError("Task not found")
        return TaskResponse.model_validate(task)

    async def soft_delete_task(self, task_id: UUID, tenant_id: str):
        if not await self.repo.soft_delete(task_id, tenant_id):
            raise NotFoundError("Task not found")

    async def update_status(self, task_id: UUID, tenant_id: str, status: str, updated_by: UUID) -> TaskResponse:
        from datetime import datetime, timezone
        status = status.upper()
        extra = {}
        if status == "COMPLETED":
            extra["completed_at"] = datetime.now(timezone.utc)
        task = await self.repo.update(task_id, tenant_id, status=status, **extra)
        if not task:
            raise NotFoundError("Task not found")
        return TaskResponse.model_validate(task)

    async def add_comment(self, task_id: UUID, tenant_id: str, user_id: UUID, content: str):
        comment_repo = BaseRepository(TaskComment, self.db)
        comment = await comment_repo.create(
            tenant_id=tenant_id, task_id=task_id, user_id=user_id, content=content
        )
        return {"id": str(comment.id), "content": comment.content}


    async def get_checklist(self, task_id: UUID, tenant_id: str) -> list:
        from app.models.task import ChecklistItem
        from app.schemas.task import ChecklistItemResponse
        repo = BaseRepository(ChecklistItem, self.db)
        items, _ = await repo.list(tenant_id=tenant_id, filters={"task_id": task_id})
        return [ChecklistItemResponse.model_validate(i) for i in items]

    async def add_checklist_item(self, task_id: UUID, tenant_id: str, payload) -> dict:
        from app.models.task import ChecklistItem
        from app.schemas.task import ChecklistItemResponse
        repo = BaseRepository(ChecklistItem, self.db)
        item = await repo.create(
            tenant_id=tenant_id,
            task_id=task_id,
            **payload.model_dump(exclude_none=True),
        )
        return ChecklistItemResponse.model_validate(item)

    async def update_checklist_item(self, item_id: UUID, tenant_id: str, payload) -> dict:
        from app.models.task import ChecklistItem
        from app.schemas.task import ChecklistItemResponse
        from datetime import datetime, timezone
        repo = BaseRepository(ChecklistItem, self.db)
        data = payload.model_dump(exclude_none=True)
        if data.get("is_completed"):
            data["completed_at"] = datetime.now(timezone.utc)
        item = await repo.update(item_id, tenant_id, **data)
        if not item:
            from app.core.exceptions import NotFoundError
            raise NotFoundError("Checklist item not found")
        return ChecklistItemResponse.model_validate(item)

    async def delete_checklist_item(self, item_id: UUID, tenant_id: str):
        from app.models.task import ChecklistItem
        repo = BaseRepository(ChecklistItem, self.db)
        if not await repo.soft_delete(item_id, tenant_id):
            from app.core.exceptions import NotFoundError
            raise NotFoundError("Checklist item not found")
