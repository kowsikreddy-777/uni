"""Tests for global search endpoint."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_search_requires_auth(client: AsyncClient):
    resp = await client.get(
        "/api/v1/search",
        headers={"X-Tenant-ID": "11111111-1111-1111-1111-111111111111"},
        params={"q": "test"},
    )
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_search_requires_query(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/search", headers=auth_headers)
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_search_all(client: AsyncClient, auth_headers):
    # Seed a client to search for
    await client.post("/api/v1/clients", headers=auth_headers, json={
        "display_name": "Searchable Corp",
        "email": "searchable@corp.com",
    })

    resp = await client.get("/api/v1/search", headers=auth_headers, params={"q": "Searchable"})
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "clients" in data
    assert "tasks" in data
    assert any(c["display_name"] == "Searchable Corp" for c in data["clients"])


@pytest.mark.asyncio
async def test_search_clients_only(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/search",
        headers=auth_headers,
        params={"q": "test", "type": "clients"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "clients" in data
    assert "tasks" not in data


@pytest.mark.asyncio
async def test_search_tasks_only(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/search",
        headers=auth_headers,
        params={"q": "test", "type": "tasks"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "tasks" in data
    assert "clients" not in data


@pytest.mark.asyncio
async def test_search_no_results(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/search",
        headers=auth_headers,
        params={"q": "xyzzy_no_match_12345"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["clients"] == []
    assert data["tasks"] == []
