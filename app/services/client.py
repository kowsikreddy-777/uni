import csv
import io
from uuid import UUID
from fastapi import UploadFile

from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories.client import ClientRepository
from app.schemas.client import ClientCreate, ClientUpdate, ClientResponse, ClientListResponse
from app.core.exceptions import NotFoundError, ConflictError
from app.db.redis import RedisCache

cache = RedisCache(prefix="clients")


class ClientService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.repo = ClientRepository(db)

    async def list_clients(
        self,
        tenant_id: str,
        page: int,
        page_size: int,
        search: str | None,
        status: str | None,
        client_type: str | None,
        assigned_to: UUID | None,
        sort_by: str,
        sort_order: str,
        client_group: str | None = None,
        file_number: str | None = None,
    ) -> ClientListResponse:
        clients, total = await self.repo.search(
            tenant_id=tenant_id,
            search=search,
            status=status,
            client_type=client_type,
            assigned_to=assigned_to,
            page=page,
            page_size=page_size,
            sort_by=sort_by,
            sort_order=sort_order,
            client_group=client_group,
            file_number=file_number,
        )
        return ClientListResponse(
            items=[ClientResponse.model_validate(c) for c in clients],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_client(self, client_id: UUID, tenant_id: str) -> ClientResponse:
        # Try cache first
        cached = await cache.get(f"{tenant_id}:{client_id}")
        if cached:
            return ClientResponse(**cached)

        client = await self.repo.get_by_id(client_id, tenant_id)
        if not client:
            raise NotFoundError("Client not found")

        response = ClientResponse.model_validate(client)
        await cache.set(f"{tenant_id}:{client_id}", response.model_dump())
        return response

    async def create_client(self, tenant_id: str, payload: ClientCreate, created_by: UUID) -> ClientResponse:
        # Duplicate PAN check
        if payload.pan:
            existing = await self.repo.get_by_pan(payload.pan, tenant_id)
            if existing:
                raise ConflictError(f"Client with PAN {payload.pan} already exists")

        client = await self.repo.create(
            tenant_id=tenant_id,
            **payload.model_dump(exclude_none=True),
        )
        return ClientResponse.model_validate(client)

    async def update_client(self, client_id: UUID, tenant_id: str, payload: ClientUpdate, updated_by: UUID) -> ClientResponse:
        client = await self.repo.update(
            id=client_id,
            tenant_id=tenant_id,
            **payload.model_dump(exclude_none=True),
        )
        if not client:
            raise NotFoundError("Client not found")

        # Invalidate cache
        await cache.delete(f"{tenant_id}:{client_id}")
        return ClientResponse.model_validate(client)

    async def soft_delete_client(self, client_id: UUID, tenant_id: str):
        deleted = await self.repo.soft_delete(client_id, tenant_id)
        if not deleted:
            raise NotFoundError("Client not found")
        await cache.delete(f"{tenant_id}:{client_id}")

    async def bulk_import(self, tenant_id: str, file: UploadFile) -> dict:
        content = await file.read()
        filename = (file.filename or "").lower()

        # Parse rows from CSV or XLSX
        rows: list[dict] = []
        if filename.endswith(".xlsx") or filename.endswith(".xls"):
            try:
                import openpyxl
            except ImportError:
                from app.core.exceptions import BadRequestError
                raise BadRequestError("openpyxl is required for XLSX import. Install it with: pip install openpyxl")
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
            ws = wb.active
            headers: list[str] = []
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i == 0:
                    headers = [str(c).strip().lower() if c else "" for c in row]
                else:
                    rows.append({headers[j]: (str(v).strip() if v is not None else "") for j, v in enumerate(row)})
            wb.close()
        else:
            # Default: CSV (UTF-8 with BOM fallback)
            try:
                text = content.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = content.decode("latin-1")
            reader = csv.DictReader(io.StringIO(text))
            rows = [dict(r) for r in reader]

        created, skipped, errors = 0, 0, []

        # Normalise common header aliases
        _alias = {
            "name": ["name", "display_name", "client name", "company name", "firm name"],
            "email": ["email", "email address", "e-mail"],
            "phone": ["phone", "mobile", "contact", "phone number", "mobile number"],
            "pan": ["pan", "pan number", "pan no"],
            "gstin": ["gstin", "gst", "gst number", "gstin number"],
            "city": ["city"],
            "state": ["state"],
            "address": ["address"],
            "client_type": ["type", "client_type", "client type"],
        }

        def _get(row: dict, field: str) -> str:
            for alias in _alias.get(field, [field]):
                for k, v in row.items():
                    if k.strip().lower() == alias:
                        return str(v).strip() if v else ""
            return ""

        for row in rows:
            try:
                name = _get(row, "name")
                if not name:
                    skipped += 1
                    continue
                payload = ClientCreate(
                    display_name=name,
                    email=_get(row, "email") or None,
                    phone=_get(row, "phone") or None,
                    pan=_get(row, "pan") or None,
                    gstin=_get(row, "gstin") or None,
                    city=_get(row, "city") or None,
                    state=_get(row, "state") or None,
                    address=_get(row, "address") or None,
                    client_type=_get(row, "client_type") or "individual",
                )
                if payload.pan:
                    existing = await self.repo.get_by_pan(payload.pan, tenant_id)
                    if existing:
                        skipped += 1
                        continue
                await self.repo.create(tenant_id=tenant_id, **payload.model_dump(exclude_none=True))
                created += 1
            except Exception as e:
                errors.append({"row": row, "error": str(e)})

        return {"created": created, "skipped": skipped, "errors": errors[:20]}
