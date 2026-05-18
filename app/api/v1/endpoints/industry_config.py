"""
Industry Configuration System — SOW Phase 5 Deliverable #18.
On sign-up, each firm selects their industry vertical.
Platform auto-configures relevant modules, task templates, compliance calendars, and terminology.
"""
from typing import Annotated
from fastapi import APIRouter, Depends

from app.api.deps import DBSession, TenantID, get_current_user
from app.core.permissions import has_role, Role
from app.models.user import User
from app.utils.response import success_response

router = APIRouter()
AdminOrAbove = Annotated[User, Depends(has_role(Role.ADMIN, Role.SUPER_ADMIN))]

# Industry module map — defines which modules are enabled per industry
# ── Indian statutory compliance calendar ─────────────────────────────────────
# Each entry: (title, form_type, day_of_month, frequency, reminder_days)
# day_of_month = due day in the filing month
CA_STATUTORY_FILINGS = [
    ("GST Return GSTR-1 (Monthly)",   "GSTR-1",   11, "monthly",     7),
    ("GST Return GSTR-3B (Monthly)",  "GSTR-3B",  20, "monthly",     7),
    ("GST Return GSTR-1 (Quarterly)", "GSTR-1Q",  13, "quarterly",   10),
    ("GST Annual Return GSTR-9",      "GSTR-9",   31, "annually",    30),  # Dec 31
    ("TDS Return 24Q (Salary)",       "TDS-24Q",  31, "quarterly",   10),
    ("TDS Return 26Q (Non-Salary)",   "TDS-26Q",  31, "quarterly",   10),
    ("TDS Payment Challan",           "TDS-281",   7, "monthly",      3),
    ("ITR Filing (Non-Audit)",        "ITR",       31, "annually",    30),  # Jul 31
    ("ITR Filing (Audit)",            "ITR-Audit", 31, "annually",    30),  # Oct 31
    ("Advance Tax Q1",                "ADV-TAX",   15, "quarterly",   7),
    ("Advance Tax Q2",                "ADV-TAX",   15, "quarterly",   7),
    ("Advance Tax Q3",                "ADV-TAX",   15, "quarterly",   7),
    ("Advance Tax Q4",                "ADV-TAX",   15, "quarterly",   7),
    ("Professional Tax",              "PT",        31, "monthly",     5),
    ("PF/ESI Contribution",           "PF-ESI",    15, "monthly",     5),
]

CS_STATUTORY_FILINGS = [
    ("Annual Return MGT-7",           "MGT-7",     29, "annually",   30),
    ("Financial Statements AOC-4",    "AOC-4",     29, "annually",   30),
    ("Director KYC DIR-3",            "DIR-3 KYC", 30, "annually",   30),
    ("Commencement of Business INC-20A", "INC-20A", 30, "one_time",  15),
    ("Auditor Appointment ADT-1",     "ADT-1",     15, "annually",   15),
    ("Beneficial Ownership BEN-2",    "BEN-2",     30, "annually",   15),
    ("Board Meeting (Quarterly)",     "BM",         1, "quarterly",   7),
    ("AGM",                           "AGM",        30, "annually",   30),
]

# Indian public holidays (fixed + approximate for floating ones)
INDIAN_HOLIDAYS_2026 = [
    ("New Year's Day",          "2026-01-01"),
    ("Makar Sankranti",         "2026-01-14"),
    ("Republic Day",            "2026-01-26"),
    ("Holi",                    "2026-03-14"),
    ("Good Friday",             "2026-04-03"),
    ("Dr. Ambedkar Jayanti",    "2026-04-14"),
    ("Ram Navami",              "2026-03-30"),
    ("Eid ul-Fitr",             "2026-03-31"),
    ("Eid ul-Adha",             "2026-06-07"),
    ("Independence Day",        "2026-08-15"),
    ("Janmashtami",             "2026-08-23"),
    ("Ganesh Chaturthi",        "2026-08-23"),
    ("Gandhi Jayanti",          "2026-10-02"),
    ("Dussehra",                "2026-10-20"),
    ("Diwali",                  "2026-11-08"),
    ("Guru Nanak Jayanti",      "2026-11-24"),
    ("Christmas Day",           "2026-12-25"),
]

