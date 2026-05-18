"""Authenticated endpoint test — run while server is up."""
import urllib.request, urllib.error, json, sys

BASE = "http://localhost:8000"
API = f"{BASE}/api/v1"
TENANT = "37eb7e83-d414-4c86-96c4-191a68da42f1"

def req(method, path, body=None, token=None, tenant=TENANT):
    url = path if path.startswith("http") else f"{API}{path}"
    data = json.dumps(body).encode() if body else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header("Content-Type", "application/json")
    if tenant:
        r.add_header("X-Tenant-ID", tenant)
    if token:
        r.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(r, timeout=8) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read())
        except Exception:
            return e.code, {}
    except Exception as ex:
        return 0, {"error": str(ex)}

# Step 1: Login
print("Logging in...")
s, d = req("POST", "/auth/login", {
    "email": "admin@sharma-ca.com",
    "password": "Password@123",
    "tenant_id": TENANT,
})
td = d.get("data") or d
TOKEN = td.get("access_token", "")
if not TOKEN:
    print(f"Login failed [{s}]: {d.get('message', d)}")
    sys.exit(1)
print(f"  OK  [{s}]  Login — token acquired\n")

# Step 2: Test authenticated endpoints
results = []
def check(label, path, method="GET", body=None):
    s, d = req(method, path, body=body, token=TOKEN)
    ok = s not in (500, 0)
    results.append((ok, label, s, d.get("message", "") if not ok else ""))
    sym = "OK " if ok else "ERR"
    extra = f" — {d.get('message','')}" if s == 500 else ""
    print(f"  {sym}  [{s}]  {label}{extra}")

# Core endpoints
check("GET /users/me",                  "/users/me")
check("GET /dashboard/summary",         "/dashboard/summary")
check("GET /dashboard/task-stats",      "/dashboard/task-stats")
check("GET /dashboard/revenue-chart",   "/dashboard/revenue-chart")
check("GET /dashboard/productivity",    "/dashboard/productivity")
check("GET /dashboard/recent-activities","/dashboard/recent-activities")
check("GET /dashboard/upcoming-tasks",  "/dashboard/upcoming-tasks")
check("GET /dashboard/compliance-widget","/dashboard/compliance-widget")
check("GET /dashboard/leaderboard",     "/dashboard/leaderboard")
check("GET /dashboard/filing-counters", "/dashboard/filing-counters")
check("GET /dashboard/holidays",        "/dashboard/holidays")
check("GET /clients",                   "/clients")
check("GET /clients/stats",             "/clients/stats")
check("GET /clients/groups",            "/clients/groups")
check("GET /tasks",                     "/tasks")
check("GET /tasks/kanban",              "/tasks/kanban")
check("GET /tasks/count",               "/tasks/count")
check("GET /todos",                     "/todos")
check("GET /task-templates",            "/task-templates")
check("GET /billing/stats",             "/billing/stats")
check("GET /billing/invoices",          "/billing/invoices")
check("GET /billing/expenses",          "/billing/expenses")
check("GET /billing/receipts",          "/billing/receipts")
check("GET /billing/billing-entities",  "/billing/billing-entities")
check("GET /billing/proformas",         "/billing/proformas")
check("GET /billing/payments",          "/billing/payments")
check("GET /documents",                 "/documents")
check("GET /documents/stats",           "/documents/stats")
check("GET /documents/expiring",        "/documents/expiring")
check("GET /timesheets",                "/timesheets")
check("GET /timesheets/active",         "/timesheets/active")
check("GET /timesheets/stats",          "/timesheets/stats")
check("GET /attendance",                "/attendance")
check("GET /attendance/stats",          "/attendance/stats")
check("GET /attendance/leave-balance",  "/attendance/leave-balance")
check("GET /compliance",                "/compliance")
check("GET /compliance/stats",          "/compliance/stats")
check("GET /reports/summary",           "/reports/summary")
check("GET /reports/revenue",           "/reports/revenue")
check("GET /reports/tasks/summary",     "/reports/tasks/summary")
check("GET /reports/team/productivity", "/reports/team/productivity")
check("GET /reports/financial-summary", "/reports/financial-summary")
check("GET /reports/unbilled-tasks",    "/reports/unbilled-tasks")
check("GET /reports/dsc-expiry",        "/reports/dsc-expiry")
check("GET /contracts",                 "/contracts")
check("GET /contracts/stats",           "/contracts/stats")
check("GET /credentials",               "/credentials")
check("GET /communications/logs",       "/communications/logs")
check("GET /communications/stats",      "/communications/stats")
check("GET /communications/notifications","/communications/notifications")
check("GET /users",                     "/users")
check("GET /users/stats",               "/users/stats")
check("GET /users/workload",            "/users/workload")
check("GET /settings/profile",          "/settings/profile")
check("GET /settings/organization",     "/settings/organization")
check("GET /settings/preferences",      "/settings/preferences")
check("GET /settings/workflow-stages",  "/settings/workflow-stages")
check("GET /settings/sms-credits",      "/settings/sms-credits")
check("GET /settings/white-label",      "/settings/white-label")
check("GET /settings/website",          "/settings/website")
check("GET /settings/integrations",     "/settings/integrations")
check("GET /roles",                     "/roles")
check("GET /roles/modules",             "/roles/modules")
check("GET /roles/defaults",            "/roles/defaults")
check("GET /subscriptions/me",          "/subscriptions/me")
check("GET /industry-config/modules",   "/industry-config/modules")
check("GET /industry-config/holidays",  "/industry-config/holidays")
check("GET /integrations",              "/integrations")
check("GET /search?q=test",             "/search?q=test")
check("GET /industry/dsc",              "/industry/dsc")
check("GET /industry/sprints",          "/industry/sprints")
check("GET /industry/bugs",             "/industry/bugs")
check("GET /industry/milestones",       "/industry/milestones")
check("GET /industry/jobs",             "/industry/jobs")
check("GET /industry/campaigns",        "/industry/campaigns")
check("GET /industry/itr-filings",      "/industry/itr-filings")
check("GET /industry/share-registry",   "/industry/share-registry")

# Summary
print()
passed = sum(1 for ok,_,_,_ in results if ok)
failed = [(l,s,m) for ok,l,s,m in results if not ok]
print(f"Results: {passed}/{len(results)} passed")
if failed:
    print(f"\nFailed ({len(failed)}):")
    for l,s,m in failed:
        print(f"  [{s}]  {l}  {m}")
    sys.exit(1)
else:
    print("All endpoints OK — no 500s.")
