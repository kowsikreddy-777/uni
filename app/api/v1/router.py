from fastapi import APIRouter
from app.api.v1.endpoints import (
    auth,
    tenants,
    users,
    clients,
    tasks,
    billing,
    documents,
    timesheets,
    attendance,
    compliance,
    reports,
    webhooks,
    credentials,
    contracts,
    communications,
    portal,
    industry_config,
    integrations,
    search,
    industry_features,
    dashboard,
    subscriptions,
    settings as settings_router,
    roles,
    admin,
    hr,
)
from app.api.v1.endpoints.tasks import todos_router, templates_router

api_router = APIRouter()

api_router.include_router(auth.router,               prefix="/auth",               tags=["Auth"])
api_router.include_router(tenants.router,            prefix="/tenants",            tags=["Tenants"])
api_router.include_router(users.router,              prefix="/users",              tags=["Users"])
api_router.include_router(clients.router,            prefix="/clients",            tags=["Clients"])
api_router.include_router(tasks.router,              prefix="/tasks",              tags=["Tasks"])
api_router.include_router(todos_router,              prefix="/todos",              tags=["Todos"])
api_router.include_router(templates_router,          prefix="/task-templates",     tags=["Task Templates"])
api_router.include_router(billing.router,            prefix="/billing",            tags=["Billing"])
api_router.include_router(documents.router,          prefix="/documents",          tags=["Documents"])
api_router.include_router(timesheets.router,         prefix="/timesheets",         tags=["Timesheets"])
api_router.include_router(attendance.router,         prefix="/attendance",         tags=["Attendance"])
api_router.include_router(compliance.router,         prefix="/compliance",         tags=["Compliance"])
api_router.include_router(reports.router,            prefix="/reports",            tags=["Reports"])
api_router.include_router(webhooks.router,           prefix="/webhooks",           tags=["Webhooks"])
api_router.include_router(credentials.router,        prefix="/credentials",        tags=["Credential Vault"])
api_router.include_router(contracts.router,          prefix="/contracts",          tags=["Contracts"])
api_router.include_router(communications.router,     prefix="/communications",     tags=["Communication Hub"])
api_router.include_router(portal.router,             prefix="/portal",             tags=["Client Portal"])
api_router.include_router(industry_config.router,    prefix="/industry-config",    tags=["Industry Config"])
api_router.include_router(integrations.router,       prefix="/integrations",       tags=["Integrations"])
api_router.include_router(search.router,             prefix="/search",             tags=["Search"])
api_router.include_router(industry_features.router,  prefix="/industry",           tags=["Industry Features"])
api_router.include_router(dashboard.router,          prefix="/dashboard",          tags=["Dashboard"])
api_router.include_router(subscriptions.router,      prefix="/subscriptions",      tags=["Subscriptions"])
api_router.include_router(settings_router.router,    prefix="/settings",           tags=["Settings"])
api_router.include_router(roles.router,              prefix="/roles",              tags=["Roles & Permissions"])
api_router.include_router(admin.router,              prefix="/admin",              tags=["Super Admin"])
api_router.include_router(hr.router,                prefix="/hr",                 tags=["HR Vertical"])