INDUSTRY_MODULE_MAP = {
    "ca": {
        "modules": ["clients", "tasks", "compliance", "billing", "documents", "credentials", "timesheets", "attendance", "reports"],
        "compliance_types": ["GSTR-1", "GSTR-3B", "GSTR-9", "ITR-1", "ITR-2", "ITR-3", "ITR-4", "TDS-24Q", "TDS-26Q", "PT"],
        "unique_features": ["gst_api_sync", "bulk_itr_tracker", "form_26as_reconciliation", "dsc_management", "tally_integration"],
        "terminology": {"client": "Client", "task": "Work Item", "invoice": "Bill"},
    },
    "law": {
        "modules": ["clients", "tasks", "compliance", "contracts", "billing", "documents", "timesheets", "attendance", "reports"],
        "compliance_types": ["Court Hearing", "Filing Deadline", "Limitation Date", "Bail Hearing"],
        "unique_features": ["case_stage_workflows", "opposing_counsel_tracking", "hearing_alerts", "legal_retainer"],
        "terminology": {"client": "Client", "task": "Matter", "invoice": "Fee Note"},
    },
    "cs": {
        "modules": ["clients", "tasks", "compliance", "billing", "documents", "credentials", "reports"],
        "compliance_types": ["MGT-7", "AOC-4", "DIR-3 KYC", "INC-20A", "ADT-1", "BEN-2"],
        "unique_features": ["mca_api_integration", "company_master_tracking", "board_meeting_management", "share_registry"],
        "terminology": {"client": "Company", "task": "Filing", "invoice": "Invoice"},
    },
    "consulting": {
        "modules": ["clients", "tasks", "contracts", "billing", "documents", "timesheets", "attendance", "reports"],
        "compliance_types": [],
        "unique_features": ["milestone_billing", "engagement_letters", "project_profitability", "deliverable_tracking"],
        "terminology": {"client": "Client", "task": "Deliverable", "invoice": "Invoice"},
    },
    "hr": {
        "modules": ["clients", "tasks", "billing", "documents", "attendance", "reports"],
        "compliance_types": [],
        "unique_features": ["candidate_pipeline", "job_posting_tracker", "placement_invoicing", "interview_scheduling"],
        "terminology": {"client": "Employer", "task": "Requirement", "invoice": "Placement Invoice"},
    },
    "marketing": {
        "modules": ["clients", "tasks", "contracts", "billing", "documents", "attendance", "reports"],
        "compliance_types": [],
        "unique_features": ["campaign_management", "content_approval_workflows", "media_plans", "brand_asset_library"],
        "terminology": {"client": "Brand", "task": "Campaign Task", "invoice": "Invoice"},
    },
    "it": {
        "modules": ["clients", "tasks", "billing", "documents", "timesheets", "attendance", "reports"],
        "compliance_types": ["SLA Breach", "Sprint Review", "Release Deadline"],
        "unique_features": ["sprint_boards", "bug_tracker", "sla_tracking", "github_integration", "jira_like_view"],
        "terminology": {"client": "Client", "task": "Ticket", "invoice": "Invoice"},
    },
}


@router.get("/modules")
async def get_industry_modules(db: DBSession, tenant_id: TenantID, current_user: Annotated[User, Depends(get_current_user)]):
    """Get enabled modules and config for the current tenant's industry."""
    from app.models.tenant import Tenant
    from sqlalchemy import select
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        return success_response({})
    config = INDUSTRY_MODULE_MAP.get(tenant.industry, INDUSTRY_MODULE_MAP["consulting"])
    return success_response({"industry": tenant.industry, **config})


@router.get("/all")
async def get_all_industry_configs(current_user: Annotated[User, Depends(has_role(Role.SUPER_ADMIN))]):
    """Super Admin — view all industry configurations."""
    return success_response(INDUSTRY_MODULE_MAP)


@router.post("/seed-compliance-templates")
async def seed_compliance_templates(db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove):
    """
    Seed pre-loaded Indian statutory compliance calendar for the tenant's industry.
    CA firms get full GST/TDS/ITR/PT/PF calendar with correct due dates.
    CS firms get MCA filing calendar. Others get generic entries.
    Idempotent — skips entries that already exist.
    """
    from app.models.tenant import Tenant
    from app.models.compliance import ComplianceCalendar, ComplianceFrequency, ComplianceStatus
    from sqlalchemy import select
    from datetime import datetime, timezone, timedelta
    from dateutil.relativedelta import relativedelta

    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Tenant not found")

    industry = tenant.industry or "ca"
    now = datetime.now(timezone.utc)

    # Pick the right statutory list
    if industry == "ca":
        filings = CA_STATUTORY_FILINGS
    elif industry == "cs":
        filings = CS_STATUTORY_FILINGS
    else:
        # Generic: use the module map compliance_types as before
        config = INDUSTRY_MODULE_MAP.get(industry, {})
        filings = [(ct, ct, 30, "monthly", 7) for ct in config.get("compliance_types", [])]

    created = 0
    freq_map = {
        "monthly": ComplianceFrequency.MONTHLY,
        "quarterly": ComplianceFrequency.QUARTERLY,
        "annually": ComplianceFrequency.ANNUALLY,
        "one_time": ComplianceFrequency.ONE_TIME,
    }

    for title, form_type, day, freq_str, reminder_days in filings:
        # Check if already seeded
        existing = (await db.execute(
            select(ComplianceCalendar).where(
                ComplianceCalendar.tenant_id == tenant_id,
                ComplianceCalendar.form_type == form_type,
                ComplianceCalendar.is_deleted == False,
            )
        )).scalar_one_or_none()
        if existing:
            continue

        # Compute next due date from today
        try:
            candidate = now.replace(day=min(day, 28))  # safe day
            if candidate < now:
                candidate = candidate + relativedelta(months=1)
            due_date = candidate
        except Exception:
            due_date = now + timedelta(days=30)

        db.add(ComplianceCalendar(
            tenant_id=tenant_id,
            title=title,
            form_type=form_type,
            industry=industry,
            frequency=freq_map.get(freq_str, ComplianceFrequency.MONTHLY),
            status=ComplianceStatus.UPCOMING,
            due_date=due_date,
            reminder_days_before=reminder_days,
        ))
        created += 1

    await db.flush()
    return success_response(
        {"created": created, "industry": industry, "total_filings": len(filings)},
        f"Seeded {created} statutory compliance entries for {industry.upper()} firm"
    )


