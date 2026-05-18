from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware

from app.core.config import settings
from app.core.logging import setup_logging, AccessLogMiddleware, print_startup_banner, logger
from app.db.session import engine
from app.middleware.tenant import TenantMiddleware
from app.middleware.audit import AuditMiddleware
from app.middleware.rate_limit import RateLimitMiddleware
from app.exceptions.handlers import register_exception_handlers
from app.api.v1.router import api_router

setup_logging()

_DESCRIPTION = """
# 🚀 Universal Practice Management Platform

> **Multi-Tenant SaaS** · 200+ API Routes · 26 Modules · 7 Industry Verticals
> React Web + React Native Mobile + FastAPI Backend

---

## ⚡ Quick Start — 3 Steps to Call Any API

### 1️⃣ Get Your Token

```json
POST /api/v1/auth/login
{
  "email": "admin@sharma-ca.com",
  "password": "Password@123",
  "tenant_id": "37eb7e83-d414-4c86-96c4-191a68da42f1"
}
```
> Copy the `access_token` from the response.

### 2️⃣ Authorize in Swagger

Click the 🔒 **Authorize** button (top-right of this page) and fill in:
- **BearerAuth** → paste your `access_token`
- **TenantID** → `37eb7e83-d414-4c86-96c4-191a68da42f1`

### 3️⃣ Call Any Endpoint

Both headers are now sent automatically on every request. You're ready! ✅

---

## 🆕 What's New (Latest)

| Feature | Details |
|---------|---------|
| 📋 Notifications page | Full paginated notifications with type filter (`/communications/notifications?notification_type=task`) |
| 📜 Activity Timeline | Paginated audit trail with type filter — task/payment/client/compliance (`/dashboard/recent-activities?type=task&page=1`) |
| 🔢 WorkflowStepper | 5-step visual stepper on ITR filings and Case stages (frontend component) |
| 🏭 Industry Add Forms | All 16 industry panels now have full create forms with validation |
| 📊 Filing Counters | Dashboard shows compliance filing summary by form type (`/dashboard/filing-counters`) |
| 🎉 Holidays Widget | Dashboard shows upcoming Indian public holidays (`/dashboard/holidays`) |
| 🔑 DSC optional client | DSC, ITR, Cases, Board Meetings, Milestones no longer require `client_id` |
| 🐛 Bug priority field | `BugReport` model has `priority` column (low/medium/high/urgent) |
| 👔 Job fields | `JobPosting` has `department` and `employment_type` columns |
| 🔗 Roles alias | `/roles/default-permissions` alias added for frontend compatibility |
| 🗄️ Migration | Run `alembic upgrade z3a4b5c6d7e8` to apply all schema changes |
| 🚀 Quick Actions | Dashboard has quick action bar for common tasks |
| 🔔 Topbar link | Notifications bell now links to full `/dashboard/notifications` page |

> ⚠️ **Run migration before starting:** `alembic upgrade head`

---

## 🏢 7 Seeded Tenants — All Industries Covered

| # | 🏷️ Firm Name | 🏭 Industry | 🔑 Tenant ID |
|---|-------------|------------|-------------|
| 1 | Sharma & Associates CA Firm | 📊 CA Firm | `37eb7e83-d414-4c86-96c4-191a68da42f1` |
| 2 | Mehta Legal Partners LLP | ⚖️ Law Firm | `b52c4fe2-bce0-4e5a-be82-235c9740be67` |
| 3 | TechNova Solutions Pvt Ltd | 💻 IT Company | `0f366459-7eee-4127-ab8f-d625dd3f0535` |
| 4 | Kapoor & Co Company Secretaries | 📋 CS Firm | `c1d2e3f4-a5b6-7890-cdef-123456789abc` |
| 5 | Vertex Consulting Group | 🎯 Consulting | `d2e3f4a5-b6c7-8901-defa-23456789abcd` |
| 6 | TalentBridge HR Solutions | 👥 HR Firm | `e3f4a5b6-c7d8-9012-efab-3456789abcde` |
| 7 | BrandSpark Marketing Agency | 📣 Marketing | `f4a5b6c7-d8e9-0123-fabc-456789abcdef` |

---

## 🔐 Staff Login Credentials

### 🔴 Platform Super Admin (one account — accesses ALL firms)

| 📧 Email | 🔑 Password | 🏢 Tenant ID |
|---------|------------|-------------|
| superadmin@platform.com | SuperAdmin@123 | `a0000000-0000-0000-0000-000000000001` |

> This account opens `/dashboard/admin` — platform analytics, tenant management, billing, impersonation.

### 🏢 Per-Firm Staff — password: `Password@123` for all

| 👤 Role | 📊 CA Firm | ⚖️ Law Firm | 💻 IT Company |
|---------|-----------|------------|--------------|
| ADMIN | admin@sharma-ca.com | admin@mehta-legal.com | admin@technova.com |
| MANAGER | manager@sharma-ca.com | manager@mehta-legal.com | manager@technova.com |
| EMPLOYEE | emp1–6@sharma-ca.com | emp1–6@mehta-legal.com | emp1–6@technova.com |

| 👤 Role | 📋 CS Firm | 🎯 Consulting | 👥 HR Firm | 📣 Marketing |
|---------|-----------|--------------|-----------|-------------|
| ADMIN | admin@kapoor-cs.com | admin@vertex-consulting.com | admin@talentbridge-hr.com | admin@brandspark-mkt.com |
| MANAGER | manager@kapoor-cs.com | manager@vertex-consulting.com | manager@talentbridge-hr.com | manager@brandspark-mkt.com |
| EMPLOYEE | emp1–6@kapoor-cs.com | emp1–6@vertex-consulting.com | emp1–6@talentbridge-hr.com | emp1–6@brandspark-mkt.com |

---

## 👷 Excel Employees — CA Firm Only (63 Real Staff)

63 employees from `Employee_Register.xlsx` are seeded into the CA tenant.

| 📌 Pattern | 💡 Example |
|-----------|-----------|
| Email | `lev029@sharma-ca.com` |
| Password | `LEV029@123` (emp code + @123) |
| Managers | Durgaprasad Medipudi, Mani Kiran Kopanathi, Anusha Enigalla, Sameer Shaik, Nagendra Uggirala, Chandu Thota |
| Others | `role = EMPLOYEE` |

---

## 🌐 Client Portal

> Clients log in separately at `/portal/auth/login`

| 📌 Field | 💡 Value |
|---------|---------|
| 🔗 Login URL | `http://localhost:3000/portal/login` |
| 🏢 Tenant ID | `37eb7e83-d414-4c86-96c4-191a68da42f1` |
| 📧 Email | `client@sharma-ca.com` |
| 🔑 Password | `Client@123` |

> 💡 Each tenant has **15 additional portal accounts** (password: `Password@123`)
> ```sql
> SELECT email FROM users WHERE role='client' AND tenant_id='37eb7e83-...';
> ```

**WebSocket Chat:** `ws://localhost:8000/ws/chat/{client_id}?token=<jwt>`

---

## 🛡️ Role Permissions at a Glance

| 👤 Role | 🌍 Scope | ✅ What They Can Do |
|---------|---------|-------------------|
| 🔴 SUPER_ADMIN | Platform-wide | All tenants, subscriptions, platform analytics, impersonate |
| 🟠 ADMIN | Own tenant | Full access to all 25 modules |
| 🟡 MANAGER | Own tenant | Clients, tasks, billing, team, approve leaves |
| 🟢 EMPLOYEE | Own tenant | Own tasks, timesheets, attendance, documents |
| 🔵 CLIENT | Portal only | Own invoices, tasks, docs, chat, payments, notifications |

---

## 📦 All 25 Modules

| 🏷️ Module | 🔗 Prefix | 📝 Key Endpoints |
|----------|---------|----------------|
| 🔐 Auth | `/auth` | login, refresh, otp, 2fa, forgot-password, reset-password |
| 🏢 Tenants | `/tenants` | CRUD, white-label, analytics, impersonate, verify-domain |
| 👤 Users | `/users` | CRUD, /me, workload, performance-reviews, device-token |
| 👥 Clients | `/clients` | CRUD, bulk-import, contacts, portal-access, merge, service-packages |
| ✅ Tasks | `/tasks` | CRUD, status, checklist, subtasks, audit-log, bulk-create, templates, custom-fields |
| 💰 Billing | `/billing` | invoices, proformas, expenses, credit-notes, receipts, billing-entities, payment-link, tally-export, ledger |
| 📁 Documents | `/documents` | upload, download, versioning, in-out register, bulk-download |
| ⏱️ Timesheets | `/timesheets` | start/stop/pause/resume timer, manual entry, approve |
| 📅 Attendance | `/attendance` | clock-in/out, WFH mode, leave, approve-leave, leave-balance |
| 📋 Compliance | `/compliance` | CRUD, generate-task, government-sync, export, import |
| 📊 Reports | `/reports` | revenue, productivity, profitability, financial-summary, DSC-expiry, unbilled-tasks, consulting-profitability |
| 🔔 Webhooks | `/webhooks` | razorpay, payu, phonepe (HMAC-SHA256 verified) |
| 🔑 Credentials | `/credentials` | store, reveal (Admin only), share, audit-log |
| 📄 Contracts | `/contracts` | CRUD, renew, engagement-letter, generate-invoice, pause/resume |
| 💬 Communications | `/communications` | send, bulk-send, logs, whatsapp-bot, whatsapp-templates, email-templates, unsubscribes |
| 🌐 Client Portal | `/portal` | auth, dashboard, invoices, tasks, docs, chat, payments, ledger, activity-log |
| 🏭 Industry Config | `/industry-config` | modules, seed-templates, onboarding, terminology |
| 🔌 Integrations | `/integrations` | GST, MCA, Tally, Zoho, QuickBooks, Slack, GitHub, Calendar |
| 🔍 Search | `/search` | global search across clients, tasks, invoices, contracts, docs |
| 🏗️ Industry Features | `/industry` | DSC, ITR, Form26AS, sprints, bugs (priority), SLA, cases, board-meetings, share-registry, campaigns, content, media-plans, brand-assets, milestones, jobs, candidates, interviews |
| 💳 Subscriptions | `/subscriptions` | plans, subscribe, upgrade, cancel, payments, webhooks |
| 📈 Dashboard | `/dashboard` | summary, task-stats, revenue-chart, leaderboard, compliance-widget, filing-counters, holidays, recent-activities (paginated+filtered) |
| ⚙️ Settings | `/settings` | profile, org, preferences, SMTP, white-label, workflow-stages, website-builder, comm-triggers, task-fields, terminology |
| 🎭 Roles | `/roles` | CRUD, per-module permissions, default-permissions (/roles/default-permissions alias) |
| 💚 Health | `/health` | no auth required — `GET /health` |
| 🔴 Super Admin | `/admin` | platform analytics, tenant mgmt, coupons, webhook logs, broadcast, plan management |

---

## 💳 Subscription Plans

| 🏷️ Plan | 💰 Monthly | 📅 Yearly | 👥 Max Clients | 👤 Max Users | 🔑 Plan ID |
|--------|----------|---------|-------------|-----------|---------|
| 🆓 Free | ₹0 | ₹0 | 10 | 5 | `11111111-1111-1111-1111-111111111111` |
| ⭐ Professional | ₹2,999 | ₹28,790 | 100 | 25 | `22222222-2222-2222-2222-222222222222` |
| 🚀 Enterprise | ₹7,999 | ₹76,790 | Unlimited | 100 | `33333333-3333-3333-3333-333333333333` |

> ⚠️ Exceeding plan limits returns `403 Forbidden` on client/user creation.

---

## 🏭 Industry-Specific Features

| 🏭 Industry | ✨ Unique Features |
|------------|-----------------|
| 📊 CA Firm | DSC management, bulk ITR tracker, Form 26AS reconciliation, GST API, Tally sync |
| ⚖️ Law Firm | Case stage workflows, opposing counsel tracking, hearing alerts (Celery) |
| 📋 CS Firm | Board meeting management, share registry, MCA V3 API |
| 🎯 Consulting | Milestone billing, engagement letters, project profitability |
| 👥 HR Firm | Candidate pipeline, interview scheduling, offer letters, placement invoicing |
| 📣 Marketing | Campaign management, content approval, media plans, brand asset library |
| 💻 IT Company | Sprint boards, bug tracker, SLA breach alerts (Celery), GitHub integration |

---

## 🔌 Third-Party Integrations

> All **mock-ready** — set API keys in `.env` to go live instantly.

| 🔌 Integration | 🔗 Endpoint |
|--------------|-----------|
| 💳 Razorpay | `/webhooks/razorpay` |
| 💳 PayU | `/webhooks/payu` |
| 📱 PhonePe | `/webhooks/phonepe` |
| 🏛️ GST Portal API | `/integrations/gst/*` |
| 🏢 MCA Portal API | `/integrations/mca/*` |
| 📊 Tally ERP (XML) | `/integrations/tally/*` |
| 📚 Zoho Books | `/integrations/zoho/*` |
| 🔢 QuickBooks Online | `/integrations/quickbooks/*` |
| 💬 Slack | `/integrations/slack/notify` |
| 🐙 GitHub | `/integrations/github/*` |
| 📅 Google Calendar | `/integrations/google-calendar/*` |
| 📆 Outlook Calendar | `/integrations/outlook-calendar/*` |
| 🔔 Firebase FCM | Mobile push (background Celery worker) |
| 💬 WhatsApp Business | `/communications/whatsapp-bot/webhook` (OpenAI-powered when key set) |

---

## 📨 Standard Response Format

Every endpoint returns the same envelope — easy to handle on any client:

```json
✅ Success:  { "success": true,  "message": "Operation successful", "data": { ... } }
❌ Error:    { "success": false, "message": "What went wrong",      "data": null    }
```

---

> 💡 **Tip:** Use the **Authorize** button at the top of this page to set your token once
> and it will be sent automatically on every request you make from Swagger UI.
"""




