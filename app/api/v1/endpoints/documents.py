from uuid import UUID
from typing import Annotated
from fastapi import APIRouter, Depends, UploadFile, Query

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.schemas.document import DocumentResponse
from app.services.document import DocumentService

router = APIRouter()
StaffOrAbove = Annotated[User, Depends(has_role(Role.EMPLOYEE, Role.MANAGER, Role.ADMIN, Role.SUPER_ADMIN))]

# ── Stats (MUST be before /{id}) ──────────────────────────────────────────────
@router.get("/stats")
async def document_stats(db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = DocumentService(db)
    return await svc.get_stats(tenant_id=tenant_id)


# ── In/Out register (MUST be before /{id}) ────────────────────────────────────
from app.schemas.document import DocumentInOutCreate, DocumentInOutResponse


@router.post("/inout", response_model=DocumentInOutResponse, status_code=201)
async def log_document_inout(
    payload: DocumentInOutCreate,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    svc = DocumentService(db)
    return await svc.log_inout(tenant_id=tenant_id, payload=payload, handled_by=current_user.id)


@router.get("/inout", response_model=list[DocumentInOutResponse])
async def list_document_inout(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    client_id: UUID | None = Query(None),
    document_id: UUID | None = Query(None),
):
    svc = DocumentService(db)
    return await svc.list_inout(tenant_id=tenant_id, client_id=client_id, document_id=document_id)


# ── Document expiry alerts (MUST be before /{document_id}) ───────────────────
@router.get("/expiring")
async def list_expiring_documents(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    days: int = 30,
):
    """List DSC records and credentials expiring within the next N days."""
    from sqlalchemy import select
    from app.models.document import DSCRecord, CredentialVault
    from datetime import datetime, timezone, timedelta
    from app.utils.response import success_response

    now = datetime.now(timezone.utc)
    cutoff = now + timedelta(days=days)

    # DSC expiry (DateTime field)
    dsc_stmt = select(DSCRecord).where(
        DSCRecord.tenant_id == tenant_id,
        DSCRecord.is_deleted == False,
        DSCRecord.is_active == True,
        DSCRecord.expiry_date.isnot(None),
        DSCRecord.expiry_date >= now,
        DSCRecord.expiry_date <= cutoff,
    ).order_by(DSCRecord.expiry_date.asc())
    dscs = (await db.execute(dsc_stmt)).scalars().all()

    # Credential expiry (String field YYYY-MM-DD)
    cred_stmt = select(CredentialVault).where(
        CredentialVault.tenant_id == tenant_id,
        CredentialVault.is_deleted == False,
        CredentialVault.expiry_date.isnot(None),
    )
    creds = (await db.execute(cred_stmt)).scalars().all()

    results = []
    for d in dscs:
        results.append({
            "type": "dsc",
            "id": str(d.id),
            "name": d.holder_name,
            "client_id": str(d.client_id) if d.client_id else None,
            "expiry_date": d.expiry_date.isoformat() if d.expiry_date else None,
            "days_until_expiry": (d.expiry_date.replace(tzinfo=timezone.utc) - now).days,
        })

    for c in creds:
        if not c.expiry_date:
            continue
        try:
            exp = datetime.strptime(c.expiry_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
            if now <= exp <= cutoff:
                results.append({
                    "type": "credential",
                    "id": str(c.id),
                    "name": c.label,
                    "client_id": str(c.client_id) if c.client_id else None,
                    "expiry_date": c.expiry_date,
                    "days_until_expiry": (exp - now).days,
                })
        except ValueError:
            pass

    results.sort(key=lambda x: x["days_until_expiry"])
    return success_response(results)


# ── Upload ────────────────────────────────────────────────────────────────────
@router.post("/upload", status_code=201)
async def upload_document(
    file: UploadFile,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    client_id: UUID | None = None,
    task_id: UUID | None = None,
    folder: str | None = None,
    category: str | None = None,
    is_client_visible: bool = False,
):
    svc = DocumentService(db)
    result = await svc.upload(
        tenant_id=tenant_id, file=file, uploaded_by=current_user.id,
        client_id=client_id, task_id=task_id,
        folder=folder or category,
        is_client_visible=is_client_visible,
    )

    # Fire automated comm trigger when a document is shared with a client (best-effort)
    if is_client_visible and client_id:
        try:
            from app.workers.tasks import send_automated_comm_triggers
            send_automated_comm_triggers.apply_async(
                kwargs={
                    "event": "document_shared",
                    "tenant_id": str(tenant_id),
                    "client_id": str(client_id),
                    "resource_type": "document",
                    "resource_id": str(result.get("id", "")),
                    "extra": {"doc_name": result.get("name", file.filename)},
                },
                ignore_result=True,
            )
        except Exception:
            pass

    return result


# ── List ──────────────────────────────────────────────────────────────────────
@router.get("")
async def list_documents(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    client_id: UUID | None = Query(None),
    task_id: UUID | None = Query(None),
    category: str | None = Query(None),
    folder: str | None = Query(None),
    file_type: str | None = Query(None),
    search: str | None = Query(None),
):
    svc = DocumentService(db)
    return await svc.list_documents(
        tenant_id=tenant_id, page=page, page_size=page_size,
        client_id=client_id, task_id=task_id,
        category=category or folder, file_type=file_type, search=search,
    )


# ── New version (MUST be before /{id}) ───────────────────────────────────────
@router.post("/{document_id}/new-version", status_code=201)
async def upload_new_version(
    document_id: UUID,
    file: UploadFile,
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
):
    svc = DocumentService(db)
    return await svc.upload_new_version(
        document_id=document_id, tenant_id=tenant_id,
        file=file, uploaded_by=current_user.id,
    )


# ── Get single ────────────────────────────────────────────────────────────────
@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(document_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = DocumentService(db)
    return await svc.get_document(document_id=document_id, tenant_id=tenant_id)


# ── Download ──────────────────────────────────────────────────────────────────
@router.get("/{document_id}/download")
async def download_document(document_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = DocumentService(db)
    return await svc.get_download_response(document_id=document_id, tenant_id=tenant_id)


# ── Delete ────────────────────────────────────────────────────────────────────
@router.delete("/{document_id}", status_code=204)
async def delete_document(document_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = DocumentService(db)
    await svc.delete_document(document_id=document_id, tenant_id=tenant_id)


# ── Version history ───────────────────────────────────────────────────────────
@router.get("/{document_id}/versions")
async def get_document_versions(document_id: UUID, db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove):
    svc = DocumentService(db)
    return await svc.get_versions(document_id=document_id, tenant_id=tenant_id)


# ── Bulk ZIP download ─────────────────────────────────────────────────────────
@router.post("/bulk-download")
async def bulk_download_documents(
    db: DBSession, tenant_id: TenantID, current_user: StaffOrAbove,
    document_ids: list[UUID] | None = None,
    client_id: UUID | None = None,
    folder: str | None = None,
):
    """Download multiple documents as a ZIP archive."""
    import zipfile
    import io
    import os
    from sqlalchemy import select
    from app.models.document import Document
    from app.core.config import settings as cfg
    from fastapi.responses import StreamingResponse

    stmt = select(Document).where(
        Document.tenant_id == tenant_id,
        Document.is_deleted == False,
    )
    if document_ids:
        stmt = stmt.where(Document.id.in_(document_ids))
    if client_id:
        stmt = stmt.where(Document.client_id == client_id)
    if folder:
        stmt = stmt.where(Document.folder == folder)

    docs = (await db.execute(stmt)).scalars().all()
    if not docs:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("No documents found")

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for doc in docs:
            file_path = os.path.join(cfg.LOCAL_UPLOAD_DIR, doc.file_path) if doc.file_path else None
            if file_path and os.path.exists(file_path):
                zf.write(file_path, arcname=doc.name or os.path.basename(file_path))
            else:
                # Write placeholder for missing files
                zf.writestr(f"{doc.name or doc.id}.txt", f"File not found on disk: {doc.file_path}")

    zip_buffer.seek(0)
    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=documents.zip"},
    )



