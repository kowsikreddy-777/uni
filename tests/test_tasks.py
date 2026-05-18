import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_tasks_unauthenticated(client: AsyncClient):
    resp = await client.get("/api/v1/tasks", headers={"X-Tenant-ID": "11111111-1111-1111-1111-111111111111"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_tasks_empty(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/tasks", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert isinstance(body["items"], list)


@pytest.mark.asyncio
async def test_create_task_missing_title(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/tasks", headers=auth_headers, json={"priority": "high"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_task_crud_lifecycle(client: AsyncClient, auth_headers):
    # Create
    resp = await client.post("/api/v1/tasks", headers=auth_headers, json={
        "title": "File GSTR-1 for April",
        "priority": "high",
        "due_date": "2026-04-20T00:00:00Z",
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["title"] == "File GSTR-1 for April"
    assert body["status"] == "todo"
    task_id = body["id"]

    # Read
    resp = await client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["id"] == task_id

    # Update
    resp = await client.patch(f"/api/v1/tasks/{task_id}", headers=auth_headers, json={
        "status": "in_progress",
        "workflow_stage": "review",
    })
    assert resp.status_code == 200
    assert resp.json()["status"] == "in_progress"

    # Status shortcut
    resp = await client.patch(
        f"/api/v1/tasks/{task_id}/status",
        headers=auth_headers,
        params={"status": "completed"},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "completed"

    # Delete
    resp = await client.delete(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 204

    # Confirm deleted
    resp = await client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_task_not_found(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/tasks/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_task_comments(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/tasks", headers=auth_headers, json={"title": "Comment Test Task"})
    assert resp.status_code == 201
    task_id = resp.json()["id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/comments",
        headers=auth_headers,
        params={"content": "This is a test comment"},
    )
    assert resp.status_code == 200
    assert resp.json()["data"]["content"] == "This is a test comment"


@pytest.mark.asyncio
async def test_task_checklist(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/tasks", headers=auth_headers, json={"title": "Checklist Test Task"})
    assert resp.status_code == 201
    task_id = resp.json()["id"]

    resp = await client.post(
        f"/api/v1/tasks/{task_id}/checklist",
        headers=auth_headers,
        json={"title": "Step 1: Gather documents", "sort_order": 1},
    )
    assert resp.status_code == 201
    assert resp.json()["data"]["title"] == "Step 1: Gather documents"
    assert resp.json()["data"]["is_completed"] is False


@pytest.mark.asyncio
async def test_task_invalid_status(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/tasks", headers=auth_headers, json={"title": "Status Test Task"})
    assert resp.status_code == 201
    task_id = resp.json()["id"]

    resp = await client.patch(
        f"/api/v1/tasks/{task_id}/status",
        headers=auth_headers,
        params={"status": "not_a_real_status"},
    )
    assert resp.status_code in (400, 422)
