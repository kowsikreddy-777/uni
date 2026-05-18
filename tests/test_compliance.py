"""Tests for compliance calendar module."""
import pytest
from httpx import AsyncClient


async def _create_client(client, auth_headers):
    resp = await client.post("/api/v1/clients", headers=auth_headers, json={"display_name": "Compliance Client"})
    assert resp.status_code == 201
    return resp.json()["id"]


@pytest.mark.asyncio
async def test_list_compliance_empty(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/compliance", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is True
    assert "data" in body


@pytest.mark.asyncio
async def test_create_compliance_missing_required(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/compliance", headers=auth_headers, json={
        "title": "Missing frequency and due_date",
    })
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_compliance_crud_lifecycle(client: AsyncClient, auth_headers):
    client_id = await _create_client(client, auth_headers)

    # Create
    resp = await client.post("/api/v1/compliance", headers=auth_headers, json={
        "title": "GSTR-3B Filing",
        "industry": "ca",
        "frequency": "monthly",
        "due_date": "2026-04-20T00:00:00Z",
        "client_id": client_id,
        "reminder_days_before": 5,
    })
    assert resp.status_code == 201
    comp = resp.json()["data"]
    comp_id = comp["id"]
    assert comp["title"] == "GSTR-3B Filing"
    assert comp["status"] == "upcoming"

    # Read
    resp = await client.get(f"/api/v1/compliance/{comp_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["id"] == comp_id

    # Update status
    resp = await client.patch(f"/api/v1/compliance/{comp_id}", headers=auth_headers, json={
        "status": "completed",
    })
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "completed"

    # Delete
    resp = await client.delete(f"/api/v1/compliance/{comp_id}", headers=auth_headers)
    assert resp.status_code == 204

    # Confirm deleted
    resp = await client.get(f"/api/v1/compliance/{comp_id}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_compliance_generate_task(client: AsyncClient, auth_headers):
    client_id = await _create_client(client, auth_headers)

    resp = await client.post("/api/v1/compliance", headers=auth_headers, json={
        "title": "ITR Filing",
        "industry": "ca",
        "frequency": "annually",
        "due_date": "2026-07-31T00:00:00Z",
        "client_id": client_id,
    })
    assert resp.status_code == 201
    comp_id = resp.json()["data"]["id"]

    # Generate task
    resp = await client.post(f"/api/v1/compliance/{comp_id}/generate-task", headers=auth_headers)
    assert resp.status_code == 200
    task_data = resp.json()["data"]
    assert "task_id" in task_data
    assert "ITR Filing" in task_data["title"]

    # Verify the task exists
    task_id = task_data["task_id"]
    resp = await client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["priority"] == "high"


@pytest.mark.asyncio
async def test_compliance_not_found(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/compliance/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_compliance_filter_by_industry(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/compliance", headers=auth_headers, params={"industry": "ca"})
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_compliance_filter_by_status(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/compliance", headers=auth_headers, params={"status": "upcoming"})
    assert resp.status_code == 200