VISIBLE_MODULES = {"Auth", "Tenants", "Compliance", "Dashboard"}

_TAGS_METADATA = [
    {"name": "Auth", "description": "JWT login, refresh token, OTP login for clients, TOTP/2FA setup & enable/disable, logout."},
    {"name": "Tenants", "description": "Tenant provisioning, subscription plans (read), white-label config, platform analytics (Super Admin)."},
    {"name": "Compliance", "description": "Compliance calendar, deadline tracking, auto-task generation."},
    {"name": "Dashboard", "description": "Real-time dashboard: summary stats, task due/overdue counts, revenue chart (6 months), team productivity, top performers, recent activities (paginated, type-filtered), upcoming tasks, compliance widget, filing counters by form type, upcoming Indian holidays."},
]

@asynccontextmanager
async def lifespan(app: FastAPI):
    print_startup_banner(port=8000)
    # Initialize Sentry (no-op if SENTRY_DSN is empty)
    if settings.SENTRY_DSN:
        try:
            import sentry_sdk
            sentry_sdk.init(
                dsn=settings.SENTRY_DSN,
                environment=settings.ENVIRONMENT,
                traces_sample_rate=0.2,
                profiles_sample_rate=0.1,
            )
            logger.info("Sentry initialized")
        except ImportError:
            logger.warning("sentry-sdk not installed — skipping Sentry init")
    # Wire rate limiter with Redis (fails open if Redis unavailable)
    from app.db.redis import get_redis
    redis = await get_redis()
    app.state.redis = redis
    yield
    await engine.dispose()


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=_DESCRIPTION,
    openapi_tags=_TAGS_METADATA,
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Inject X-Tenant-ID as a named security scheme so Swagger's Authorize
# dialog shows it alongside the Bearer token.
from fastapi.openapi.utils import get_openapi