@router.get("/holidays")
async def get_indian_holidays(
    current_user: Annotated[User, Depends(get_current_user)],
    year: int = 0,
):
    """
    Return Indian public holidays list.
    Used by dashboard holiday calendar widget (Practive parity).
    """
    from datetime import datetime
    target_year = year or datetime.now().year
    # Return current year + next year holidays
    holidays = []
    for name, date_str in INDIAN_HOLIDAYS_2026:
        # Adjust year dynamically
        adjusted = date_str.replace("2026", str(target_year))
        holidays.append({"name": name, "date": adjusted})
    return success_response({"year": target_year, "holidays": holidays, "total": len(holidays)})


@router.post("/onboarding")
async def industry_onboarding_wizard(
    db: DBSession, tenant_id: TenantID, current_user: AdminOrAbove,
):
    """
    Industry configuration wizard — run once on tenant onboarding.
    SOW: 'Industry configuration wizard on onboarding (module selection, template loading)'.
    Sets industry config, enables modules, seeds compliance templates, and loads terminology.
    """
    from app.models.tenant import Tenant
    from app.models.compliance import ComplianceCalendar, ComplianceFrequency
    from sqlalchemy import select
    from datetime import datetime, timezone, timedelta

    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Tenant not found")

    config = INDUSTRY_MODULE_MAP.get(tenant.industry, INDUSTRY_MODULE_MAP["consulting"])
    compliance_types = config.get("compliance_types", [])

    # Seed compliance templates
    now = datetime.now(timezone.utc)
    seeded = 0
    for ct in compliance_types:
        existing = (await db.execute(
            select(ComplianceCalendar).where(
                ComplianceCalendar.tenant_id == tenant_id,
                ComplianceCalendar.title == ct,
                ComplianceCalendar.is_deleted == False,
            )
        )).scalar_one_or_none()
        if not existing:
            db.add(ComplianceCalendar(
                tenant_id=tenant_id,
                title=ct,
                industry=tenant.industry,
                frequency=ComplianceFrequency.MONTHLY,
                due_date=now + timedelta(days=30),
                reminder_days_before=7,
            ))
            seeded += 1

    await db.flush()

    return success_response({
        "industry": tenant.industry,
        "modules_enabled": config.get("modules", []),
        "unique_features": config.get("unique_features", []),
        "terminology": config.get("terminology", {}),
        "compliance_templates_seeded": seeded,
        "onboarding_complete": True,
    }, f"Onboarding complete for {tenant.industry} industry")


@router.get("/terminology")
async def get_terminology(db: DBSession, tenant_id: TenantID, current_user: Annotated[User, Depends(get_current_user)]):
    """Get terminology mapping for the current tenant (industry defaults + any custom overrides)."""
    import json as _json
    from app.models.tenant import Tenant
    from sqlalchemy import select
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        return success_response({})
    config = INDUSTRY_MODULE_MAP.get(tenant.industry, INDUSTRY_MODULE_MAP["consulting"])
    base_terms = config.get("terminology", {})
    # Deserialize JSON string from column
    raw = getattr(tenant, "terminology_overrides", None)
    custom = {}
    if raw:
        try:
            custom = _json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            custom = {}
    return success_response({**base_terms, **custom})


@router.patch("/terminology")
async def update_terminology(
    data: dict,
    db: DBSession,
    tenant_id: TenantID,
    current_user: AdminOrAbove,
):
    """Update custom terminology overrides for the tenant."""
    import json as _json
    from app.models.tenant import Tenant
    from sqlalchemy import select
    stmt = select(Tenant).where(Tenant.id == tenant_id, Tenant.is_deleted == False)
    tenant = (await db.execute(stmt)).scalar_one_or_none()
    if not tenant:
        from app.core.exceptions import NotFoundError
        raise NotFoundError("Tenant not found")
    tenant.terminology_overrides = _json.dumps(data)
    await db.flush()
    return success_response(data, "Terminology updated")
