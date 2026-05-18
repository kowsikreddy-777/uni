import os
import uuid
from uuid import UUID
from fastapi import UploadFile
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.base import BaseRepository
from app.models.document import Document
from app.schemas.document import DocumentResponse
from app.core.config import settings
from app.core.exceptions import NotFoundError
from app.utils.response import success_response

ALLOWED_MIME_TYPES = {
    "application/pdf", "image/jpeg", "image/png", "image/gif", "image/webp",
    "application/msword",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "application/vnd.ms-excel",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "text/plain", "text/csv",
    "application/zip", "application/x-zip-compressed",
}
MAX_FILE_SIZE = 50 * 1024 * 1024  # 50 MB


def _file_type_from_mime(mime: str | None) -> str:
    if not mime:
        return "other"
    if "pdf" in mime:
        return "pdf"
    if mime.startswith("image/"):
        return "image"
    if "word" in mime or "document" in mime:
        return "doc"
    if "excel" in mime or "spreadsheet" in mime or "csv" in mime:
        return "spreadsheet"
    if "zip" in mime:
        return "zip"
    return "other"


class DocumentService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = BaseRepository(Document, db)

    async def get_stats(self, tenant_id: str) -> dict:
        stmt = select(Document).where(Document.tenant_id == tenant_id, Document.is_deleted == False)
        docs = (await self.db.execute(stmt)).scalars().all()

        categories = ["Contracts", "Invoices", "Tax Returns", "Agreements", "Reports", "Other"]
        counts: dict[str, int] = {"All": len(docs)}
        for cat in categories:
            counts[cat] = sum(1 for d in docs if (d.folder or "Other") == cat)

        total_size = sum(d.file_size or 0 for d in docs)
        return success_response({
            "total": len(docs),
            "total_size": total_size,
            "by_category": counts,
        }, "Document stats")

    async def upload(
        self, tenant_id: str, file: UploadFile, uploaded_by: UUID,
        client_id: UUID | None = None, task_id: UUID | None = None,
        folder: str | None = None, is_client_visible: bool = False,
    ) -> dict:
        content = await file.read()
        if len(content) > MAX_FILE_SIZE:
            from app.core.exceptions import BadRequestError
            raise BadRequestError("File exceeds 50 MB limit")

        safe_folder = folder or "Other"
        file_key = f"{tenant_id}/{safe_folder}/{uuid.uuid4()}_{file.filename}"

        if settings.STORAGE_BACKEND == "s3":
            file_path = await self._upload_s3(file_key, content, file.content_type)
        else:
            file_path = await self._upload_local(file_key, content)

        doc = await self.repo.create(
            tenant_id=tenant_id,
            name=file.filename,
            original_filename=file.filename,
            file_path=file_path,
            file_size=len(content),
            mime_type=file.content_type,
            client_id=client_id,
            task_id=task_id,
            uploaded_by=uploaded_by,
            folder=safe_folder,
            is_client_visible=is_client_visible,
        )
        return self._serialize(doc)

    async def list_documents(
        self, tenant_id: str, page: int, page_size: int,
        client_id: UUID | None, task_id: UUID | None,
        category: str | None, file_type: str | None, search: str | None,
    ) -> dict:
        from app.models.user import User

        stmt = select(Document).where(Document.tenant_id == tenant_id, Document.is_deleted == False)
        if client_id:
            stmt = stmt.where(Document.client_id == client_id)
        if task_id:
            stmt = stmt.where(Document.task_id == task_id)
        if category and category.lower() != "all":
            stmt = stmt.where(Document.folder == category)
        if file_type:
            # filter by mime_type prefix
            if file_type == "pdf":
                stmt = stmt.where(Document.mime_type == "application/pdf")
            elif file_type == "image":
                stmt = stmt.where(Document.mime_type.like("image/%"))
            elif file_type == "doc":
                stmt = stmt.where(Document.mime_type.like("%word%"))
        if search:
            stmt = stmt.where(Document.name.ilike(f"%{search}%"))

        total = (await self.db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
        stmt = stmt.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
        docs = (await self.db.execute(stmt)).scalars().all()

        # Batch-load uploader names
        uploader_ids = list({d.uploaded_by for d in docs})
        uploader_map: dict[str, str] = {}
        if uploader_ids:
            rows = (await self.db.execute(select(User.id, User.full_name).where(User.id.in_(uploader_ids)))).all()
            uploader_map = {str(r.id): r.full_name for r in rows}

        items = [self._serialize(d, uploader_map.get(str(d.uploaded_by), "Unknown")) for d in docs]
        return {"items": items, "total": total, "page": page, "page_size": page_size}

    async def get_document(self, document_id: UUID, tenant_id: str) -> DocumentResponse:
        doc = await self.repo.get_by_id(document_id, tenant_id)
        if not doc:
            raise NotFoundError("Document not found")
        return DocumentResponse.model_validate(doc)

    async def get_download_response(self, document_id: UUID, tenant_id: str):
        doc = await self.repo.get_by_id(document_id, tenant_id)
        if not doc:
            raise NotFoundError("Document not found")

        if settings.STORAGE_BACKEND == "s3":
            url = await self._presigned_url(doc.file_path)
            return success_response({"url": url, "filename": doc.original_filename}, "Download URL")

        # Local: serve file directly
        full_path = os.path.join(settings.LOCAL_UPLOAD_DIR, doc.file_path)
        if not os.path.exists(full_path):
            raise NotFoundError("File not found on disk")

        from fastapi.responses import FileResponse
        return FileResponse(
            path=full_path,
            filename=doc.original_filename,
            media_type=doc.mime_type or "application/octet-stream",
        )

    async def get_download_url(self, document_id: UUID, tenant_id: str) -> dict:
        doc = await self.repo.get_by_id(document_id, tenant_id)
        if not doc:
            raise NotFoundError("Document not found")
        if settings.STORAGE_BACKEND == "s3":
            url = await self._presigned_url(doc.file_path)
        else:
            url = f"/api/v1/documents/{document_id}/download"
        return {"url": url, "filename": doc.original_filename}

    async def delete_document(self, document_id: UUID, tenant_id: str):
        deleted = await self.repo.soft_delete(document_id, tenant_id)
        if not deleted:
            raise NotFoundError("Document not found")

    async def get_versions(self, document_id: UUID, tenant_id: str) -> dict:
        """Return all versions of a document (same name, same folder)."""
        doc = await self.repo.get_by_id(document_id, tenant_id)
        if not doc:
            raise NotFoundError("Document not found")

        stmt = (
            select(Document)
            .where(
                Document.tenant_id == tenant_id,
                Document.name == doc.name,
                Document.folder == doc.folder,
                Document.is_deleted == False,
            )
            .order_by(Document.version.asc())
        )
        versions = (await self.db.execute(stmt)).scalars().all()
        return success_response([self._serialize(v) for v in versions], "Version history")

    async def upload_new_version(
        self, document_id: UUID, tenant_id: str,
        file: UploadFile, uploaded_by: UUID,
    ) -> dict:
        existing = await self.repo.get_by_id(document_id, tenant_id)
        if not existing:
            raise NotFoundError("Document not found")

        content = await file.read()
        file_key = f"{tenant_id}/{existing.folder or 'Other'}/{uuid.uuid4()}_{file.filename}"

        if settings.STORAGE_BACKEND == "s3":
            file_path = await self._upload_s3(file_key, content, file.content_type)
        else:
            file_path = await self._upload_local(file_key, content)

        doc = await self.repo.create(
            tenant_id=tenant_id,
            name=existing.name,
            original_filename=file.filename,
            file_path=file_path,
            file_size=len(content),
            mime_type=file.content_type,
            client_id=existing.client_id,
            task_id=existing.task_id,
            uploaded_by=uploaded_by,
            folder=existing.folder,
            is_client_visible=existing.is_client_visible,
            version=existing.version + 1,
        )
        return self._serialize(doc)

    async def log_inout(self, tenant_id: str, payload, handled_by: UUID):
        from app.models.document import DocumentInOutRegister
        from app.schemas.document import DocumentInOutResponse
        from datetime import datetime, timezone
        repo = BaseRepository(DocumentInOutRegister, self.db)
        data = payload.model_dump(exclude_none=True)
        # action_date defaults to now if not provided
        if "action_date" not in data:
            data["action_date"] = datetime.now(timezone.utc)
        entry = await repo.create(tenant_id=tenant_id, handled_by=handled_by, **data)
        return DocumentInOutResponse.model_validate(entry)

    async def list_inout(self, tenant_id: str, client_id: UUID | None, document_id: UUID | None) -> list:
        from app.models.document import DocumentInOutRegister
        from app.schemas.document import DocumentInOutResponse
        repo = BaseRepository(DocumentInOutRegister, self.db)
        filters = {}
        if client_id:
            filters["client_id"] = client_id
        if document_id:
            filters["document_id"] = document_id
        entries, _ = await repo.list(tenant_id=tenant_id, filters=filters)
        return [DocumentInOutResponse.model_validate(e) for e in entries]

    # ── Storage helpers ───────────────────────────────────────────────────────
    async def _upload_local(self, key: str, content: bytes) -> str:
        path = os.path.join(settings.LOCAL_UPLOAD_DIR, key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)
        return key

    async def _upload_s3(self, key: str, content: bytes, content_type: str) -> str:
        import boto3
        s3 = boto3.client(
            "s3",
            aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
            aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
            region_name=settings.AWS_REGION,
        )
        s3.put_object(Bucket=settings.AWS_S3_BUCKET, Key=key, Body=content,
                      ContentType=content_type or "application/octet-stream")
        return key

    async def _presigned_url(self, key: str, expires: int = 3600) -> str:
        import boto3
        s3 = boto3.client("s3", aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
                          aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
                          region_name=settings.AWS_REGION)
        return s3.generate_presigned_url("get_object",
                                         Params={"Bucket": settings.AWS_S3_BUCKET, "Key": key},
                                         ExpiresIn=expires)

    def _serialize(self, doc: Document, uploaded_by_name: str = "Unknown") -> dict:
        return {
            "id": str(doc.id),
            "name": doc.name,
            "original_filename": doc.original_filename,
            "file_size": doc.file_size,
            "mime_type": doc.mime_type,
            "file_type": _file_type_from_mime(doc.mime_type),
            "version": doc.version,
            "client_id": str(doc.client_id) if doc.client_id else None,
            "task_id": str(doc.task_id) if doc.task_id else None,
            "folder": doc.folder or "Other",
            "is_client_visible": doc.is_client_visible,
            "tags": doc.tags,
            "uploaded_by": str(doc.uploaded_by),
            "uploaded_by_name": uploaded_by_name,
            "created_at": doc.created_at.isoformat() if doc.created_at else None,
        }