def custom_openapi():
    if app.openapi_schema:
        return app.openapi_schema
    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        tags=_TAGS_METADATA,
        routes=app.routes,
    )
    schema.setdefault("components", {}).setdefault("securitySchemes", {})
    schema["components"]["securitySchemes"]["TenantID"] = {
        "type": "apiKey",
        "in": "header",
        "name": "X-Tenant-ID",
        "description": "Tenant UUID — required for all routes except /auth/*, /health, /docs. CA Firm: 37eb7e83-d414-4c86-96c4-191a68da42f1",
    }

    # ── Filter: keep only paths that belong to MY_MODULES ────────────────────
    filtered_paths = {}
    for path, path_item in schema.get("paths", {}).items():
        filtered_ops = {}
        for method, operation in path_item.items():
            if not isinstance(operation, dict):
                filtered_ops[method] = operation
                continue
            tags = operation.get("tags", [])
            # Keep operation only if at least one tag is in VISIBLE_MODULES
            if any(t in VISIBLE_MODULES for t in tags):
                # Add TenantID to security
                sec = operation.get("security", [])
                if sec:
                    for req in sec:
                        req["TenantID"] = []
                else:
                    operation["security"] = [{"BearerAuth": [], "TenantID": []}]
                filtered_ops[method] = operation
        if filtered_ops:
            filtered_paths[path] = filtered_ops

    schema["paths"] = filtered_paths

    # ── Keep only MY_MODULES tags in the tag list ─────────────────────────────
    schema["tags"] = [t for t in schema.get("tags", []) if t["name"] in VISIBLE_MODULES]

    app.openapi_schema = schema
    return app.openapi_schema

