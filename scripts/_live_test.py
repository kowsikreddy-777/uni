"""
Live API smoke test — run while server is up:
  python scripts/_live_test.py
"""
import urllib.request
import urllib.error
import json
import sys

BASE = "http://localhost:8000"
API = f"{BASE}/api/v1"
TENANT = "37eb7e83-d414-4c86-96c4-191a68da42f1"

TOKEN = None  # filled after login


def req(method, path, body=None, auth=True, tenant=True):
    url = path if path.startswith("http") else f"{API}{path}"
    data = json.dumps(body).encode() if body else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if tenant:
        r.add_header("X-Tenant-ID", TENANT)
    if auth and TOKEN:
        r.add_header("Authorization", f"Bearer {TOKEN}")
    try:
        with urllib.request.urlopen(r, timeout=6) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}
    except Exception as ex:
        return 0, {"error": str(ex)}


results = []


def check(label, method, path, body=None, auth=True, tenant=True, expect_not=500):
    status, data = req(method, path, body, auth=auth, tenant=tenant)
    ok = status != expect_not and status != 0
    symbol = "OK " if ok else "ERR"
    results.append((ok, label, status))
    print(f"  {symbol}  [{status}]  {label}")
    return status, data


# ── Health (no auth) ──────────────────────────────────────────────────────────
s, r = req("GET", f"{BASE}/health", auth=False, tenant=False)
ok = s == 200
results.append((ok, "GET /health", s))
print(f"  {'OK ' if ok else 'ERR'}  [{s}]  GET /health")

# ── Auth: login ───────────────────────────────────────────────────────────────
status, data = req("POST", "/auth/login", {
    "email": "admin@sharma-ca.com",
    "password": "Password@123",
    "tenant_id": TENANT,
}, auth=False)
# Token may be at data["data"]["access_token"] or data["access_token"]
token_data = data.get("data") or data
if status == 200 and token_data.get("access_token"):
    TOKEN = token_data["access_token"]
    print(f"  OK   [200]  POST /auth/login  (token acquired)")
    results.append((True, "POST /auth/login", 200))
else:
    print(f"  ERR  [{status}]  POST /auth/login — {data.get('message', '')}")
    results.append((False, "POST /auth/login", status))

# ── Subscriptions (public) ────────────────────────────────────────────────────
check("GET /subscriptions/plans", "GET", "/subscriptions/plans", auth=False, tenant=False)

# ── Dashboard ─────────────────────────────────────────────────────────────────
check("GET /dashboard/summary",        "GET", "/dashboard/summary")
check("GET /dashboard/task-stats",     "GET", "/dashboard/task-stats")
check("GET /dashboard/revenue-chart",  "GET", "/dashboard/revenue-chart")
check("GET /dashboard/productivity",   "GET", "/dashboard/productivity")
check("GET /dashboard/recent-activities", "GET", "/dashboard/recent-activities")
check("GET /dashboard/upcoming-tasks", "GET", "/dashboard/upcoming-tasks")
check("GET /dashboard/compliance-widget", "GET", "/dashboard/compliance-widget")
check("GET /dashboard/leaderboard",    "GET", "/dashboard/leaderboard")
check("GET /dashboard/filing-counters","GET", "/dashboard/filing-counters")
check("GET /dashboard/holidays",       "GET", "/dashboard/holidays")

# ── Clients ───────────────────────────────────────────────────────────────────
check("GET /clients",          "GET", "/clients")
check("GET /clients/stats",    "GET", "/clients/stats")
check("GET /clients/groups",   "GET", "/clients/groups")
check("GET /clients/export",   "GET", "/clients/export")
check("GET /clients/duplicates","GET", "/clients/duplicates")

