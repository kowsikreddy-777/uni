"""Tests for billing module — invoices, expenses, credit notes."""
import pytest
from httpx import AsyncClient
from datetime import datetime, timezone

NOW = datetime.now(timezone.utc).isoformat()


async def _create_client(client, auth_headers, name="Billing Test Client"):
    resp = await client.post("/api/v1/clients", headers=auth_headers, json={"display_name": name})
    assert resp.status_code == 201
    return resp.json()["id"]


@pytest.mark.asyncio
async def test_list_invoices_empty(client: AsyncClient, auth_headers):
    resp = await client.get("/api/v1/billing/invoices", headers=auth_headers)
    assert resp.status_code == 200
    assert "items" in resp.json()


@pytest.mark.asyncio
async def test_create_invoice_missing_client(client: AsyncClient, auth_headers):
    resp = await client.post("/api/v1/billing/invoices", headers=auth_headers, json={
        "client_id": "00000000-0000-0000-0000-000000000000",
        "issue_date": NOW,
        "line_items": [{"description": "Service", "quantity": "1", "unit_price": "1000"}],
    })
    # FK violation → 400 or 500 caught by handler
    assert resp.status_code in (400, 404, 500)


@pytest.mark.asyncio
async def test_invoice_crud_lifecycle(client: AsyncClient, auth_headers):
    client_id = await _create_client(client, auth_headers, "Invoice Lifecycle Client")

    # Create invoice
    resp = await client.post("/api/v1/billing/invoices", headers=auth_headers, json={
        "client_id": client_id,
        "issue_date": NOW,
        "due_date": "2026-04-30T00:00:00Z",
        "line_items": [
            {"description": "Consulting Fee", "quantity": "2", "unit_price": "5000", "tax_rate": "18"},
            {"description": "Filing Charges", "quantity": "1", "unit_price": "500", "tax_rate": "0"},
        ],
    })
    assert resp.status_code == 201
    inv = resp.json()
    invoice_id = inv["id"]
    assert inv["status"] == "draft"
    # subtotal = 2*5000 + 500 = 10500, tax = 1800
    assert float(inv["subtotal"]) == 10500.0
    assert float(inv["tax_amount"]) == 1800.0
    assert float(inv["total_amount"]) == 12300.0

    # Get invoice
    resp = await client.get(f"/api/v1/billing/invoices/{invoice_id}", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["invoice_number"].startswith("INV-")

    # Get line items
    resp = await client.get(f"/api/v1/billing/invoices/{invoice_id}/line-items", headers=auth_headers)
    assert resp.status_code == 200
    items = resp.json()["data"]
    assert len(items) == 2

    # Update notes
    resp = await client.patch(f"/api/v1/billing/invoices/{invoice_id}", headers=auth_headers, json={
        "notes": "Updated payment terms",
    })
    assert resp.status_code == 200
    assert resp.json()["notes"] == "Updated payment terms"

    # Approve (DRAFT → SENT)
    resp = await client.post(f"/api/v1/billing/invoices/{invoice_id}/approve", headers=auth_headers)
    assert resp.status_code == 200
    assert resp.json()["data"]["status"] == "sent"

    # Approve again should fail (already sent)
    resp = await client.post(f"/api/v1/billing/invoices/{invoice_id}/approve", headers=auth_headers)
    assert resp.status_code == 400

    # PDF download — returns binary PDF bytes, not JSON
    resp = await client.get(f"/api/v1/billing/invoices/{invoice_id}/pdf", headers=auth_headers)
    assert resp.status_code == 200
    assert len(resp.content) > 0  # non-empty binary response
    # PDF starts with %PDF header
    assert resp.content[:4] == b"%PDF" or resp.headers.get("content-type", "").startswith("application/pdf")


@pytest.mark.asyncio
async def test_invoice_not_found(client: AsyncClient, auth_headers):
    resp = await client.get(
        "/api/v1/billing/invoices/00000000-0000-0000-0000-000000000000",
        headers=auth_headers,
    )
    assert resp.status_code == 404


@pytest.mark.asyncio
async def test_expense_crud(client: AsyncClient, auth_headers):
    # Create
    resp = await client.post("/api/v1/billing/expenses", headers=auth_headers, json={
        "title": "Office Supplies",
        "category": "office",
        "amount": "1500.50",
        "expense_date": NOW,
        "is_billable": False,
    })
    assert resp.status_code == 201
    exp = resp.json()
    expense_id = exp["id"]
    assert exp["title"] == "Office Supplies"
    assert float(exp["amount"]) == 1500.50

    # Update
    resp = await client.patch(f"/api/v1/billing/expenses/{expense_id}", headers=auth_headers, json={
        "notes": "Bought printer paper",
        "is_reimbursed": True,
    })
    assert resp.status_code == 200
    assert resp.json()["notes"] == "Bought printer paper"

    # List
    resp = await client.get("/api/v1/billing/expenses", headers=auth_headers)
    assert resp.status_code == 200
    assert any(e["id"] == expense_id for e in resp.json()["items"])

    # Delete
    resp = await client.delete(f"/api/v1/billing/expenses/{expense_id}", headers=auth_headers)
    assert resp.status_code == 204


@pytest.mark.asyncio
async def test_credit_note_creation(client: AsyncClient, auth_headers):
    client_id = await _create_client(client, auth_headers, "Credit Note Client")

    # Need an invoice first
    inv_resp = await client.post("/api/v1/billing/invoices", headers=auth_headers, json={
        "client_id": client_id,
        "issue_date": NOW,
        "line_items": [{"description": "Service", "quantity": "1", "unit_price": "10000"}],
    })
    assert inv_resp.status_code == 201
    invoice_id = inv_resp.json()["id"]

    resp = await client.post("/api/v1/billing/credit-notes", headers=auth_headers, json={
        "invoice_id": invoice_id,
        "client_id": client_id,
        "amount": "500",
        "reason": "Early payment discount",
        "issue_date": NOW,
    })
    assert resp.status_code == 201
    cn = resp.json()
    assert cn["credit_note_number"].startswith("CN-")
    assert float(cn["amount"]) == 500.0
    assert cn["reason"] == "Early payment discount"


@pytest.mark.asyncio
async def test_consolidated_billing(client: AsyncClient, auth_headers):
    client_id = await _create_client(client, auth_headers, "Consolidate Client")

    inv_ids = []
    for i in range(2):
        resp = await client.post("/api/v1/billing/invoices", headers=auth_headers, json={
            "client_id": client_id,
            "issue_date": NOW,
            "line_items": [{"description": f"Service {i}", "quantity": "1", "unit_price": "1000"}],
        })
        assert resp.status_code == 201
        inv_ids.append(resp.json()["id"])

    resp = await client.post("/api/v1/billing/invoices/consolidate", headers=auth_headers, json={
        "client_id": client_id,
        "invoice_ids": inv_ids,
    })
    assert resp.status_code == 200
    consolidated = resp.json()
    assert float(consolidated["total_amount"]) == 2000.0
