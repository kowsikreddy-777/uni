from uuid import UUID
from typing import Annotated, Optional
from fastapi import APIRouter, Depends, Query

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.schemas.compliance import (
    ComplianceCreate, ComplianceUpdate, ComplianceResponse, ComplianceListResponse,
)
from app.services.compliance import ComplianceService
from app.utils.response import success_response

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]
AdminOrAbove = Annotated[User, Depends(has_role(Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]


@router.get("/stats")
async def get_compliance_stats(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Return overdue / upcoming / completed counts with auto-status recalculation."""
    from sqlalchemy import select, func, case
    from app.models.compliance import ComplianceCalendar, ComplianceStatus
    from datetime import datetime, timezone, timedelta

    now = datetime.now(timezone.utc)
    upcoming_threshold = now + timedelta(days=30)

    # Auto-update stale statuses in bulk
    from sqlalchemy import update as sa_update
    await db.execute(
        sa_update(ComplianceCalendar)
        .where(
            ComplianceCalendar.tenant_id == tenant_id,
            ComplianceCalendar.is_deleted == False,
            ComplianceCalendar.status != ComplianceStatus.COMPLETED,
            ComplianceCalendar.due_date < now,
        )
        .values(status=ComplianceStatus.OVERDUE)
    )
    await db.execute(
        sa_update(ComplianceCalendar)
        .where(
            ComplianceCalendar.tenant_id == tenant_id,
            ComplianceCalendar.is_deleted == False,
            ComplianceCalendar.status != ComplianceStatus.COMPLETED,
            ComplianceCalendar.due_date >= now,
        )
        .values(status=ComplianceStatus.UPCOMING)
    )
    await db.commit()

    stmt = select(
        func.count(ComplianceCalendar.id).label("total"),
        func.sum(case((ComplianceCalendar.status == ComplianceStatus.OVERDUE, 1), else_=0)).label("overdue"),
        func.sum(case((ComplianceCalendar.status == ComplianceStatus.UPCOMING, 1), else_=0)).label("upcoming"),
        func.sum(case((ComplianceCalendar.status == ComplianceStatus.DUE_TODAY, 1), else_=0)).label("due_today"),
        func.sum(case((ComplianceCalendar.status == ComplianceStatus.COMPLETED, 1), else_=0)).label("completed"),
    ).where(
        ComplianceCalendar.tenant_id == tenant_id,
        ComplianceCalendar.is_deleted == False,
    )
    row = (await db.execute(stmt)).one()

    return success_response({
        "total": row.total or 0,
        "overdue": row.overdue or 0,
        "upcoming": (row.upcoming or 0) + (row.due_today or 0),
        "completed": row.completed or 0,
    })


@router.get("")
async def list_compliance(
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    status: Optional[str] = None,
    form_type: Optional[str] = None,
    client_id: Optional[UUID] = None,
    search: Optional[str] = None,
):
    """List compliance calendar entries with client + assignee names."""
    from sqlalchemy import select, func, or_
    from app.models.compliance import ComplianceCalendar, ComplianceStatus
    from app.models.client import Client
    from app.models.user import User as UserModel
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc)

    stmt = select(ComplianceCalendar).where(
        ComplianceCalendar.tenant_id == tenant_id,
        ComplianceCalendar.is_deleted == False,
    )
    count_stmt = select(func.count()).select_from(ComplianceCalendar).where(
        ComplianceCalendar.tenant_id == tenant_id,
        ComplianceCalendar.is_deleted == False,
    )

    if status and status != "all":
        stmt = stmt.where(ComplianceCalendar.status == status)
        count_stmt = count_stmt.where(ComplianceCalendar.status == status)
    if form_type:
        stmt = stmt.where(ComplianceCalendar.form_type == form_type)
        count_stmt = count_stmt.where(ComplianceCalendar.form_type == form_type)
    if client_id:
        stmt = stmt.where(ComplianceCalendar.client_id == client_id)
        count_stmt = count_stmt.where(ComplianceCalendar.client_id == client_id)
    if search:
        like = f"%{search}%"
        f = or_(ComplianceCalendar.title.ilike(like), ComplianceCalendar.form_type.ilike(like))
        stmt = stmt.where(f)
        count_stmt = count_stmt.where(f)

    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.order_by(ComplianceCalendar.due_date.asc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = (await db.execute(stmt)).scalars().all()

    # Batch-load client + user names
    client_ids = {i.client_id for i in items if i.client_id}
    user_ids = {i.assigned_to for i in items if i.assigned_to}
    clients_map: dict = {}
    users_map: dict = {}
    if client_ids:
        rows = (await db.execute(select(Client.id, Client.display_name).where(Client.id.in_(client_ids)))).all()
        clients_map = {str(r.id): r.display_name for r in rows}
    if user_ids:
        rows = (await db.execute(select(UserModel.id, UserModel.full_name).where(UserModel.id.in_(user_ids)))).all()
        users_map = {str(r.id): r.full_name for r in rows}

    result = []
    for item in items:
        # Compute live status
        if item.status != ComplianceStatus.COMPLETED:
            if item.due_date < now:
                live_status = "overdue"
            else:
                live_status = "upcoming"
        else:
            live_status = "completed"

        result.append({
            "id": str(item.id),
            "title": item.title,
            "description": item.description,
            "industry": item.industry,
            "form_type": item.form_type,
            "frequency": item.frequency,
            "due_date": item.due_date.isoformat(),
            "status": live_status,
            "client_id": str(item.client_id) if item.client_id else None,
            "client_name": clients_map.get(str(item.client_id)) if item.client_id else None,
            "assigned_to": str(item.assigned_to) if item.assigned_to else None,
            "assignee_name": users_map.get(str(item.assigned_to)) if item.assigned_to else None,
            "auto_task_generated": item.auto_task_generated,
            "task_id": str(item.task_id) if item.task_id else None,
            "notes": item.notes,
            "reminder_days_before": item.reminder_days_before,
            "created_at": item.created_at.isoformat(),
        })

    return success_response({"items": result, "total": total, "page": page, "page_size": page_size})


@router.post("", status_code=201)
async def create_compliance(
    payload: ComplianceCreate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    svc = ComplianceService(db)
    item = await svc.create_compliance(tenant_id=tenant_id, payload=payload)
    return success_response(item.model_dump(mode="json"), "Compliance entry created")


@router.get("/government-sync")
async def government_api_sync_status(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    from sqlalchemy import select, func
    from app.models.compliance import ComplianceCalendar

    stmt = select(
        func.count(ComplianceCalendar.id).label("total"),
        func.count(ComplianceCalendar.id).filter(ComplianceCalendar.govt_api_ref.isnot(None)).label("synced"),
        func.max(ComplianceCalendar.last_synced_at).label("last_sync_at"),
    ).where(
        ComplianceCalendar.tenant_id == tenant_id,
        ComplianceCalendar.is_deleted == False,
    )
    row = (await db.execute(stmt)).one()
    return success_response({
        "total_entries": row.total,
        "synced_with_govt_api": row.synced or 0,
        "last_sync_at": row.last_sync_at.isoformat() if row.last_sync_at else None,
    })


@router.get("/{compliance_id}")
async def get_compliance(
    compliance_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    svc = ComplianceService(db)
    item = await svc.get_compliance(compliance_id=compliance_id, tenant_id=tenant_id)
    return success_response(item.model_dump(mode="json"))


@router.patch("/{compliance_id}/complete")
async def mark_complete(
    compliance_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: StaffOrAbove,
):
    """Mark a compliance item as completed."""
    from app.models.compliance import ComplianceCalendar, ComplianceStatus
    from sqlalchemy import update as sa_update
    from datetime import datetime, timezone

    result = await db.execute(
        sa_update(ComplianceCalendar)
        .where(
            ComplianceCalendar.id == compliance_id,
            ComplianceCalendar.tenant_id == tenant_id,
            ComplianceCalendar.is_deleted == False,
        )
        .values(status=ComplianceStatus.COMPLETED, updated_at=datetime.now(timezone.utc))
        .returning(ComplianceCalendar.id)
    )
    await db.commit()
    if not result.scalar_one_or_none():
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Compliance entry not found")
    return success_response({"id": str(compliance_id), "status": "completed"}, "Marked as completed")


@router.patch("/{compliance_id}")
async def update_compliance(
    compliance_id: UUID,
    payload: ComplianceUpdate,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    svc = ComplianceService(db)
    item = await svc.update_compliance(
        compliance_id=compliance_id, tenant_id=tenant_id, payload=payload
    )
    return success_response(item.model_dump(mode="json"), "Compliance entry updated")


@router.delete("/{compliance_id}", status_code=204)
async def delete_compliance(
    compliance_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    svc = ComplianceService(db)
    await svc.delete_compliance(compliance_id=compliance_id, tenant_id=tenant_id)


@router.post("/{compliance_id}/generate-task")
async def generate_task_from_compliance(
    compliance_id: UUID,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    svc = ComplianceService(db)
    task = await svc.generate_task(
        compliance_id=compliance_id, tenant_id=tenant_id, current_user_id=current_user.id
    )
    return success_response(task, "Task generated from compliance entry")


# ── Bulk Import ───────────────────────────────────────────────────────────────
from fastapi import UploadFile, File


@router.post("/import")
async def bulk_import_compliance(
    file: UploadFile,
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """
    Bulk import compliance items from CSV.
    Expected columns: title, compliance_type, due_date, client_id (optional), description (optional)
    """
    import csv
    import io
    from datetime import datetime, timezone
    from app.models.compliance import ComplianceCalendar, ComplianceStatus, ComplianceFrequency

    content = await file.read()
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))

    created = 0
    errors = []
    for i, row in enumerate(reader, start=2):
        try:
            title = row.get("title", "").strip()
            if not title:
                errors.append(f"Row {i}: title is required")
                continue

            due_date_str = row.get("due_date", "").strip()
            due_date = None
            if due_date_str:
                for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
                    try:
                        due_date = datetime.strptime(due_date_str, fmt).replace(tzinfo=timezone.utc)
                        break
                    except ValueError:
                        continue

            if not due_date:
                errors.append(f"Row {i}: invalid or missing due_date")
                continue

            frequency_str = row.get("frequency", "monthly").strip().lower()
            try:
                frequency = ComplianceFrequency(frequency_str)
            except ValueError:
                frequency = ComplianceFrequency.MONTHLY

            client_id_str = row.get("client_id", "").strip()
            client_id = None
            if client_id_str:
                try:
                    import uuid as _uuid
                    client_id = _uuid.UUID(client_id_str)
                except ValueError:
                    pass

            item = ComplianceCalendar(
                tenant_id=tenant_id,
                title=title,
                industry=row.get("industry", "ca").strip() or "ca",
                form_type=row.get("form_type", "").strip() or None,
                frequency=frequency,
                status=ComplianceStatus.UPCOMING,
                due_date=due_date,
                client_id=client_id,
                description=row.get("description", "").strip() or None,
            )
            db.add(item)
            created += 1
        except Exception as e:
            errors.append(f"Row {i}: {str(e)}")

    await db.flush()
    return success_response({
        "created": created,
        "errors": errors,
        "total_rows": created + len(errors),
    }, f"Imported {created} compliance items")


# ── Report Export ─────────────────────────────────────────────────────────────

@router.get("/export")
async def export_compliance_report(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    status: Optional[str] = Query(None),
    form_type: Optional[str] = Query(None),
    client_id: Optional[UUID] = Query(None),
    format: str = Query("csv", description="csv or pdf"),
):
    """Export compliance items as CSV or PDF."""
    import csv
    import io
    from sqlalchemy import select
    from app.models.compliance import ComplianceCalendar
    from fastapi.responses import StreamingResponse, Response

    stmt = select(ComplianceCalendar).where(
        ComplianceCalendar.tenant_id == tenant_id,
        ComplianceCalendar.is_deleted == False,
    )
    if status:
        stmt = stmt.where(ComplianceCalendar.status == status)
    if form_type:
        stmt = stmt.where(ComplianceCalendar.form_type == form_type)
    if client_id:
        stmt = stmt.where(ComplianceCalendar.client_id == client_id)

    items = (await db.execute(stmt.order_by(ComplianceCalendar.due_date.asc()))).scalars().all()

    if format == "pdf":
        from app.utils.pdf import generate_compliance_report_pdf
        pdf_bytes = generate_compliance_report_pdf(items)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=compliance-report.pdf"},
        )

    # CSV export
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Title", "Form Type", "Frequency", "Status", "Due Date", "Client ID", "Description"])
    for item in items:
        writer.writerow([
            item.title,
            item.form_type or "",
            item.frequency.value if hasattr(item.frequency, "value") else str(item.frequency),
            item.status.value if hasattr(item.status, "value") else str(item.status),
            item.due_date.strftime("%Y-%m-%d") if item.due_date else "",
            str(item.client_id) if item.client_id else "",
            item.description or "",
        ])
    output.seek(0)
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=compliance-report.csv"},
    )
