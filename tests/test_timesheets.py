"""Tests for timesheet module — timer start/stop, manual entry, approval."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_list_timesheets(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/timesheets", headers=auth_headers)
    assert resp.status_code == 200
    # Response is wrapped: {success, message, data: {items, total}}
    body = resp.json()
    data = body.get("data") or body
    assert "items" in data


@pytest.mark.asyncio
async def test_timer_start_stop(client: AsyncClient, auth_headers):
    # Start timer — returns 201
    resp = await client.post("/api/v1/timesheets/start", headers=auth_headers, json={
        "description": "Working on GSTR filing",
        "is_billable": True,
    })
    assert resp.status_code == 201
    body = resp.json()
    entry = body.get("data") or body
    entry_id = entry["id"]

    # Stop timer
    resp = await client.post(f"/api/v1/timesheets/{entry_id}/stop", headers=auth_headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_manual_timesheet_entry(client: AsyncClient, auth_headers):
    resp = await client.post(
        "/api/v1/timesheets/manual",
        headers=auth_headers,
        json={
            "start_time": "2026-03-17T09:00:00Z",
            "end_time": "2026-03-17T11:30:00Z",
            "is_billable": True,
            "description": "Manual entry for client meeting",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    entry = body.get("data") or body
    assert entry["duration_minutes"] == 150
    assert entry["is_billable"] is True


@pytest.mark.asyncio
async def test_manual_entry_end_before_start(client: AsyncClient, auth_headers):
    resp = await client.post(
        "/api/v1/timesheets/manual",
        headers=auth_headers,
        json={
            "start_time": "2026-03-17T11:00:00Z",
            "end_time": "2026-03-17T09:00:00Z",
            "description": "Invalid entry",
        },
    )
    assert resp.status_code in (400, 422)


@pytest.mark.asyncio
async def test_timesheet_update(client: AsyncClient, auth_headers):
    # Create a manual entry first
    resp = await client.post(
        "/api/v1/timesheets/manual",
        headers=auth_headers,
        json={
            "start_time": "2026-03-18T10:00:00Z",
            "end_time": "2026-03-18T12:00:00Z",
            "description": "Original description",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    entry_id = (body.get("data") or body)["id"]

    # Update description
    resp = await client.patch(
        f"/api/v1/timesheets/{entry_id}",
        headers=auth_headers,
        json={"description": "Updated description"},
    )
    assert resp.status_code == 200
    updated = (resp.json().get("data") or resp.json())
    assert updated["description"] == "Updated description"
