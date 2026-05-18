from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel as PydanticBase

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.schemas.task import TaskCreate, TaskUpdate, TaskResponse, TaskListResponse
from app.services.task import TaskService

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


@router.get("/kanban")
async def get_kanban(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    client_id: UUID | None = None,
    assigned_to: UUID | None = None,
    priority: str | None = None,
    status: str | None = None,
    search: str | None = None,
):
    """Return tasks grouped by status for Kanban view, with client + assignee names. Cached 30s."""
    import json
    from sqlalchemy import select, or_
    from app.models.task import Task, TaskStatus
    from app.models.client import Client
    from app.models.user import User
    from app.utils.response import success_response
    from app.db.redis import get_redis
    from datetime import datetime, timezone

    # Cache only unfiltered board per tenant
    use_cache = not any([client_id, assigned_to, priority, status, search])
    cache_key = f"tasks:kanban:{tenant_id}"

    if use_cache:
        try:
            r = await get_redis()
            if r:
                cached = await r.get(cache_key)
                if cached:
                    return json.loads(cached)
        except Exception:
            pass

    now = datetime.now(timezone.utc)

    stmt = select(Task).where(Task.tenant_id == tenant_id, Task.is_deleted == False)
    if client_id:
        stmt = stmt.where(Task.client_id == client_id)
    if assigned_to:
        stmt = stmt.where(Task.assigned_to == assigned_to)
    if priority:
        stmt = stmt.where(Task.priority == priority.upper())
    if search:
        like = f"%{search}%"
        stmt = stmt.where(or_(Task.title.ilike(like), Task.description.ilike(like)))

    # Status filter: "overdue" = due_date < now AND not completed
    if status == "overdue":
        stmt = stmt.where(Task.due_date < now, Task.status != TaskStatus.COMPLETED)
    elif status and status != "all":
        stmt = stmt.where(Task.status == status.upper())

    stmt = stmt.order_by(Task.created_at.desc())
    tasks = (await db.execute(stmt)).scalars().all()

    # Batch-load clients and users to avoid N+1
    client_ids = {t.client_id for t in tasks if t.client_id}
    user_ids = {t.assigned_to for t in tasks if t.assigned_to}
    task_ids_all = [t.id for t in tasks]

    clients_map: dict = {}
    users_map: dict = {}
    active_timer_map: dict = {}

    if client_ids:
        rows = (await db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all()
        clients_map = {str(r.id): r.display_name for r in rows}

    if user_ids:
        rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
        users_map = {str(r.id): r.full_name for r in rows}

    # Batch-load active timers per task so frontend can show start/pause/stop per card
    if task_ids_all:
        from app.models.timesheet import TimeEntry, TimerStatus as TStatus
        timer_rows = (await db.execute(
            select(TimeEntry.task_id, TimeEntry.id, TimeEntry.timer_status, TimeEntry.user_id)
            .where(
                TimeEntry.task_id.in_(task_ids_all),
                TimeEntry.tenant_id == tenant_id,
                TimeEntry.timer_status.in_([TStatus.RUNNING, TStatus.PAUSED]),
                TimeEntry.is_deleted == False,
            )
        )).all()
        for row in timer_rows:
            active_timer_map[str(row.task_id)] = {
                "timer_entry_id": str(row.id),
                "timer_status": str(row.timer_status),
                "timer_user_id": str(row.user_id),
            }

    now = datetime.now(timezone.utc)
    # Only show the 4 kanban columns (exclude blocked/cancelled from board)
    kanban_statuses = [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.IN_REVIEW, TaskStatus.COMPLETED]
    columns = {s.value.lower(): [] for s in kanban_statuses}

    for t in tasks:
        col_key = t.status.lower() if isinstance(t.status, str) else t.status.value.lower()
        if col_key not in columns:
            continue
        is_overdue = t.due_date and t.due_date < now and t.status != TaskStatus.COMPLETED
        columns[col_key].append({
            "id": str(t.id),
            "title": t.title,
            "description": t.description,
            "status": col_key,
            "priority": t.priority.lower() if isinstance(t.priority, str) else t.priority.value.lower(),
            "client_id": str(t.client_id) if t.client_id else None,
            "client_name": clients_map.get(str(t.client_id)) if t.client_id else None,
            "assigned_to": str(t.assigned_to) if t.assigned_to else None,
            "assignee_name": users_map.get(str(t.assigned_to)) if t.assigned_to else None,
            "due_date": t.due_date.isoformat() if t.due_date else None,
            "is_overdue": is_overdue,
            "is_recurring": t.is_recurring,
            "is_verified": getattr(t, "is_verified", False),
            "tags": t.tags,
            "created_at": t.created_at.isoformat(),
            "active_timer": active_timer_map.get(str(t.id)),
        })

    result = success_response({
        "columns": columns,
        "total": len(tasks),
        "counts": {k: len(v) for k, v in columns.items()},
    })

    if use_cache:
        try:
            r = await get_redis()
            if r:
                await r.setex(cache_key, 30, json.dumps(result, default=str))
        except Exception:
            pass

    return result


@router.get("/count")
async def get_task_counts(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Return task counts per status column."""
    from sqlalchemy import select, func
    from app.models.task import Task, TaskStatus
    from app.utils.response import success_response
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)

    stmt = select(Task.status, func.count(Task.id).label("cnt")).where(
        Task.tenant_id == tenant_id, Task.is_deleted == False
    ).group_by(Task.status)
    rows = (await db.execute(stmt)).all()
    counts = {(r.status.lower() if isinstance(r.status, str) else r.status.value.lower()): r.cnt for r in rows}

    overdue_stmt = select(func.count(Task.id)).where(
        Task.tenant_id == tenant_id,
        Task.is_deleted == False,
        Task.due_date < now,
        Task.status != TaskStatus.COMPLETED,
    )
    overdue = (await db.execute(overdue_stmt)).scalar_one() or 0

    return success_response({
        "todo": counts.get("todo", 0),
        "in_progress": counts.get("in_progress", 0),
        "in_review": counts.get("in_review", 0),
        "completed": counts.get("completed", 0),
        "overdue": overdue,
        "total": sum(counts.values()),
    })


@router.get("")
async def list_tasks(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = None,
    priority: str | None = None,
    assigned_to: UUID | None = None,
    client_id: UUID | None = None,
    due_before: str | None = None,
    search: str | None = None,
    is_unbilled: bool | None = None,
):
    svc = TaskService(db)
    return await svc.list_tasks(
        tenant_id=tenant_id,
        page=page, page_size=page_size,
        status=status, priority=priority,
        assigned_to=assigned_to, client_id=client_id,
        due_before=due_before, search=search,
        current_user=current_user,
        is_unbilled=is_unbilled,
    )


@router.post("", response_model=TaskResponse, status_code=201)
async def create_task(payload: TaskCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = TaskService(db)
    return await svc.create_task(tenant_id=tenant_id, payload=payload, created_by=current_user.id)


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(task_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = TaskService(db)
    return await svc.get_task(task_id=task_id, tenant_id=tenant_id)


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_task(task_id: UUID, payload: TaskUpdate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = TaskService(db)
    return await svc.update_task(task_id=task_id, tenant_id=tenant_id, payload=payload, updated_by=current_user.id)


@router.delete("/{task_id}", status_code=204)
async def delete_task(task_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = TaskService(db)
    await svc.soft_delete_task(task_id=task_id, tenant_id=tenant_id)


@router.post("/{task_id}/comments")
async def add_comment(task_id: UUID, content: str, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    import re
    from sqlalchemy import select, or_
    from app.models.user import User as UserModel
    from app.models.communication import Notification
    from app.utils.response import success_response
    import uuid as _uuid

    svc = TaskService(db)
    result = await svc.add_comment(task_id=task_id, tenant_id=tenant_id, user_id=current_user.id, content=content)

    # Parse @mentions and create in-app notifications
    mentions = re.findall(r'@(\w+)', content)
    if mentions:
        for username in set(mentions):
            stmt = select(UserModel).where(
                UserModel.tenant_id == tenant_id,
                UserModel.is_deleted == False,
                or_(
                    UserModel.full_name.ilike(f"%{username}%"),
                    UserModel.email.ilike(f"{username}%"),
                ),
            ).limit(1)
            mentioned_user = (await db.execute(stmt)).scalar_one_or_none()
            if mentioned_user and mentioned_user.id != current_user.id:
                notif = Notification(
                    id=_uuid.uuid4(),
                    tenant_id=tenant_id,
                    user_id=mentioned_user.id,
                    title="You were mentioned in a comment",
                    body=f"{current_user.full_name} mentioned you: {content[:100]}",
                    notification_type="mention",
                    related_resource_type="task",
                    related_resource_id=str(task_id),
                )
                db.add(notif)
        await db.flush()

    return success_response(result)


class DocumentRequestPayload(PydanticBase):
    checklist: list[str]
    message: str | None = None


@router.post("/{task_id}/document-request", status_code=201)
async def request_documents(
    task_id: UUID,
    payload: DocumentRequestPayload,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Send a document checklist request to the client linked to this task."""
    from sqlalchemy import select
    from app.models.task import Task
    from app.core.exceptions import NotFoundError, BadRequestError
    from app.utils.response import success_response

    stmt = select(Task).where(Task.id == task_id, Task.tenant_id == tenant_id, Task.is_deleted == False)
    task = (await db.execute(stmt)).scalar_one_or_none()
    if not task:
        raise NotFoundError("Task not found")
    if not task.client_id:
        raise BadRequestError("This task has no linked client")

    try:
        from app.workers.tasks import send_automated_comm_triggers
        send_automated_comm_triggers.apply_async(
            kwargs={
                "event": "document_request",
                "tenant_id": str(tenant_id),
                "client_id": str(task.client_id),
                "resource_type": "task",
                "resource_id": str(task_id),
                "extra": {
                    "task_title": task.title,
                    "checklist": payload.checklist,
                    "message": payload.message or "",
                },
            },
            ignore_result=True,
        )
    except Exception:
        pass
    return success_response({"task_id": str(task_id), "checklist": payload.checklist}, "Document request sent to client")


@router.patch("/{task_id}/status")
async def update_task_status(task_id: UUID, status: str, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.utils.response import success_response
    from app.models.task import TaskStatus
    from app.core.exceptions import BadRequestError
    # Accept both "completed" and "COMPLETED" from API callers
    status_upper = status.upper()
    valid = {s.value for s in TaskStatus}
    if status_upper not in valid:
        raise BadRequestError(f"Invalid status '{status}'. Must be one of: {', '.join(sorted(v.lower() for v in valid))}")
    svc = TaskService(db)
    task = await svc.update_status(task_id=task_id, tenant_id=tenant_id, status=status_upper, updated_by=current_user.id)

    # Fire automated comm trigger for client-visible status changes (best-effort)
    if status_upper in ("IN_REVIEW", "COMPLETED") and task.client_id:
        try:
            from app.workers.tasks import send_automated_comm_triggers
            send_automated_comm_triggers.apply_async(
                kwargs={
                    "event": "task_status_changed",
                    "tenant_id": str(tenant_id),
                    "client_id": str(task.client_id),
                    "resource_type": "task",
                    "resource_id": str(task.id),
                    "extra": {"new_status": status, "task_title": task.title},
                },
                ignore_result=True,
            )
        except Exception:
            pass

    return success_response(task.model_dump())


from app.schemas.task import ChecklistItemCreate, ChecklistItemUpdate, ChecklistItemResponse


@router.get("/{task_id}/checklist", response_model=list[ChecklistItemResponse])
async def get_checklist(task_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = TaskService(db)
    return await svc.get_checklist(task_id=task_id, tenant_id=tenant_id)


@router.post("/{task_id}/checklist", status_code=201)
async def add_checklist_item(task_id: UUID, payload: ChecklistItemCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.utils.response import success_response
    svc = TaskService(db)
    item = await svc.add_checklist_item(task_id=task_id, tenant_id=tenant_id, payload=payload)
    return success_response(item.model_dump())


@router.patch("/{task_id}/checklist/{item_id}", response_model=ChecklistItemResponse)
async def update_checklist_item(task_id: UUID, item_id: UUID, payload: ChecklistItemUpdate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = TaskService(db)
    return await svc.update_checklist_item(item_id=item_id, tenant_id=tenant_id, payload=payload)


@router.delete("/{task_id}/checklist/{item_id}", status_code=204)
async def delete_checklist_item(task_id: UUID, item_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = TaskService(db)
    await svc.delete_checklist_item(item_id=item_id, tenant_id=tenant_id)


@router.get("/{task_id}/comments")
async def list_comments(task_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """List all comments on a task."""
    from sqlalchemy import select
    from app.models.task import TaskComment
    from app.models.user import User
    from app.utils.response import success_response
    stmt = (
        select(TaskComment, User.full_name.label("user_name"))
        .outerjoin(User, TaskComment.user_id == User.id)
        .where(
            TaskComment.task_id == task_id,
            TaskComment.tenant_id == tenant_id,
            TaskComment.is_deleted == False,
        ).order_by(TaskComment.created_at.asc())
    )
    rows = (await db.execute(stmt)).all()
    return success_response([{
        "id": str(r.TaskComment.id),
        "user_id": str(r.TaskComment.user_id),
        "user_name": r.user_name or "User",
        "content": r.TaskComment.content,
        "is_internal": r.TaskComment.is_internal,
        "created_at": r.TaskComment.created_at.isoformat(),
    } for r in rows])


# ── Subtasks ──────────────────────────────────────────────────────────────────

@router.get("/{task_id}/subtasks")
async def list_subtasks(task_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.task import Task
    from app.utils.response import success_response
    stmt = select(Task).where(
        Task.parent_task_id == task_id,
        Task.tenant_id == tenant_id,
        Task.is_deleted == False,
    ).order_by(Task.created_at.asc())
    subtasks = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(t.id), "title": t.title,
        "status": t.status.lower() if isinstance(t.status, str) else t.status.value.lower(),
        "priority": t.priority.lower() if isinstance(t.priority, str) else t.priority.value.lower(),
        "assigned_to": str(t.assigned_to) if t.assigned_to else None,
        "due_date": t.due_date.isoformat() if t.due_date else None,
    } for t in subtasks])


# ── Audit Log ─────────────────────────────────────────────────────────────────

@router.get("/{task_id}/audit-log")
async def get_task_audit_log(task_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.task import TaskAuditLog
    from app.models.user import User
    from app.utils.response import success_response
    stmt = select(TaskAuditLog).where(
        TaskAuditLog.task_id == task_id,
        TaskAuditLog.tenant_id == tenant_id,
        TaskAuditLog.is_deleted == False,
    ).order_by(TaskAuditLog.created_at.desc())
    logs = (await db.execute(stmt)).scalars().all()
    user_ids = {l.user_id for l in logs}
    users_map: dict = {}
    if user_ids:
        rows = (await db.execute(select(User.id, User.full_name).where(User.id.in_(user_ids)))).all()
        users_map = {str(r.id): r.full_name for r in rows}
    return success_response([{
        "id": str(l.id), "action": l.action, "field_name": l.field_name,
        "old_value": l.old_value, "new_value": l.new_value,
        "user_id": str(l.user_id), "user_name": users_map.get(str(l.user_id), "Unknown"),
        "created_at": l.created_at.isoformat(),
    } for l in logs])


# ── Task Verification ─────────────────────────────────────────────────────────

@router.post("/{task_id}/verify")
async def verify_task(task_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.task import Task, TaskAuditLog, TaskStatus
    from app.core.exceptions import NotFoundError, BadRequestError
    from app.utils.response import success_response
    stmt = select(Task).where(Task.id == task_id, Task.tenant_id == tenant_id, Task.is_deleted == False)
    task = (await db.execute(stmt)).scalar_one_or_none()
    if not task:
        raise NotFoundError("Task not found")
    if task.status != TaskStatus.COMPLETED:
        raise BadRequestError("Only completed tasks can be verified")
    task.is_verified = True
    task.reviewer_id = current_user.id
    log = TaskAuditLog(
        tenant_id=tenant_id, task_id=task_id, user_id=current_user.id,
        action="verified", field_name="is_verified", old_value="false", new_value="true",
    )
    db.add(log)
    await db.flush()
    return success_response({"task_id": str(task_id), "is_verified": True}, "Task verified")


# ── Bulk Create ───────────────────────────────────────────────────────────────

from pydantic import BaseModel as PydanticBase
from typing import List


class BulkTaskCreate(PydanticBase):
    client_ids: List[UUID]
    title: str
    description: str | None = None
    priority: str = "medium"
    due_date: str | None = None
    assigned_to: UUID | None = None
    tags: str | None = None


@router.post("/bulk-create", status_code=201)
async def bulk_create_tasks(payload: BulkTaskCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.task import Task, TaskStatus, TaskPriority
    from app.utils.response import success_response
    from datetime import datetime, timezone
    created = []
    for client_id in payload.client_ids:
        task = Task(
            tenant_id=tenant_id,
            title=payload.title,
            description=payload.description,
            status=TaskStatus.TODO,
            priority=payload.priority.upper() if payload.priority else TaskPriority.MEDIUM,
            client_id=client_id,
            assigned_to=payload.assigned_to,
            created_by=current_user.id,
            tags=payload.tags,
            due_date=datetime.fromisoformat(payload.due_date) if payload.due_date else None,
        )
        db.add(task)
        created.append(str(client_id))
    await db.flush()
    return success_response({"created_count": len(created), "client_ids": created}, "Bulk tasks created")


# ── Bulk Actions on Existing Tasks (Practive parity) ─────────────────────────

class BulkActionRequest(PydanticBase):
    task_ids: List[UUID]
    action: str          # "status" | "due_date" | "assign" | "delete" | "verify" | "unverify"
    value: str | None = None   # new status / ISO due_date / user_id UUID string


@router.post("/bulk-action")
async def bulk_task_action(
    payload: BulkActionRequest,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """
    Bulk actions on a list of tasks — matches Practive's task list bulk toolbar.
    Actions: status, due_date, assign, delete, verify, unverify.
    """
    from sqlalchemy import select, update as sa_update
    from app.models.task import Task, TaskStatus, TaskAuditLog
    from app.utils.response import success_response
    from app.core.exceptions import BadRequestError
    from datetime import datetime, timezone
    import uuid as _uuid

    if not payload.task_ids:
        raise BadRequestError("task_ids cannot be empty")

    allowed_actions = {"status", "due_date", "assign", "delete", "verify", "unverify"}
    if payload.action not in allowed_actions:
        raise BadRequestError(f"action must be one of: {', '.join(sorted(allowed_actions))}")

    # Verify all tasks belong to this tenant
    tasks = (await db.execute(
        select(Task).where(
            Task.id.in_(payload.task_ids),
            Task.tenant_id == tenant_id,
            Task.is_deleted == False,
        )
    )).scalars().all()

    if not tasks:
        raise BadRequestError("No matching tasks found")

    now = datetime.now(timezone.utc)
    affected = len(tasks)
    audit_entries = []

    if payload.action == "status":
        if not payload.value:
            raise BadRequestError("value (new status) is required for action=status")
        try:
            new_status = TaskStatus(payload.value.upper())
        except ValueError:
            raise BadRequestError(f"Invalid status: {payload.value}. Must be one of: {', '.join(s.value.lower() for s in TaskStatus)}")
        for task in tasks:
            old = str(task.status)
            task.status = new_status
            if new_status == TaskStatus.COMPLETED:
                task.completed_at = now
            audit_entries.append(TaskAuditLog(
                tenant_id=tenant_id, task_id=task.id, user_id=current_user.id,
                action="bulk_status_change", field_name="status",
                old_value=old, new_value=payload.value,
            ))

    elif payload.action == "due_date":
        if not payload.value:
            raise BadRequestError("value (ISO date) is required for action=due_date")
        try:
            new_due = datetime.fromisoformat(payload.value).replace(tzinfo=timezone.utc)
        except ValueError:
            raise BadRequestError("value must be a valid ISO date string")
        for task in tasks:
            old = task.due_date.isoformat() if task.due_date else None
            task.due_date = new_due
            audit_entries.append(TaskAuditLog(
                tenant_id=tenant_id, task_id=task.id, user_id=current_user.id,
                action="bulk_due_date_change", field_name="due_date",
                old_value=str(old), new_value=payload.value,
            ))

    elif payload.action == "assign":
        if not payload.value:
            raise BadRequestError("value (user UUID) is required for action=assign")
        try:
            assignee_id = _uuid.UUID(payload.value)
        except ValueError:
            raise BadRequestError("value must be a valid UUID")
        for task in tasks:
            old = str(task.assigned_to) if task.assigned_to else None
            task.assigned_to = assignee_id
            audit_entries.append(TaskAuditLog(
                tenant_id=tenant_id, task_id=task.id, user_id=current_user.id,
                action="bulk_assign", field_name="assigned_to",
                old_value=str(old), new_value=payload.value,
            ))

    elif payload.action == "delete":
        for task in tasks:
            task.is_deleted = True
            task.deleted_at = now

    elif payload.action == "verify":
        for task in tasks:
            if task.status == TaskStatus.COMPLETED:
                task.is_verified = True
                task.reviewer_id = current_user.id
                audit_entries.append(TaskAuditLog(
                    tenant_id=tenant_id, task_id=task.id, user_id=current_user.id,
                    action="bulk_verify", field_name="is_verified",
                    old_value="false", new_value="true",
                ))
            else:
                affected -= 1  # skip non-completed

    elif payload.action == "unverify":
        for task in tasks:
            task.is_verified = False
            audit_entries.append(TaskAuditLog(
                tenant_id=tenant_id, task_id=task.id, user_id=current_user.id,
                action="bulk_unverify", field_name="is_verified",
                old_value="true", new_value="false",
            ))

    for entry in audit_entries:
        db.add(entry)

    await db.flush()
    return success_response(
        {"action": payload.action, "affected": affected, "total_requested": len(payload.task_ids)},
        f"Bulk {payload.action} applied to {affected} task(s)"
    )


# ── To-Do CRUD ────────────────────────────────────────────────────────────────

from fastapi import APIRouter as _APIRouter

todos_router = _APIRouter()


@todos_router.get("")
async def list_todos(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    assigned_to: UUID | None = None,
    is_completed: bool | None = None,
    category: str | None = None,
):
    from sqlalchemy import select
    from app.models.task import Todo
    from app.utils.response import success_response
    from datetime import datetime, timezone

    stmt = select(Todo).where(Todo.tenant_id == tenant_id, Todo.is_deleted == False)
    if assigned_to:
        stmt = stmt.where(Todo.assigned_to == assigned_to)
    elif not current_user.role in ("admin", "super_admin", "manager"):
        stmt = stmt.where(Todo.assigned_to == current_user.id)
    if is_completed is not None:
        stmt = stmt.where(Todo.is_completed == is_completed)
    if category:
        stmt = stmt.where(Todo.category == category)
    stmt = stmt.order_by(Todo.due_date.asc().nullslast(), Todo.created_at.desc())
    todos = (await db.execute(stmt)).scalars().all()

    now = datetime.now(timezone.utc)
    result = []
    for t in todos:
        section = "upcoming"
        if t.is_completed:
            section = "completed"
        elif t.due_date and t.due_date.date() <= now.date():
            section = "today"
        result.append({
            "id": str(t.id), "title": t.title, "description": t.description,
            "is_completed": t.is_completed, "due_date": t.due_date.isoformat() if t.due_date else None,
            "priority": t.priority.lower() if isinstance(t.priority, str) else t.priority.value.lower(),
            "category": t.category, "repeat_rule": t.repeat_rule,
            "assigned_to": str(t.assigned_to) if t.assigned_to else None,
            "task_id": str(t.task_id) if t.task_id else None,
            "section": section, "created_at": t.created_at.isoformat(),
        })
    return success_response(result)


class TodoCreate(PydanticBase):
    title: str
    description: str | None = None
    due_date: str | None = None
    priority: str = "medium"
    category: str | None = None
    repeat_rule: str = "none"
    assigned_to: UUID | None = None
    task_id: UUID | None = None


class TodoUpdate(PydanticBase):
    title: str | None = None
    description: str | None = None
    due_date: str | None = None
    priority: str | None = None
    category: str | None = None
    repeat_rule: str | None = None
    assigned_to: UUID | None = None
    is_completed: bool | None = None
    task_id: UUID | None = None


@todos_router.post("", status_code=201)
async def create_todo(payload: TodoCreate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from app.models.task import Todo
    from app.utils.response import success_response
    from datetime import datetime
    todo = Todo(
        tenant_id=tenant_id,
        title=payload.title,
        description=payload.description,
        priority=payload.priority.upper() if payload.priority else "MEDIUM",
        category=payload.category,
        repeat_rule=payload.repeat_rule,
        assigned_to=payload.assigned_to or current_user.id,
        created_by=current_user.id,
        due_date=datetime.fromisoformat(payload.due_date) if payload.due_date else None,
        task_id=payload.task_id,
    )
    db.add(todo)
    await db.flush()
    return success_response({"id": str(todo.id), "title": todo.title}, "Todo created")


@todos_router.patch("/{todo_id}")
async def update_todo(todo_id: UUID, payload: TodoUpdate, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.task import Todo
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    from datetime import datetime, timezone
    stmt = select(Todo).where(Todo.id == todo_id, Todo.tenant_id == tenant_id, Todo.is_deleted == False)
    todo = (await db.execute(stmt)).scalar_one_or_none()
    if not todo:
        raise NotFoundError("Todo not found")
    data = payload.model_dump(exclude_none=True)
    if "due_date" in data and data["due_date"]:
        data["due_date"] = datetime.fromisoformat(data["due_date"])
    if "priority" in data and data["priority"]:
        data["priority"] = data["priority"].upper()
    if data.get("is_completed") and not todo.completed_at:
        data["completed_at"] = datetime.now(timezone.utc)
    for k, v in data.items():
        setattr(todo, k, v)
    await db.flush()
    return success_response({"id": str(todo.id), "is_completed": todo.is_completed}, "Todo updated")


@todos_router.post("/{todo_id}/toggle")
async def toggle_todo(todo_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.task import Todo
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    from datetime import datetime, timezone
    stmt = select(Todo).where(Todo.id == todo_id, Todo.tenant_id == tenant_id, Todo.is_deleted == False)
    todo = (await db.execute(stmt)).scalar_one_or_none()
    if not todo:
        raise NotFoundError("Todo not found")
    todo.is_completed = not todo.is_completed
    todo.completed_at = datetime.now(timezone.utc) if todo.is_completed else None
    await db.flush()
    return success_response({"id": str(todo.id), "is_completed": todo.is_completed})


@todos_router.delete("/{todo_id}", status_code=204)
async def delete_todo(todo_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    from sqlalchemy import select
    from app.models.task import Todo
    from app.core.exceptions import NotFoundError
    stmt = select(Todo).where(Todo.id == todo_id, Todo.tenant_id == tenant_id, Todo.is_deleted == False)
    todo = (await db.execute(stmt)).scalar_one_or_none()
    if not todo:
        raise NotFoundError("Todo not found")
    todo.is_deleted = True
    await db.flush()


# ── Task Templates ────────────────────────────────────────────────────────────

from pydantic import BaseModel as _TplBaseModel


class TaskTemplateCreate(_TplBaseModel):
    name: str
    description: str | None = None
    default_priority: str = "medium"
    default_status: str = "todo"
    estimated_hours: float | None = None
    checklist: list[str] | None = None
    tags: str | None = None


class TaskTemplateUpdate(_TplBaseModel):
    name: str | None = None
    description: str | None = None
    default_priority: str | None = None
    default_status: str | None = None
    estimated_hours: float | None = None
    checklist: list[str] | None = None
    tags: str | None = None


templates_router = _APIRouter()


@templates_router.get("")
async def list_task_templates(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    search: str | None = None,
):
    """List all task templates for the tenant."""
    from sqlalchemy import select
    from app.models.task import TaskTemplate
    from app.utils.response import success_response
    stmt = select(TaskTemplate).where(
        TaskTemplate.tenant_id == tenant_id,
        TaskTemplate.is_deleted == False,
    ).order_by(TaskTemplate.name)
    if search:
        stmt = stmt.where(TaskTemplate.name.ilike(f"%{search}%"))
    items = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(t.id),
        "name": t.name,
        "description": t.description,
        "default_priority": t.default_priority,
        "default_status": t.default_status,
        "estimated_hours": t.estimated_hours,
        "checklist": t.checklist or [],
        "tags": t.tags,
        "created_at": t.created_at.isoformat(),
    } for t in items])


@templates_router.post("", status_code=201)
async def create_task_template(
    payload: TaskTemplateCreate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Create a reusable task template."""
    from app.models.task import TaskTemplate
    from app.utils.response import success_response
    tpl = TaskTemplate(
        tenant_id=tenant_id,
        name=payload.name,
        description=payload.description,
        default_priority=payload.default_priority,
        default_status=payload.default_status,
        estimated_hours=payload.estimated_hours,
        checklist=payload.checklist or [],
        tags=payload.tags,
        created_by=current_user.id,
    )
    db.add(tpl)
    await db.flush()
    return success_response({"id": str(tpl.id), "name": tpl.name}, "Task template created")


@templates_router.patch("/{template_id}")
async def update_task_template(
    template_id: UUID,
    payload: TaskTemplateUpdate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Update a task template."""
    from sqlalchemy import select
    from app.models.task import TaskTemplate
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    stmt = select(TaskTemplate).where(
        TaskTemplate.id == template_id,
        TaskTemplate.tenant_id == tenant_id,
        TaskTemplate.is_deleted == False,
    )
    tpl = (await db.execute(stmt)).scalar_one_or_none()
    if not tpl:
        raise NotFoundError("Task template not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(tpl, k, v)
    await db.flush()
    return success_response({"id": str(tpl.id)}, "Updated")


@templates_router.delete("/{template_id}", status_code=204)
async def delete_task_template(
    template_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Delete a task template."""
    from sqlalchemy import select
    from app.models.task import TaskTemplate
    from app.core.exceptions import NotFoundError
    stmt = select(TaskTemplate).where(
        TaskTemplate.id == template_id,
        TaskTemplate.tenant_id == tenant_id,
        TaskTemplate.is_deleted == False,
    )
    tpl = (await db.execute(stmt)).scalar_one_or_none()
    if not tpl:
        raise NotFoundError("Task template not found")
    tpl.is_deleted = True
    await db.flush()


@templates_router.post("/{template_id}/create-task", status_code=201)
async def create_task_from_template(
    template_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    client_id: UUID | None = None,
    assigned_to: UUID | None = None,
    due_date: str | None = None,
    title_override: str | None = None,
):
    """Instantiate a new task from a template."""
    from sqlalchemy import select
    from app.models.task import TaskTemplate, Task, TaskStatus, TaskPriority
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    from datetime import datetime, timezone

    stmt = select(TaskTemplate).where(
        TaskTemplate.id == template_id,
        TaskTemplate.tenant_id == tenant_id,
        TaskTemplate.is_deleted == False,
    )
    tpl = (await db.execute(stmt)).scalar_one_or_none()
    if not tpl:
        raise NotFoundError("Task template not found")

    priority_map = {
        "urgent": TaskPriority.URGENT,
        "high": TaskPriority.HIGH,
        "medium": TaskPriority.MEDIUM,
        "low": TaskPriority.LOW,
    }
    status_map = {
        "todo": TaskStatus.TODO,
        "in_progress": TaskStatus.IN_PROGRESS,
    }

    task = Task(
        tenant_id=tenant_id,
        title=title_override or tpl.name,
        description=tpl.description,
        status=status_map.get(tpl.default_status, TaskStatus.TODO),
        priority=priority_map.get(tpl.default_priority, TaskPriority.MEDIUM),
        client_id=client_id,
        assigned_to=assigned_to,
        created_by=current_user.id,
        due_date=datetime.fromisoformat(due_date) if due_date else None,
        estimated_hours=tpl.estimated_hours,
        tags=tpl.tags,
    )
    db.add(task)
    await db.flush()

    # Copy checklist items
    if tpl.checklist:
        from app.models.task import ChecklistItem
        for item_text in tpl.checklist:
            db.add(ChecklistItem(
                task_id=task.id,
                tenant_id=tenant_id,
                title=item_text,
                is_completed=False,
            ))
        await db.flush()

    return success_response({
        "task_id": str(task.id),
        "title": task.title,
        "template_id": str(template_id),
    }, "Task created from template")


# ── Task Custom Fields ────────────────────────────────────────────────────────

from pydantic import BaseModel as _CFBase


class CustomFieldCreate(_CFBase):
    name: str
    field_type: str = "text"   # text | number | date | select
    options: list[str] | None = None
    is_required: bool = False
    sort_order: int = 0


class CustomFieldUpdate(_CFBase):
    name: str | None = None
    field_type: str | None = None
    options: list[str] | None = None
    is_required: bool | None = None
    sort_order: int | None = None


class CustomFieldValueSet(_CFBase):
    field_id: str
    value: str | None = None


# ── Field definitions (firm-level) ────────────────────────────────────────────

@router.get("/custom-fields")
async def list_custom_fields(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    """List all custom field definitions for this tenant."""
    from sqlalchemy import select
    from app.models.task import TaskCustomField
    from app.utils.response import success_response
    stmt = select(TaskCustomField).where(
        TaskCustomField.tenant_id == tenant_id,
        TaskCustomField.is_deleted == False,
    ).order_by(TaskCustomField.sort_order, TaskCustomField.created_at)
    fields = (await db.execute(stmt)).scalars().all()
    return success_response([{
        "id": str(f.id),
        "name": f.name,
        "field_type": f.field_type,
        "options": f.options or [],
        "is_required": f.is_required,
        "sort_order": f.sort_order,
        "created_at": f.created_at.isoformat(),
    } for f in fields])


@router.post("/custom-fields", status_code=201)
async def create_custom_field(
    payload: CustomFieldCreate,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Create a new custom field definition."""
    from app.models.task import TaskCustomField
    from app.utils.response import success_response
    field = TaskCustomField(
        tenant_id=tenant_id,
        name=payload.name,
        field_type=payload.field_type,
        options=payload.options,
        is_required=payload.is_required,
        sort_order=payload.sort_order,
    )
    db.add(field)
    await db.flush()
    return success_response({"id": str(field.id), "name": field.name}, "Custom field created")


@router.patch("/custom-fields/{field_id}")
async def update_custom_field(
    field_id: UUID,
    payload: CustomFieldUpdate,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Update a custom field definition."""
    from sqlalchemy import select
    from app.models.task import TaskCustomField
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response
    stmt = select(TaskCustomField).where(
        TaskCustomField.id == field_id,
        TaskCustomField.tenant_id == tenant_id,
        TaskCustomField.is_deleted == False,
    )
    field = (await db.execute(stmt)).scalar_one_or_none()
    if not field:
        raise NotFoundError("Custom field not found")
    for k, v in payload.model_dump(exclude_none=True).items():
        setattr(field, k, v)
    await db.flush()
    return success_response({"id": str(field.id)}, "Updated")


@router.delete("/custom-fields/{field_id}", status_code=204)
async def delete_custom_field(
    field_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Delete a custom field definition (soft delete)."""
    from sqlalchemy import select
    from app.models.task import TaskCustomField
    from app.core.exceptions import NotFoundError
    stmt = select(TaskCustomField).where(
        TaskCustomField.id == field_id,
        TaskCustomField.tenant_id == tenant_id,
        TaskCustomField.is_deleted == False,
    )
    field = (await db.execute(stmt)).scalar_one_or_none()
    if not field:
        raise NotFoundError("Custom field not found")
    field.is_deleted = True
    await db.flush()


# ── Per-task field values ─────────────────────────────────────────────────────

@router.get("/{task_id}/custom-fields")
async def get_task_custom_field_values(
    task_id: UUID,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Get all custom field values for a specific task (merged with field definitions)."""
    from sqlalchemy import select
    from app.models.task import TaskCustomField, TaskCustomFieldValue, Task
    from app.core.exceptions import NotFoundError
    from app.utils.response import success_response

    # Verify task belongs to tenant
    task = (await db.execute(
        select(Task).where(Task.id == task_id, Task.tenant_id == tenant_id, Task.is_deleted == False)
    )).scalar_one_or_none()
    if not task:
        raise NotFoundError("Task not found")

    # Load all field definitions
    fields = (await db.execute(
        select(TaskCustomField).where(
            TaskCustomField.tenant_id == tenant_id,
            TaskCustomField.is_deleted == False,
        ).order_by(TaskCustomField.sort_order)
    )).scalars().all()

    # Load existing values for this task
    values = (await db.execute(
        select(TaskCustomFieldValue).where(
            TaskCustomFieldValue.task_id == task_id,
            TaskCustomFieldValue.tenant_id == tenant_id,
            TaskCustomFieldValue.is_deleted == False,
        )
    )).scalars().all()
    values_map = {str(v.field_id): v.value for v in values}

    return success_response([{
        "field_id": str(f.id),
        "name": f.name,
        "field_type": f.field_type,
        "options": f.options or [],
        "is_required": f.is_required,
        "value": values_map.get(str(f.id)),
    } for f in fields])


@router.post("/{task_id}/custom-fields")
async def set_task_custom_field_values(
    task_id: UUID,
    payload: list[CustomFieldValueSet],
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    """Set (upsert) custom field values for a task."""
    from sqlalchemy import select
    from app.models.task import TaskCustomField, TaskCustomFieldValue, Task
    from app.core.exceptions import NotFoundError, BadRequestError
    from app.utils.response import success_response
    import uuid as _uuid

    task = (await db.execute(
        select(Task).where(Task.id == task_id, Task.tenant_id == tenant_id, Task.is_deleted == False)
    )).scalar_one_or_none()
    if not task:
        raise NotFoundError("Task not found")

    for item in payload:
        field_id = _uuid.UUID(item.field_id)

        # Verify field belongs to tenant
        field = (await db.execute(
            select(TaskCustomField).where(
                TaskCustomField.id == field_id,
                TaskCustomField.tenant_id == tenant_id,
                TaskCustomField.is_deleted == False,
            )
        )).scalar_one_or_none()
        if not field:
            raise BadRequestError(f"Custom field {item.field_id} not found")

        # Upsert value
        existing = (await db.execute(
            select(TaskCustomFieldValue).where(
                TaskCustomFieldValue.task_id == task_id,
                TaskCustomFieldValue.field_id == field_id,
                TaskCustomFieldValue.tenant_id == tenant_id,
                TaskCustomFieldValue.is_deleted == False,
            )
        )).scalar_one_or_none()

        if existing:
            existing.value = item.value
        else:
            db.add(TaskCustomFieldValue(
                id=_uuid.uuid4(),
                tenant_id=tenant_id,
                task_id=task_id,
                field_id=field_id,
                value=item.value,
            ))

    await db.flush()
    return success_response({"task_id": str(task_id), "updated": len(payload)}, "Custom field values saved")


# ── Task Export (SOW + Practive parity) ──────────────────────────────────────

@router.get("/export")
async def export_tasks(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    status: str | None = Query(None),
    priority: str | None = Query(None),
    assigned_to: UUID | None = Query(None),
    client_id: UUID | None = Query(None),
    search: str | None = Query(None),
    format: str = Query("csv", description="csv or excel"),
):
    """
    Export tasks to CSV or Excel.
    SOW Deliverable: 'Create and Export Task' (Practive parity).
    """
    import csv
    import io
    from sqlalchemy import select, or_
    from app.models.task import Task, TaskStatus
    from app.models.client import Client
    from app.models.user import User as UserModel
    from fastapi.responses import StreamingResponse, Response

    stmt = select(Task).where(Task.tenant_id == tenant_id, Task.is_deleted == False)
    if status:
        stmt = stmt.where(Task.status == status.upper())
    if priority:
        stmt = stmt.where(Task.priority == priority.upper())
    if assigned_to:
        stmt = stmt.where(Task.assigned_to == assigned_to)
    if client_id:
        stmt = stmt.where(Task.client_id == client_id)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(or_(Task.title.ilike(like), Task.description.ilike(like)))

    stmt = stmt.order_by(Task.created_at.desc()).limit(5000)
    tasks = (await db.execute(stmt)).scalars().all()

    # Batch-load client + assignee names
    client_ids = list({t.client_id for t in tasks if t.client_id})
    user_ids = list({t.assigned_to for t in tasks if t.assigned_to})
    client_map: dict = {}
    user_map: dict = {}
    if client_ids:
        rows = (await db.execute(select(Client.id, Client.display_name, Client.file_number, Client.client_group).where(Client.id.in_(client_ids)))).all()
        client_map = {str(r.id): {"name": r.display_name, "file_no": r.file_number or "", "group": r.client_group or ""} for r in rows}
    if user_ids:
        rows = (await db.execute(select(UserModel.id, UserModel.full_name).where(UserModel.id.in_(user_ids)))).all()
        user_map = {str(r.id): r.full_name for r in rows}

    if format == "excel":
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "Tasks"

            headers = ["#", "Title", "Status", "Priority", "Client", "File No.", "Group",
                       "Assigned To", "Due Date", "Estimated Hours", "Billable", "Verified", "Tags", "Created At"]
            header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
            for col, h in enumerate(headers, 1):
                cell = ws.cell(row=1, column=col, value=h)
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = header_fill
                cell.alignment = Alignment(horizontal="center")

            for i, task in enumerate(tasks, 1):
                client_info = client_map.get(str(task.client_id), {}) if task.client_id else {}
                ws.append([
                    i,
                    task.title,
                    str(task.status).replace("_", " ").title(),
                    str(task.priority).title(),
                    client_info.get("name", ""),
                    client_info.get("file_no", ""),
                    client_info.get("group", ""),
                    user_map.get(str(task.assigned_to), "") if task.assigned_to else "",
                    task.due_date.strftime("%d %b %Y") if task.due_date else "",
                    task.estimated_hours or "",
                    "Yes" if getattr(task, "is_billable", False) else "No",
                    "Yes" if task.is_verified else "No",
                    task.tags or "",
                    task.created_at.strftime("%d %b %Y") if task.created_at else "",
                ])

            # Auto-width columns
            for col in ws.columns:
                max_len = max((len(str(cell.value or "")) for cell in col), default=10)
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 40)

            buf = io.BytesIO()
            wb.save(buf)
            buf.seek(0)
            return Response(
                content=buf.getvalue(),
                media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                headers={"Content-Disposition": "attachment; filename=tasks.xlsx"},
            )
        except ImportError:
            pass  # fall through to CSV

    # CSV export
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["#", "Title", "Status", "Priority", "Client", "File No.", "Group",
                     "Assigned To", "Due Date", "Est. Hours", "Billable", "Verified", "Tags", "Created At"])
    for i, task in enumerate(tasks, 1):
        client_info = client_map.get(str(task.client_id), {}) if task.client_id else {}
        writer.writerow([
            i,
            task.title,
            str(task.status).replace("_", " ").title(),
            str(task.priority).title(),
            client_info.get("name", ""),
            client_info.get("file_no", ""),
            client_info.get("group", ""),
            user_map.get(str(task.assigned_to), "") if task.assigned_to else "",
            task.due_date.strftime("%d %b %Y") if task.due_date else "",
            task.estimated_hours or "",
            "Yes" if getattr(task, "is_billable", False) else "No",
            "Yes" if task.is_verified else "No",
            task.tags or "",
            task.created_at.strftime("%d %b %Y") if task.created_at else "",
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=tasks.csv"},
    )
