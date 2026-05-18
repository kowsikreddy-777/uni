from uuid import UUID
from typing import Optional
from datetime import datetime, timezone

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.base import BaseRepository
from app.models.compliance import ComplianceCalendar, ComplianceStatus
from app.models.task import Task, TaskStatus, TaskPriority
from app.schemas.compliance import ComplianceCreate, ComplianceUpdate, ComplianceResponse, ComplianceListResponse
from app.core.exceptions import NotFoundError


class ComplianceService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = BaseRepository(ComplianceCalendar, db)

    async def list_compliance(
        self,
        tenant_id: str,
        page: int,
        page_size: int,
        status: Optional[str] = None,
        industry: Optional[str] = None,
        client_id: Optional[UUID] = None,
        due_before: Optional[str] = None,
    ) -> ComplianceListResponse:
        filters = {}
        if status:
            filters["status"] = status
        if industry:
            filters["industry"] = industry
        if client_id:
            filters["client_id"] = client_id

        items, total = await self.repo.list(
            tenant_id=tenant_id, page=page, page_size=page_size, filters=filters
        )
        return ComplianceListResponse(
            items=[ComplianceResponse.model_validate(i) for i in items],
            total=total, page=page, page_size=page_size,
        )

    async def get_compliance(self, compliance_id: UUID, tenant_id: str) -> ComplianceResponse:
        item = await self.repo.get_by_id(compliance_id, tenant_id)
        if not item:
            raise NotFoundError("Compliance entry not found")
        return ComplianceResponse.model_validate(item)

    async def create_compliance(self, tenant_id: str, payload: ComplianceCreate) -> ComplianceResponse:
        item = await self.repo.create(tenant_id=tenant_id, **payload.model_dump(exclude_none=True))
        return ComplianceResponse.model_validate(item)

    async def update_compliance(
        self, compliance_id: UUID, tenant_id: str, payload: ComplianceUpdate
    ) -> ComplianceResponse:
        item = await self.repo.update(
            compliance_id, tenant_id, **payload.model_dump(exclude_none=True)
        )
        if not item:
            raise NotFoundError("Compliance entry not found")
        return ComplianceResponse.model_validate(item)

    async def delete_compliance(self, compliance_id: UUID, tenant_id: str):
        if not await self.repo.soft_delete(compliance_id, tenant_id):
            raise NotFoundError("Compliance entry not found")

    async def generate_task(self, compliance_id: UUID, tenant_id: str, current_user_id: UUID) -> dict:
        """Auto-generate a Task from a ComplianceCalendar entry."""
        item = await self.repo.get_by_id(compliance_id, tenant_id)
        if not item:
            raise NotFoundError("Compliance entry not found")

        # created_by is NOT NULL — use the requesting user as fallback
        creator_id = item.assigned_to or current_user_id

        task_repo = BaseRepository(Task, self.db)
        task = await task_repo.create(
            tenant_id=tenant_id,
            title=f"[Compliance] {item.title}",
            description=item.description or f"Auto-generated from compliance: {item.form_type or item.title}",
            status=TaskStatus.TODO,
            priority=TaskPriority.HIGH,
            client_id=item.client_id,
            assigned_to=item.assigned_to,
            created_by=creator_id,
            due_date=item.due_date,
            tags="compliance,auto-generated",
        )

        # Mark compliance entry as task-generated
        await self.repo.update(
            compliance_id, tenant_id,
            auto_task_generated=True,
            task_id=task.id,
        )

        return {"task_id": str(task.id), "title": task.title}