# ── Tasks ─────────────────────────────────────────────────────────────────────
check("GET /tasks",            "GET", "/tasks")
check("GET /tasks/kanban",     "GET", "/tasks/kanban")
check("GET /tasks/count",      "GET", "/tasks/count")
check("GET /tasks/export",     "GET", "/tasks/export")
check("GET /tasks/custom-fields","GET", "/tasks/custom-fields")
check("GET /todos",            "GET", "/todos")
check("GET /task-templates",   "GET", "/task-templates")

# ── Billing ───────────────────────────────────────────────────────────────────
check("GET /billing/stats",          "GET", "/billing/stats")
check("GET /billing/invoices",       "GET", "/billing/invoices")
check("GET /billing/expenses",       "GET", "/billing/expenses")
check("GET /billing/credit-notes",   "GET", "/billing/credit-notes")
check("GET /billing/receipts",       "GET", "/billing/receipts")
check("GET /billing/billing-entities","GET", "/billing/billing-entities")
check("GET /billing/proformas",      "GET", "/billing/proformas")
check("GET /billing/payment-reminders/config", "GET", "/billing/payment-reminders/config")
check("GET /billing/payments",       "GET", "/billing/payments")

# ── Documents ─────────────────────────────────────────────────────────────────
check("GET /documents",        "GET", "/documents")
check("GET /documents/stats",  "GET", "/documents/stats")
check("GET /documents/expiring","GET", "/documents/expiring")
check("GET /documents/inout",  "GET", "/documents/inout")

# ── Timesheets ────────────────────────────────────────────────────────────────
check("GET /timesheets",       "GET", "/timesheets")
check("GET /timesheets/active","GET", "/timesheets/active")
check("GET /timesheets/stats", "GET", "/timesheets/stats")

# ── Attendance ────────────────────────────────────────────────────────────────
check("GET /attendance",           "GET", "/attendance")
check("GET /attendance/stats",     "GET", "/attendance/stats")
check("GET /attendance/leave-balance","GET", "/attendance/leave-balance")
check("GET /attendance/leaves",    "GET", "/attendance/leaves")

# ── Compliance ────────────────────────────────────────────────────────────────
check("GET /compliance",           "GET", "/compliance")
check("GET /compliance/stats",     "GET", "/compliance/stats")
check("GET /compliance/government-sync","GET", "/compliance/government-sync")

# ── Reports ───────────────────────────────────────────────────────────────────
check("GET /reports/summary",          "GET", "/reports/summary")
check("GET /reports/revenue",          "GET", "/reports/revenue")
check("GET /reports/tasks/summary",    "GET", "/reports/tasks/summary")
check("GET /reports/team/productivity","GET", "/reports/team/productivity")
check("GET /reports/clients/profitability","GET", "/reports/clients/profitability")
check("GET /reports/timesheets/billable","GET", "/reports/timesheets/billable")
check("GET /reports/compliance/summary","GET", "/reports/compliance/summary")
check("GET /reports/financial-summary","GET", "/reports/financial-summary")
check("GET /reports/attendance/overtime","GET", "/reports/attendance/overtime")
check("GET /reports/unbilled-tasks",   "GET", "/reports/unbilled-tasks")
check("GET /reports/dsc-expiry",       "GET", "/reports/dsc-expiry")

# ── Contracts ─────────────────────────────────────────────────────────────────
check("GET /contracts",        "GET", "/contracts")
check("GET /contracts/stats",  "GET", "/contracts/stats")

# ── Credentials ───────────────────────────────────────────────────────────────
check("GET /credentials",      "GET", "/credentials")

# ── Communications ────────────────────────────────────────────────────────────
check("GET /communications/logs",          "GET", "/communications/logs")
check("GET /communications/stats",         "GET", "/communications/stats")
check("GET /communications/notifications", "GET", "/communications/notifications")
check("GET /communications/whatsapp-templates","GET", "/communications/whatsapp-templates")
check("GET /communications/email-templates","GET", "/communications/email-templates")
check("GET /communications/unsubscribes",  "GET", "/communications/unsubscribes")

