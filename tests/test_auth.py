import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health_check(client: AsyncClient):
    resp = await client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["success"] is True


@pytest.mark.asyncio
async def test_login_success(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "Password@123", "tenant_id": "11111111-1111-1111-1111-111111111111"},
        headers={"X-Tenant-ID": "11111111-1111-1111-1111-111111111111"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert "access_token" in body
    assert "refresh_token" in body
    assert body["token_type"] == "bearer"


@pytest.mark.asyncio
async def test_login_wrong_password(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "admin@test.com", "password": "wrongpass", "tenant_id": "11111111-1111-1111-1111-111111111111"},
        headers={"X-Tenant-ID": "11111111-1111-1111-1111-111111111111"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_login_unknown_user(client: AsyncClient):
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "Password@123", "tenant_id": "11111111-1111-1111-1111-111111111111"},
        headers={"X-Tenant-ID": "11111111-1111-1111-1111-111111111111"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_otp_request_anti_enumeration(client: AsyncClient):
    """Unknown phone should still return 200 to prevent user enumeration."""
    resp = await client.post(
        "/api/v1/auth/otp/request",
        json={"phone": "+919999999999", "tenant_id": "11111111-1111-1111-1111-111111111111"},
        headers={"X-Tenant-ID": "11111111-1111-1111-1111-111111111111"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_refresh_invalid_token(client: AsyncClient):
    resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": "invalid.token.here"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_get_me(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/users/me", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["email"] == "admin@test.com"
    assert data["role"] == "admin"


@pytest.mark.asyncio
async def test_protected_route_no_token(client: AsyncClient):
    resp = await client.get("/api/v1/clients", headers={"X-Tenant-ID": "11111111-1111-1111-1111-111111111111"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_protected_route_bad_token(client: AsyncClient):
    resp = await client.get(
        "/api/v1/clients",
        headers={"Authorization": "Bearer bad.token.here", "X-Tenant-ID": "11111111-1111-1111-1111-111111111111"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_2fa_setup(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/auth/2fa/setup", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    # Should return a TOTP secret and provisioning URI
    assert "secret" in body or ("data" in body and body["data"] is not None)


@pytest.mark.asyncio
async def test_logout(client: AsyncClient, auth_headers):
    resp = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": "dummy-token"},
        headers=auth_headers,
    )
    assert resp.status_code == 200
