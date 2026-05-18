import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_clients_unauthenticated(client: AsyncClient):
    resp = await client.get("/api/v1/clients", headers={"X-Tenant-ID": "11111111-1111-1111-1111-111111111111"})
    assert resp.status_code == 401


@pytest.mark.asyncio
async def test_list_clients_empty(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/clients", headers=auth_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert "items" in body
    assert isinstance(body["items"], list)


@pytest.mark.asyncio
async def test_create_client_missing_name(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/clients", headers=auth_headers, json={"email": "test@client.com"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_create_client_success(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/clients", headers=auth_headers, json={
        "display_name": "Acme Corp",
        "email": "acme@corp.com",
        "phone": "+919876543210",
        "pan": "ABCDE1234F",
        "client_type": "company",
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["display_name"] == "Acme Corp"
    assert body["pan"] == "ABCDE1234F"
    assert "id" in body
    return body["id"]


@pytest.mark.asyncio
async def test_create_client_duplicate_pan(client: AsyncClient, auth_headers):
    """Second client with same PAN should return 409."""
    payload = {"display_name": "Dup PAN Client", "pan": "DUPXX9999Z"}
    await client.post("/api/v1/clients", headers=auth_headers, json=payload)
    resp = await client.post("/api/v1/clients", headers=auth_headers, json=payload)
    assert resp.status_code == 409


@pytest.mark.asyncio
async def test_get_client_not_found(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/clients/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_client_crud_lifecycle(client: AsyncClient, auth_headers):
    # Create
    resp = await client.post("/api/v1/clients", headers=auth_headers, json={
        "display_name": "Lifecycle Client",
        "email": "lifecycle@test.com",
        "client_type": "individual",
    })
    assert resp.status_code == 201
    client_id = resp.json()["id"]

    # Read
    resp = await client.get(f"/api/v1/clients/{client_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["display_name"] == "Lifecycle Client"

    # Update
    resp = await client.patch(f"/api/v1/clients/{client_id}", headers=auth_headers, json={
        "city": "Mumbai", "state": "Maharashtra",
    })
    assert resp.status_code == 200
    assert resp.json()["city"] == "Mumbai"

    # List — should appear in results
    resp = await client.get("/api/v1/clients", headers=auth_headers, params={"search": "Lifecycle"})
    assert resp.status_code == 200
    assert any(c["id"] == client_id for c in resp.json()["items"])

    # Delete
    resp = await client.delete(f"/api/v1/clients/{client_id}", headers=auth_headers)
    assert resp.status_code == 204

    # Confirm deleted
    resp = await client.get(f"/api/v1/clients/{client_id}", headers=auth_headers)
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_client_contacts(client: AsyncClient, auth_headers):
    # Create a client first
    resp = await client.post("/api/v1/clients", headers=auth_headers, json={"display_name": "Contact Test Client"})
    assert resp.status_code == 201
    client_id = resp.json()["id"]

    # Add contact
    resp = await client.post(
        f"/api/v1/clients/{client_id}/contacts",
        headers=auth_headers,
        params={"full_name": "John Doe", "email": "john@test.com", "is_primary": True},
    )
    assert resp.status_code == 201
    assert resp.json()["data"]["full_name"] == "John Doe"

    # List contacts
    resp = await client.get(f"/api/v1/clients/{client_id}/contacts", headers=auth_headers)
    assert resp.status_code == 200
    contacts = resp.json()["data"]
    assert len(contacts) >= 1
    assert contacts[0]["full_name"] == "John Doe"


@pytest.mark.asyncio
async def test_client_relationship_history(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/clients", headers=auth_headers, json={"display_name": "History Client"})
    assert resp.status_code == 201
    client_id = resp.json()["id"]

    resp = await client.post(
        f"/api/v1/clients/{client_id}/relationship-history",
        headers=auth_headers,
        params={"event_type": "meeting", "summary": "Initial discovery call", "event_date": "2026-03-01"},
    )
    assert resp.status_code == 201

    resp = await client.get(f"/api/v1/clients/{client_id}/relationship-history", headers=auth_headers)
    assert resp.status_code == 200
    items = resp.json()["data"]
    assert len(items) >= 1
    assert items[0]["event_type"] == "meeting"


@pytest.mark.asyncio
async def test_employee_cannot_delete_client(client: AsyncClient, employee_headers):
    """Employees (non-admin) should get 403 on delete."""
    resp = await client.delete(
        "/api/v1/clients/00000000-0000-0000-0000-000000000000",
        headers=employee_headers,
    )
    assert resp.status_code == 403


@pytest.mark.asyncio
async def test_client_file_number_and_group(client: AsyncClient, auth_headers):
    """file_number and client_group are stored and returned correctly."""
    resp = await client.post("/api/v1/clients", headers=auth_headers, json={
        "display_name": "File Number Test Client",
        "file_number": "CA-0099",
        "client_group": "GST Group",
        "client_type": "individual",
    })
    assert resp.status_code == 201
    body = resp.json()
    assert body["file_number"] == "CA-0099"
    assert body["client_group"] == "GST Group"
    client_id = body["id"]

    # Filter by client_group
    resp = await client.get("/api/v1/clients", headers=auth_headers, params={"client_group": "GST Group"})
    assert resp.status_code == 200
    ids = [c["id"] for c in resp.json()["items"]]
    assert client_id in ids

    # Filter by file_number search
    resp = await client.get("/api/v1/clients", headers=auth_headers, params={"file_number": "CA-0099"})
    assert resp.status_code == 200
    assert any(c["id"] == client_id for c in resp.json()["items"])


@pytest.mark.asyncio
async def test_list_client_groups(client: AsyncClient, auth_headers):
    """GET /clients/groups returns unique group names."""
    # Create two clients with groups
    for group in ["GST Group", "ITR Group", "GST Group"]:
        await client.post("/api/v1/clients", headers=auth_headers, json={
            "display_name": f"Group Client {group}",
            "client_group": group,
        })

    resp = await client.get("/api/v1/clients/groups", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "groups" in data
    assert "GST Group" in data["groups"]
    assert "ITR Group" in data["groups"]
    # No duplicates
    assert len(data["groups"]) == len(set(data["groups"]))


@pytest.mark.asyncio
async def test_bulk_task_action_status(client: AsyncClient, auth_headers):
    """POST /tasks/bulk-action changes status on multiple tasks."""
    # Create two tasks
    task_ids = []
    for i in range(2):
        resp = await client.post("/api/v1/tasks", headers=auth_headers, json={
            "title": f"Bulk Action Task {i}",
        })
        assert resp.status_code == 201
        task_ids.append(resp.json()["id"])

    # Bulk change to in_progress
    resp = await client.post("/api/v1/tasks/bulk-action", headers=auth_headers, json={
        "task_ids": task_ids,
        "action": "status",
        "value": "in_progress",
    })
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["affected"] == 2
    assert data["action"] == "status"

    # Verify status changed
    for tid in task_ids:
        r = await client.get(f"/api/v1/tasks/{tid}", headers=auth_headers)
        assert r.json()["status"] == "in_progress"


@pytest.mark.asyncio
async def test_bulk_task_action_verify(client: AsyncClient, auth_headers):
    """Bulk verify only applies to completed tasks."""
    resp = await client.post("/api/v1/tasks", headers=auth_headers, json={"title": "Verify Me"})
    task_id = resp.json()["id"]

    # Mark completed first
    await client.patch(f"/api/v1/tasks/{task_id}/status", headers=auth_headers, params={"status": "completed"})

    resp = await client.post("/api/v1/tasks/bulk-action", headers=auth_headers, json={
        "task_ids": [task_id],
        "action": "verify",
    })
    assert resp.status_code == 200
    assert resp.json()["data"]["affected"] == 1

    # Confirm is_verified
    r = await client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert r.json()["is_verified"] is True


@pytest.mark.asyncio
async def test_dashboard_leaderboard(client: AsyncClient, auth_headers):
    """GET /dashboard/leaderboard returns ranked performers."""
    resp = await client.get("/api/v1/dashboard/leaderboard", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "leaderboard" in data
    assert isinstance(data["leaderboard"], list)


@pytest.mark.asyncio
async def test_dashboard_holidays(client: AsyncClient, auth_headers):
    """GET /dashboard/holidays returns Indian public holidays."""
    resp = await client.get("/api/v1/dashboard/holidays", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "upcoming" in data
    assert "year" in data
    assert isinstance(data["upcoming"], list)


@pytest.mark.asyncio
async def test_dashboard_filing_counters(client: AsyncClient, auth_headers):
    """GET /dashboard/filing-counters returns per-form-type counts."""
    resp = await client.get("/api/v1/dashboard/filing-counters", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "counters" in data
    assert isinstance(data["counters"], list)


@pytest.mark.asyncio
async def test_sms_credits(client: AsyncClient, auth_headers):
    """GET /settings/sms-credits returns credit balance."""
    resp = await client.get("/api/v1/settings/sms-credits", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "sms_credits" in data
    assert isinstance(data["sms_credits"], int)


@pytest.mark.asyncio
async def test_website_builder(client: AsyncClient, auth_headers):
    """PUT /settings/website saves and GET retrieves website config."""
    resp = await client.put("/api/v1/settings/website", headers=auth_headers, json={
        "tagline": "Practice Ko Banaye Smart",
        "about_text": "We are a leading CA firm.",
        "services_list": ["GST Filing", "ITR Filing", "TDS Return"],
        "is_published": False,
    })
    assert resp.status_code == 200

    resp = await client.get("/api/v1/settings/website", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["tagline"] == "Practice Ko Banaye Smart"
    assert "GST Filing" in data["services_list"]


@pytest.mark.asyncio
async def test_tenant_register(client: AsyncClient):
    """POST /tenants/register creates tenant + admin + seeds compliance."""
    import uuid
    unique_email = f"test_{uuid.uuid4().hex[:8]}@newca.com"
    resp = await client.post("/api/v1/tenants/register", json={
        "org_name": "New CA Firm Test",
        "industry": "ca",
        "full_name": "Test Admin",
        "email": unique_email,
        "password": "Test@1234",
    })
    assert resp.status_code == 201
    data = resp.json()["data"]
    assert "tenant_id" in data
    assert "admin_user_id" in data
    assert data["tenant_slug"] is not None
