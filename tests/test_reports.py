"""Tests for reports module."""
import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_revenue_report(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/reports/revenue",
        headers=auth_headers,
        params={"date_from": "2025-01-01", "date_to": "2026-12-31"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "total_invoiced" in data
    assert "total_collected" in data


@pytest.mark.asyncio
async def test_revenue_report_missing_params(client: AsyncClient, auth_headers):
    # Revenue endpoint has default date range — missing params returns 200 not 422
    resp = await client.get("/api/v1/reports/revenue", headers=auth_headers)
    assert resp.status_code == 200  # defaults to last 6 months


@pytest.mark.asyncio
async def test_task_summary(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/reports/tasks/summary", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "total" in data


@pytest.mark.asyncio
async def test_team_productivity(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/reports/team/productivity",
        headers=auth_headers,
        params={"date_from": "2025-01-01", "date_to": "2026-12-31"},
    )
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_client_profitability(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/reports/clients/profitability", headers=auth_headers)
    assert resp.status_code == 200


@pytest.mark.asyncio
async def test_financial_summary(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/reports/financial-summary",
        headers=auth_headers,
        params={"date_from": "2025-01-01", "date_to": "2026-12-31"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "total_invoiced" in data
    assert "net_profit" in data
    assert "collection_rate" in data


@pytest.mark.asyncio
async def test_financial_summary_invalid_date(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/reports/financial-summary",
        headers=auth_headers,
        params={"date_from": "not-a-date", "date_to": "also-not-a-date"},
    )
    assert resp.status_code == 400


@pytest.mark.asyncio
async def test_billable_hours_report(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/reports/timesheets/billable",
        headers=auth_headers,
        params={"date_from": "2025-01-01", "date_to": "2026-12-31"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "billable_hours" in data
    assert "non_billable_hours" in data
    assert "billable_percentage" in data


@pytest.mark.asyncio
async def test_overtime_report(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/reports/attendance/overtime",
        headers=auth_headers,
        params={"date_from": "2025-01-01", "date_to": "2026-12-31"},
    )
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "employees" in data


@pytest.mark.asyncio
async def test_compliance_summary_report(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/reports/compliance/summary", headers=auth_headers)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert "total" in data
    assert "completion_rate" in data


@pytest.mark.asyncio
async def test_reports_require_admin(client: AsyncClient, employee_headers):
    """Employees should not access reports."""
    resp = await client.get(
        "/api/v1/reports/revenue",
        headers=employee_headers,
        params={"date_from": "2025-01-01", "date_to": "2026-12-31"},
    )
    assert resp.status_code == 403