# ── Users ─────────────────────────────────────────────────────────────────────
check("GET /users/me",         "GET", "/users/me")
check("GET /users",            "GET", "/users")
check("GET /users/stats",      "GET", "/users/stats")
check("GET /users/workload",   "GET", "/users/workload")

# ── Settings ──────────────────────────────────────────────────────────────────
check("GET /settings/profile",         "GET", "/settings/profile")
check("GET /settings/organization",    "GET", "/settings/organization")
check("GET /settings/preferences",     "GET", "/settings/preferences")
check("GET /settings/security-logs",   "GET", "/settings/security-logs")
check("GET /settings/workflow-stages", "GET", "/settings/workflow-stages")
check("GET /settings/comm-triggers",   "GET", "/settings/comm-triggers")
check("GET /settings/task-fields",     "GET", "/settings/task-fields")
check("GET /settings/sms-credits",     "GET", "/settings/sms-credits")
check("GET /settings/white-label",     "GET", "/settings/white-label")
check("GET /settings/smtp",            "GET", "/settings/smtp")
check("GET /settings/payment-reminders","GET", "/settings/payment-reminders")
check("GET /settings/website",         "GET", "/settings/website")
check("GET /settings/integrations",    "GET", "/settings/integrations")

# ── Roles ─────────────────────────────────────────────────────────────────────
check("GET /roles",            "GET", "/roles")
check("GET /roles/modules",    "GET", "/roles/modules")
check("GET /roles/defaults",   "GET", "/roles/defaults")

# ── Subscriptions ─────────────────────────────────────────────────────────────
check("GET /subscriptions/me",             "GET", "/subscriptions/me")
check("GET /subscriptions/payments/history","GET", "/subscriptions/payments/history")

# ── Industry Config ───────────────────────────────────────────────────────────
check("GET /industry-config/modules",    "GET", "/industry-config/modules")
check("GET /industry-config/terminology","GET", "/industry-config/terminology")
check("GET /industry-config/holidays",   "GET", "/industry-config/holidays")

# ── Integrations ──────────────────────────────────────────────────────────────
check("GET /integrations",     "GET", "/integrations")

# ── Search ────────────────────────────────────────────────────────────────────
check("GET /search?q=test",    "GET", "/search?q=test")

# ── Industry Features ─────────────────────────────────────────────────────────
check("GET /industry/dsc",           "GET", "/industry/dsc")
check("GET /industry/case-stages",   "GET", "/industry/case-stages")
check("GET /industry/board-meetings","GET", "/industry/board-meetings")
check("GET /industry/sprints",       "GET", "/industry/sprints")
check("GET /industry/bugs",          "GET", "/industry/bugs")
check("GET /industry/sla-configs",   "GET", "/industry/sla-configs")
check("GET /industry/milestones",    "GET", "/industry/milestones")
check("GET /industry/jobs",          "GET", "/industry/jobs")
check("GET /industry/candidates",    "GET", "/industry/candidates")
check("GET /industry/interviews",    "GET", "/industry/interviews")
check("GET /industry/campaigns",     "GET", "/industry/campaigns")
check("GET /industry/content",       "GET", "/industry/content")
check("GET /industry/media-plans",   "GET", "/industry/media-plans")
check("GET /industry/brand-assets",  "GET", "/industry/brand-assets")
check("GET /industry/itr-filings",   "GET", "/industry/itr-filings")
check("GET /industry/share-registry","GET", "/industry/share-registry")

# ── Summary ───────────────────────────────────────────────────────────────────
print()
passed = sum(1 for ok, _, _ in results if ok)
failed = [(label, status) for ok, label, status in results if not ok]
total = len(results)
print(f"Results: {passed}/{total} passed")
if failed:
    print(f"\nFailed ({len(failed)}):")
    for label, status in failed:
        print(f"  [{status}]  {label}")
    sys.exit(1)
else:
    print("All endpoints returned non-500 responses.")
