"""
Test configuration — uses a dedicated upmp_test database.
Schema is created once via sync engine (no asyncpg loop issues).
Each test gets a fresh async session via a new engine instance.
"""
import uuid
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.main import app
from app.db.base import Base
from app.db.session import get_db
from app.core.security import hash_password, create_access_token

import os
from dotenv import load_dotenv
load_dotenv()

_base_url = os.getenv("DATABASE_URL", "postgresql://postgres:1234@localhost:5432/upmp_db")
# Sync URL for schema management
SYNC_TEST_URL = _base_url.rsplit("/", 1)[0] + "/upmp_test"
SYNC_TEST_URL = SYNC_TEST_URL.replace("postgresql+asyncpg://", "postgresql://")
# Async URL for test requests
ASYNC_TEST_URL = SYNC_TEST_URL.replace("postgresql://", "postgresql+asyncpg://", 1)

TENANT_ID       = "11111111-1111-1111-1111-111111111111"
ADMIN_USER_ID   = "22222222-2222-2222-2222-222222222222"
EMPLOYEE_USER_ID = "33333333-3333-3333-3333-333333333333"
CLIENT_USER_ID  = "44444444-4444-4444-4444-444444444444"

_TENANT_UUID   = uuid.UUID(TENANT_ID)
_ADMIN_UUID    = uuid.UUID(ADMIN_USER_ID)
_EMPLOYEE_UUID = uuid.UUID(EMPLOYEE_USER_ID)
_CLIENT_UUID   = uuid.UUID(CLIENT_USER_ID)


# ── Schema setup (sync, session-scoped, no asyncpg) ───────────────────────────

@pytest.fixture(scope="session", autouse=True)
def setup_db():
    """
    Create schema + seed base data once per test session using a sync engine.
    No asyncpg involved — avoids event-loop lifecycle issues entirely.
    """
    from sqlalchemy.orm import sessionmaker

    engine = create_engine(SYNC_TEST_URL, echo=False)
    Session = sessionmaker(bind=engine)

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    with Session() as session:
        from app.models.tenant import Tenant, IndustryType
        from app.models.user import User, UserRoleEnum

        session.add(Tenant(
            id=_TENANT_UUID,
            name="Test Firm",
            slug="test-firm",
            industry=IndustryType.CA,
        ))
        session.add_all([
            User(id=_ADMIN_UUID,    tenant_id=_TENANT_UUID, email="admin@test.com",
                 full_name="Test Admin",       hashed_password=hash_password("Password@123"),
                 role=UserRoleEnum.ADMIN,    is_active=True, is_verified=True),
            User(id=_EMPLOYEE_UUID, tenant_id=_TENANT_UUID, email="employee@test.com",
                 full_name="Test Employee",    hashed_password=hash_password("Password@123"),
                 role=UserRoleEnum.EMPLOYEE, is_active=True, is_verified=True),
            User(id=_CLIENT_UUID,   tenant_id=_TENANT_UUID, email="client@test.com",
                 full_name="Test Client User", hashed_password=hash_password("Password@123"),
                 role=UserRoleEnum.CLIENT,   is_active=True, is_verified=True),
        ])
        session.commit()

    yield

    Base.metadata.drop_all(engine)
    engine.dispose()


# ── Per-test async session + HTTP client ──────────────────────────────────────

@pytest_asyncio.fixture
async def db_session(setup_db):
    """Fresh async session per test — new engine each time avoids cross-loop issues."""
    engine = create_async_engine(ASYNC_TEST_URL, echo=False)
    factory = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
        await session.rollback()
    await engine.dispose()


@pytest_asyncio.fixture
async def client(db_session):
    async def _override():
        yield db_session

    app.dependency_overrides[get_db] = _override
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# ── Auth helpers ──────────────────────────────────────────────────────────────

@pytest.fixture
def admin_token():
    return create_access_token(subject=ADMIN_USER_ID, tenant_id=TENANT_ID, role="admin")

@pytest.fixture
def employee_token():
    return create_access_token(subject=EMPLOYEE_USER_ID, tenant_id=TENANT_ID, role="employee")

@pytest.fixture
def auth_headers(admin_token):
    return {"Authorization": f"Bearer {admin_token}", "X-Tenant-ID": TENANT_ID}

@pytest.fixture
def employee_headers(employee_token):
    return {"Authorization": f"Bearer {employee_token}", "X-Tenant-ID": TENANT_ID}
