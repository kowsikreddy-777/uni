"""Tests for attendance module — clock in/out, leave, summary."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_attendance_list(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/attendance", headers=auth_headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_attendance_summary(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/attendance/summary", headers=auth_headers, params={"month": "2026-03"})
    assert resp.status_code == 200
    data = resp.json().get("data") or resp.json()
    assert isinstance(data, dict)


@pytest.mark.asyncio
async def test_clock_in_out(client: AsyncClient, auth_headers):
    # Clock in
    resp = await client.post("/api/v1/attendance/clock-in", headers=auth_headers, json={"work_mode": "office"})
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # Clock out — endpoint is PATCH not POST
    resp = await client.patch("/api/v1/attendance/clock-out", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["success"] is True


@pytest.mark.asyncio
async def test_leave_request(client: AsyncClient, auth_headers):
    # Leave request uses start_date/end_date/leave_type fields
    resp = await client.post("/api/v1/attendance/leave", headers=auth_headers, json={
        "start_date": "2026-04-14",
        "end_date": "2026-04-14",
        "leave_type": "casual",
        "reason": "Personal work",
    })
    assert resp.status_code == 200
    assert resp.json()["success"] is True


@pytest.mark.asyncio
async def test_leave_missing_date(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/attendance/leave", headers=auth_headers, json={
        "leave_type": "casual",
    })
    assert resp.status_code == 422