app.openapi = custom_openapi

register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.ALLOWED_HOSTS)
app.add_middleware(AuditMiddleware)
app.add_middleware(TenantMiddleware)
app.add_middleware(AccessLogMiddleware)
app.add_middleware(RateLimitMiddleware)

app.include_router(api_router, prefix=settings.API_V1_STR)

# ── WebSocket Chat ────────────────────────────────────────────────────────────
from fastapi import WebSocket, WebSocketDisconnect
from typing import Dict, List
import json

class ChatConnectionManager:
    """
    Multi-process safe WebSocket manager using Redis pub/sub.
    Each worker subscribes to chat:{client_id} and fans out to its local connections.
    Falls back to in-memory only if Redis is unavailable.
    """
    def __init__(self):
        self.active: Dict[str, List[WebSocket]] = {}

    async def connect(self, client_id: str, ws: WebSocket):
        await ws.accept()
        self.active.setdefault(client_id, []).append(ws)

    def disconnect(self, client_id: str, ws: WebSocket):
        if client_id in self.active:
            self.active[client_id] = [w for w in self.active[client_id] if w != ws]

    async def broadcast_to_client(self, client_id: str, data: dict):
        """Publish to Redis so all workers receive it, then fan out locally."""
        payload = json.dumps(data)
        # Redis publish (best-effort — never crashes the WS handler)
        try:
            redis = getattr(app.state, "redis", None)
            if redis:
                await redis.publish(f"chat:{client_id}", payload)
                return  # Redis subscriber loop handles local fan-out
        except Exception:
            pass
        # Fallback: direct local fan-out (single-worker only)
        await self._local_broadcast(client_id, payload)

    async def _local_broadcast(self, client_id: str, payload: str):
        for ws in list(self.active.get(client_id, [])):
            try:
                await ws.send_text(payload)
            except Exception:
                pass

    async def start_redis_subscriber(self, client_id: str):
        """Subscribe to Redis channel and fan out to local WS connections."""
        try:
            redis = getattr(app.state, "redis", None)
            if not redis:
                return
            # Use redis-py pubsub (works with redis>=4.2 async client)
            pubsub = redis.pubsub()
            await pubsub.subscribe(f"chat:{client_id}")
            async for message in pubsub.listen():
                if message["type"] == "message":
                    await self._local_broadcast(client_id, message["data"])
                if not self.active.get(client_id):
                    break  # no more local connections — stop listening
            await pubsub.unsubscribe(f"chat:{client_id}")
        except Exception:
            pass  # Redis unavailable — graceful degradation

chat_manager = ChatConnectionManager()


@app.websocket("/ws/chat/{client_id}")
async def websocket_chat(websocket: WebSocket, client_id: str):
    """
    WebSocket endpoint for real-time client ↔ admin chat.
    Auth: pass token as query param ?token=<jwt>
    """
    from app.core.security import decode_token
    from app.db.session import AsyncSessionLocal
    from app.models.communication import ChatMessage
    from app.models.client import Client
    from sqlalchemy import select
    import uuid as _uuid
    from datetime import datetime, timezone

    token = websocket.query_params.get("token", "")
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        await websocket.close(code=4001)
        return

    user_id = payload.get("sub")
    tenant_id = payload.get("tenant_id")
    role = payload.get("role", "")

    await chat_manager.connect(client_id, websocket)

    # Start Redis subscriber once per connection (not per message)
    import asyncio
    asyncio.create_task(chat_manager.start_redis_subscriber(client_id))

    try:
        from app.db.session import AsyncSessionLocal
        async with AsyncSessionLocal() as session:
            # Verify client_id belongs to this user (if client role)
            if role == "client":
                stmt = select(Client).where(
                    Client.id == client_id,
                    Client.portal_user_id == user_id,
                    Client.tenant_id == tenant_id,
                    Client.is_deleted == False,
                )
                client = (await session.execute(stmt)).scalar_one_or_none()
                if not client:
                    await websocket.close(code=4003)
                    return

            while True:
                data = await websocket.receive_text()
                msg_data = json.loads(data)
                text = msg_data.get("message", "").strip()
                if not text:
                    continue

                sender_type = ChatMessage.resolve_sender_type(role)
                msg = ChatMessage(
                    id=_uuid.uuid4(),
                    tenant_id=tenant_id,
                    client_id=client_id,
                    sender_type=sender_type,
                    sender_id=user_id,
                    message=text,
                )
                session.add(msg)
                await session.commit()

                broadcast = {
                    "id": str(msg.id),
                    "sender_type": sender_type,
                    "sender_id": user_id,
                    "message": text,
                    "created_at": datetime.now(timezone.utc).isoformat(),
                }
                await chat_manager.broadcast_to_client(client_id, broadcast)

    except WebSocketDisconnect:
        chat_manager.disconnect(client_id, websocket)
    except Exception:
        chat_manager.disconnect(client_id, websocket)

# Serve uploaded files (local storage only)
import os
from fastapi.staticfiles import StaticFiles
_upload_dir = settings.LOCAL_UPLOAD_DIR
os.makedirs(_upload_dir, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=_upload_dir), name="uploads")


@app.get("/health", tags=["Health"])
async def health_check():
    return {"success": True, "status": "ok", "message": "Service is healthy", "data": {"version": settings.VERSION}}


# ── Landing Page ──────────────────────────────────────────────────────────────
from app.api.v1.endpoints.landing import router as landing_router
app.include_router(landing_router)