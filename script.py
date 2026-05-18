"""
script.py - Master Seed Script for Universal Practice Management Platform
=========================================================================
Generates all demo/dev data in one shot. Run this after a fresh DB setup.

Usage:
    python script.py

Requirements:
    pip install faker passlib[bcrypt]

========================================================================
SEEDED TENANTS (7 industries)
========================================================================
  Sharma & Associates CA Firm   (CA)
    Tenant ID : 37eb7e83-d414-4c86-96c4-191a68da42f1

  Mehta Legal Partners LLP      (Law)
    Tenant ID : b52c4fe2-bce0-4e5a-be82-235c9740be67

  TechNova Solutions Pvt Ltd    (IT)
    Tenant ID : 0f366459-7eee-4127-ab8f-d625dd3f0535

  Kapoor & Co Company Secretaries (CS)
    Tenant ID : c1d2e3f4-a5b6-7890-cdef-123456789abc

  Vertex Consulting Group       (Consulting)
    Tenant ID : d2e3f4a5-b6c7-8901-defa-23456789abcd

  TalentBridge HR Solutions     (HR)
    Tenant ID : e3f4a5b6-c7d8-9012-efab-3456789abcde

  BrandSpark Marketing Agency   (Marketing)
    Tenant ID : f4a5b6c7-d8e9-0123-fabc-456789abcdef

========================================================================
STAFF CREDENTIALS  (password: Password@123 for all)
========================================================================
  CA Firm    : admin@sharma-ca.com
  Law Firm   : admin@mehta-legal.com
  IT Company : admin@technova.com
  CS Firm    : admin@kapoor-cs.com
  Consulting : admin@vertex-consulting.com
  HR Firm    : admin@talentbridge-hr.com
  Marketing  : admin@brandspark-mkt.com

  Each tenant also has: superadmin@{slug}.com, manager@{slug}.com,
  emp1-emp6@{slug}.com  (all password: Password@123)

========================================================================
EXCEL EMPLOYEES (CA Firm only)
========================================================================
  63 employees from Employee_Register.xlsx
  Email    : {emp_code.lower()}@sharma-ca.com  (e.g. lev029@sharma-ca.com)
  Password : {EmpCode}@123                     (e.g. LEV029@123)
  Managers : Durgaprasad Medipudi, Mani Kiran Kopanathi, Anusha Enigalla,
             Sameer Shaik, Kallamadi Kranti Kumar reddy, Nagendra Uggirala,
             Chandu Thota

========================================================================
CLIENT PORTAL CREDENTIALS
========================================================================
  Primary demo portal account (Sharma CA Firm):
    Tenant ID : 37eb7e83-d414-4c86-96c4-191a68da42f1
    Email     : client@sharma-ca.com
    Password  : Client@123
    Login URL : http://localhost:3000/portal/login

========================================================================
SUBSCRIPTION PLANS
========================================================================
  Free         : Rs.0/mo    | 10 clients  | 5 users   | ID: 11111111-1111-1111-1111-111111111111
  Professional : Rs.2999/mo | 100 clients | 25 users  | ID: 22222222-2222-2222-2222-222222222222
  Enterprise   : Rs.7999/mo | unlimited   | 100 users | ID: 33333333-3333-3333-3333-333333333333

========================================================================
DATABASE
========================================================================
  postgresql://postgres:1234@localhost:5432/upmp_db

========================================================================
WHAT GETS SEEDED
========================================================================
  7 Tenants (all 7 industry verticals) | 5 Roles/tenant
  63 Excel employees (CA) + standard users per tenant
  15 Clients/tenant | 30 Tasks/tenant | 12 Invoices/tenant
  Payments | Time entries | Attendance (30 days) | Contracts | Expenses
  Performance reviews | Compliance calendar | Todos | Task templates
  Service packages | Proformas | Credit notes | Milestones | Documents
  Credential vault | Communication logs | Notifications | Chat messages
  Audit logs | Security logs | HR module (IT) | Board meetings (Law)
  Case stages (Law) | Share registry (CA) | Campaigns (IT) | ITR filings (CA)
  Tenant integrations | Plans & subscriptions

  NOTE: Run `alembic upgrade head` before this script.
"""

import os, sys, uuid, random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from faker import Faker
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.db.session import SessionLocal, sync_engine
from app.db.base import Base
from app.models.tenant import Tenant, IndustryType, TenantStatus
from app.models.role import Role, UserRole
from app.models.user import User, PerformanceReview, UserRoleEnum, SecurityLog
from app.models.client import (Client, ClientType, ClientStatus, Contact,
                                ClientRelationshipHistory, ServicePackage, ClientServicePackage)
from app.models.task import (Task, TaskComment, TaskStatus, TaskPriority,
                              ChecklistItem, Todo, TodoRepeat, TaskTemplate)
from app.models.contract import Contract, ContractType, ContractStatus, BillingFrequency
from app.models.billing import (Invoice, InvoiceLineItem, Payment, Expense, CreditNote,
                                 InvoiceStatus, PaymentStatus, ExpenseCategory,
                                 Milestone, MilestoneStatus, Proforma, ProformaStatus)
from app.models.timesheet import TimeEntry, AttendanceRecord, TimerStatus, ApprovalStatus
from app.models.subscription import Plan, TenantSubscription, SubscriptionStatus, BillingCycle
from app.models.compliance import (ComplianceCalendar, ComplianceFrequency, ComplianceStatus,
                                    BoardMeeting, BoardMeetingStatus, CaseStage, ShareRegistry)
from app.models.communication import (CommunicationLog, ChannelType, MessageStatus,
                                       Notification, ChatMessage)
from app.models.document import Document, CredentialVault, DocumentInOutRegister
from app.models.integration import TenantIntegration
from app.models.hr import JobPosting, JobPostingStatus, Candidate, CandidateStatus, InterviewSchedule
from app.models.marketing import Campaign, CampaignStatus
from app.models.auth import AuditLog, ITRFiling

fake = Faker("en_IN")
Faker.seed(42)
random.seed(42)
pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto", bcrypt__rounds=4)  # low rounds for seeding speed
DEFAULT_PASSWORD = pwd_ctx.hash("Password@123")
CLIENT_PASSWORD  = pwd_ctx.hash("Client@123")

# -- Fixed IDs (never change) --------------------------------------------------
TENANT_CA_ID    = uuid.UUID("37eb7e83-d414-4c86-96c4-191a68da42f1")
TENANT_LAW_ID   = uuid.UUID("b52c4fe2-bce0-4e5a-be82-235c9740be67")
TENANT_IT_ID    = uuid.UUID("0f366459-7eee-4127-ab8f-d625dd3f0535")
TENANT_CS_ID    = uuid.UUID("c1d2e3f4-a5b6-7890-cdef-123456789abc")
TENANT_CON_ID   = uuid.UUID("d2e3f4a5-b6c7-8901-defa-23456789abcd")
TENANT_HR_ID    = uuid.UUID("e3f4a5b6-c7d8-9012-efab-3456789abcde")
TENANT_MKT_ID   = uuid.UUID("f4a5b6c7-d8e9-0123-fabc-456789abcdef")

PORTAL_USER_ID   = uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")
PORTAL_CLIENT_ID = uuid.UUID("b2c3d4e5-f6a7-8901-bcde-f12345678901")
PORTAL_EMAIL     = "client@sharma-ca.com"
PORTAL_NAME      = "Demo Client (Portal Test)"
PORTAL_PHONE     = "+919999999999"

PLAN_FREE_ID  = uuid.UUID("11111111-1111-1111-1111-111111111111")
PLAN_PRO_ID   = uuid.UUID("22222222-2222-2222-2222-222222222222")
PLAN_ENT_ID   = uuid.UUID("33333333-3333-3333-3333-333333333333")
# ------------------------------------------------------------------------------

STATES = ["Maharashtra", "Karnataka", "Tamil Nadu", "Delhi", "Gujarat",
          "Rajasthan", "Uttar Pradesh", "West Bengal", "Telangana", "Kerala"]

CA_DEPTS  = ["Audit", "Tax", "Compliance", "Accounts"]
CA_DESIGS = ["Senior CA", "Article Assistant", "Tax Manager", "Audit Associate",
             "Accounts Executive", "Compliance Officer"]

TASK_TITLES = {
    IndustryType.CA: [
        "Prepare GST Return - {c}", "File ITR - {c}", "TDS reconciliation - {c}",
        "Audit report - {c}", "Form 26AS review - {c}", "Advance tax calc - {c}",
        "ROC annual filing - {c}", "Balance sheet prep - {c}",
    ],
    IndustryType.LAW: [
        "Draft agreement - {c}", "Court hearing prep - {c}", "Legal notice - {c}",
        "Contract review - {c}", "Due diligence - {c}", "Affidavit prep - {c}",
    ],
    IndustryType.IT: [
        "Sprint planning - {c}", "Bug fix: login module - {c}", "API integration - {c}",
        "Code review - {c}", "Deploy to staging - {c}", "Performance audit - {c}",
        "Security scan - {c}", "DB migration - {c}",
    ],
    IndustryType.CS: [
        "Annual Return MGT-7 - {c}", "Financial Statements AOC-4 - {c}",
        "Director KYC DIR-3 - {c}", "Board Meeting minutes - {c}",
        "Share transfer - {c}", "Charge registration - {c}",
        "AGM preparation - {c}", "Auditor appointment ADT-1 - {c}",
    ],
    IndustryType.CONSULTING: [
        "Project kickoff - {c}", "Milestone delivery - {c}",
        "Strategy report - {c}", "Client presentation - {c}",
        "Feasibility study - {c}", "Process audit - {c}",
        "Deliverable review - {c}", "Engagement letter - {c}",
    ],
    IndustryType.HR: [
        "Candidate screening - {c}", "Interview scheduling - {c}",
        "Offer letter - {c}", "Placement invoice - {c}",
        "Job posting - {c}", "Background verification - {c}",
        "Onboarding checklist - {c}", "Payroll processing - {c}",
    ],
    IndustryType.MARKETING: [
        "Campaign planning - {c}", "Content creation - {c}",
        "Social media calendar - {c}", "Ad campaign launch - {c}",
        "Performance report - {c}", "Brand asset update - {c}",
        "Media plan - {c}", "Client review meeting - {c}",
    ],
}

SERVICES = {
    IndustryType.CA:  ["GST Filing", "ITR Filing", "TDS Return", "Audit Services", "Bookkeeping"],
    IndustryType.LAW: ["Legal Consultation", "Contract Drafting", "Court Representation", "Due Diligence"],
    IndustryType.IT:  ["Software Development", "API Integration", "Cloud Migration", "Security Audit", "Support Retainer"],
    IndustryType.CS:  ["Annual Return Filing", "Board Meeting Management", "Share Registry", "MCA Compliance", "Director KYC"],
    IndustryType.CONSULTING: ["Strategy Consulting", "Process Improvement", "Feasibility Study", "Project Management", "Advisory Retainer"],
    IndustryType.HR:  ["Recruitment Services", "Placement Services", "HR Consulting", "Payroll Processing", "Background Verification"],
    IndustryType.MARKETING: ["Digital Marketing", "Content Marketing", "Brand Strategy", "Social Media Management", "Campaign Management"],
}

# -- All 63 Excel employees ----------------------------------------------------
EXCEL_EMPLOYEES = [
    {"emp_code": "LEV029", "full_name": "Abhilash Gurrampally",                    "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV039", "full_name": "Anusha Enigalla",                          "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV122", "full_name": "ARAVELLY THARUN",                          "team_lead": "Anusha Enigalla"},
    {"emp_code": "LEV047", "full_name": "Ashok Kota",                               "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV121", "full_name": "Baluguri Ashritha Rao",                    "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV116", "full_name": "Bhargava Sai Kolli",                       "team_lead": "Kallamadi Kranti Kumar reddy"},
    {"emp_code": "LEV027", "full_name": "Bogala Chandramouli",                      "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV023", "full_name": "Burri Gowtham",                            "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV001", "full_name": "CHANDU THOTA",                             "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV038", "full_name": "Cheekati Abhinaya",                        "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV014", "full_name": "Chodisetti Sri Rama Sai",                  "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV123", "full_name": "DHANIKELA BRAHMAM",                        "team_lead": "Anusha Enigalla"},
    {"emp_code": "LEV012", "full_name": "DHEERAJ KRISHNA JAKKULA",                  "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV028", "full_name": "Dorasala Nagendra Reddy",                  "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV017", "full_name": "Dubbaka Bharath",                          "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV026", "full_name": "Durga Sai Vara Prasad Chandragiri",        "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV031", "full_name": "Gorle Leela Sai Kumar",                    "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV127", "full_name": "Gubba Vasini",                             "team_lead": "Anusha Enigalla"},
    {"emp_code": "LEV005", "full_name": "Gurajapu Pavani",                          "team_lead": "Nagendra Uggirala"},
    {"emp_code": "LEV118", "full_name": "Hari Charan Teja Gudapati",                "team_lead": "Anusha Enigalla"},
    {"emp_code": "LEV050", "full_name": "Harsha Vardhan Naidu Dasireddy",           "team_lead": "Kallamadi Kranti Kumar reddy"},
    {"emp_code": "LEV044", "full_name": "Hemant Tukaram Pawade",                    "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV008", "full_name": "Hruthik Venkata Sai Ganesh Jamanu",        "team_lead": "CHANDU THOTA"},
    {"emp_code": "LEV033", "full_name": "Jagadeesh Bedolla",                        "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV128", "full_name": "Jothi Lakshmi A",                          "team_lead": "Anusha Enigalla"},
    {"emp_code": "LEV013", "full_name": "KALLAMADI KOWSIK REDDY",                   "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV011", "full_name": "Kallamadi Kranti Kumar reddy",             "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV004", "full_name": "Kallamadi keerthi",                        "team_lead": "Nagendra Uggirala"},
    {"emp_code": "LEV003", "full_name": "Kandepuneni Swetha Naga Durga",            "team_lead": "CHANDU THOTA"},
    {"emp_code": "LEV036", "full_name": "KASARAPU RAJESWAR REDDY",                  "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV019", "full_name": "Keerthi Ranjani Maddala",                  "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV032", "full_name": "Khuswanth Rao Jadav",                      "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV034", "full_name": "Kishore Tiruveedhula",                     "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV046", "full_name": "Kondareddy Revathi",                       "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV126", "full_name": "Korada Kavya",                             "team_lead": "Anusha Enigalla"},
    {"emp_code": "LEV035", "full_name": "Kothapalli sai Avinash Varma",             "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV048", "full_name": "Lokeshwar Reddy Kondappagari",             "team_lead": "Kallamadi Kranti Kumar reddy"},
    {"emp_code": "LEV010", "full_name": "MANI KIRAN KOPANATHI",                     "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV020", "full_name": "Manikanta Nedunuri",                       "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV120", "full_name": "Medipudi Durgaprasad",                     "team_lead": ""},
    {"emp_code": "LEV002", "full_name": "Minal Devidas Mahajan",                    "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV041", "full_name": "Mohammad Aslam Yakub Khan",                "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV042", "full_name": "Muniganti Sai sumiran",                    "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV117", "full_name": "N Sairam Srinivasa Chakravarthi Pothureddy", "team_lead": "Kallamadi Kranti Kumar reddy"},
    {"emp_code": "LEV040", "full_name": "Nagadurga Sarnala",                        "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV024", "full_name": "Nagendra Uggirala",                        "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV015", "full_name": "Nani venkata Ravi teja Maddala",           "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV022", "full_name": "Naveen Sai Koppereddy",                    "team_lead": "Nagendra Uggirala"},
    {"emp_code": "LEV025", "full_name": "Nollu Lalith Kumar",                       "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV021", "full_name": "Pagadala Anitha",                          "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV018", "full_name": "Peddireddy Sai Kumar Reddy",               "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV037", "full_name": "Pesaru Kireeti",                           "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV049", "full_name": "Pillala Sukanya Sukanya",                  "team_lead": "Kallamadi Kranti Kumar reddy"},
    {"emp_code": "LEV006", "full_name": "Potnuri Naveen Bhargav",                   "team_lead": "CHANDU THOTA"},
    {"emp_code": "LEV051", "full_name": "Pradeep Bantapalli",                       "team_lead": "Kallamadi Kranti Kumar reddy"},
    {"emp_code": "LEV016", "full_name": "Pramod Kumar Sindhe",                      "team_lead": "Sameer Shaik"},
    {"emp_code": "LEV009", "full_name": "Sameer Shaik",                             "team_lead": "Durgaprasad Medipudi"},
    {"emp_code": "LEV030", "full_name": "Sasi kumar Reddy Chintala",                "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV043", "full_name": "Satya Kiran Chelluboina",                  "team_lead": "Mani Kiran Kopanathi"},
    {"emp_code": "LEV124", "full_name": "Sumathi Mittapalli",                       "team_lead": "Anusha Enigalla"},
    {"emp_code": "LEV007", "full_name": "Syed Afran Ali",                           "team_lead": "CHANDU THOTA"},
    {"emp_code": "LEV119", "full_name": "Vamshi Hasanabada Vamshi",                 "team_lead": "Kallamadi Kranti Kumar reddy"},
    {"emp_code": "LEV125", "full_name": "Vijay Ram Maddukuri",                      "team_lead": "Anusha Enigalla"},
]

# -- Helpers -------------------------------------------------------------------

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

def past(days: int = 90) -> datetime:
    return utcnow() - timedelta(days=random.randint(1, days))

def future(days: int = 60) -> datetime:
    return utcnow() + timedelta(days=random.randint(1, days))

def fake_pan() -> str:
    L = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return "".join(random.choices(L, k=5)) + "".join(random.choices("0123456789", k=4)) + random.choice(L)

def fake_gstin(pan: str) -> str:
    return f"{str(random.randint(1,36)).zfill(2)}{pan}{random.randint(1,9)}Z{random.choice('0123456789ABCDEF')}"

def fake_phone() -> str:
    return f"+91{random.randint(7000000000, 9999999999)}"

def pick_invoice_status() -> InvoiceStatus:
    return random.choices(
        [InvoiceStatus.PAID, InvoiceStatus.SENT, InvoiceStatus.OVERDUE,
         InvoiceStatus.PARTIALLY_PAID, InvoiceStatus.DRAFT],
        weights=[40, 25, 15, 10, 10],
    )[0]

def pick_task_status() -> TaskStatus:
    return random.choices(
        [TaskStatus.COMPLETED, TaskStatus.IN_PROGRESS, TaskStatus.TODO,
         TaskStatus.IN_REVIEW, TaskStatus.BLOCKED],
        weights=[35, 30, 20, 10, 5],
    )[0]


# -- Platform Super Admin ------------------------------------------------------

PLATFORM_TENANT_ID = uuid.UUID("a0000000-0000-0000-0000-000000000001")
PLATFORM_ADMIN_ID  = uuid.UUID("a0000000-0000-0000-0000-000000000002")
PLATFORM_ADMIN_PASSWORD = pwd_ctx.hash("SuperAdmin@123")

def seed_platform_superadmin(db: Session) -> None:
    """
    Seeds the one true platform-level super admin.
    This account is NOT scoped to any firm — it accesses ALL tenants
    via the /dashboard/admin panel.

    Credentials:
        Tenant ID : a0000000-0000-0000-0000-000000000001
        Email     : superadmin@platform.com
        Password  : SuperAdmin@123
    """
    # Create a dedicated platform tenant (not a real firm)
    platform_tenant = Tenant(
        id=PLATFORM_TENANT_ID,
        name="Platform Administration",
        slug="platform-admin",
        domain="platform.com",
        industry=IndustryType.CA,   # placeholder — not used for routing
        status=TenantStatus.ACTIVE,
        subscription_plan="enterprise",
        max_users=999,
    )
    db.add(platform_tenant)
    db.flush()

    # Create the platform super admin user
    platform_admin = User(
        id=PLATFORM_ADMIN_ID,
        tenant_id=PLATFORM_TENANT_ID,
        full_name="Platform Super Admin",
        email="superadmin@platform.com",
        phone="+910000000000",
        hashed_password=PLATFORM_ADMIN_PASSWORD,
        role=UserRoleEnum.SUPER_ADMIN,
        is_active=True,
        is_verified=True,
        department="Platform",
        designation="Platform Administrator",
    )
    db.add(platform_admin)
    db.flush()
    print("  [+] Platform super admin: superadmin@platform.com / SuperAdmin@123")
    print(f"      Tenant ID: {PLATFORM_TENANT_ID}")


# -- Tenants -------------------------------------------------------------------

def seed_tenants(db: Session) -> list:
    data = [
        dict(id=TENANT_CA_ID,
             name="Sharma & Associates CA Firm", slug="sharma-ca",
             domain="sharma-ca.platform.com", industry=IndustryType.CA,
             status=TenantStatus.ACTIVE, subscription_plan="professional", max_users=50),
        dict(id=TENANT_LAW_ID,
             name="Mehta Legal Partners LLP", slug="mehta-legal",
             domain="mehta-legal.platform.com", industry=IndustryType.LAW,
             status=TenantStatus.ACTIVE, subscription_plan="enterprise", max_users=100),
        dict(id=TENANT_IT_ID,
             name="TechNova Solutions Pvt Ltd", slug="technova",
             domain="technova.platform.com", industry=IndustryType.IT,
             status=TenantStatus.ACTIVE, subscription_plan="professional", max_users=50),
        dict(id=TENANT_CS_ID,
             name="Kapoor & Co Company Secretaries", slug="kapoor-cs",
             domain="kapoor-cs.platform.com", industry=IndustryType.CS,
             status=TenantStatus.ACTIVE, subscription_plan="professional", max_users=25),
        dict(id=TENANT_CON_ID,
             name="Vertex Consulting Group", slug="vertex-consulting",
             domain="vertex-consulting.platform.com", industry=IndustryType.CONSULTING,
             status=TenantStatus.ACTIVE, subscription_plan="professional", max_users=25),
        dict(id=TENANT_HR_ID,
             name="TalentBridge HR Solutions", slug="talentbridge-hr",
             domain="talentbridge-hr.platform.com", industry=IndustryType.HR,
             status=TenantStatus.ACTIVE, subscription_plan="professional", max_users=25),
        dict(id=TENANT_MKT_ID,
             name="BrandSpark Marketing Agency", slug="brandspark-mkt",
             domain="brandspark-mkt.platform.com", industry=IndustryType.MARKETING,
             status=TenantStatus.ACTIVE, subscription_plan="professional", max_users=25),
    ]
    tenants = [Tenant(**d) for d in data]
    db.add_all(tenants)
    db.flush()
    print(f"  [+] {len(tenants)} tenants")
    return tenants


# -- Roles ---------------------------------------------------------------------

def seed_roles(db: Session, tenants: list) -> dict:
    role_defs = [
        ("SUPER_ADMIN", "Full platform access"),
        ("ADMIN",       "Firm administrator - full tenant access"),
        ("MANAGER",     "Team manager - clients, tasks, billing, approve leaves"),
        ("EMPLOYEE",    "Staff member - assigned work only"),
        ("CLIENT",      "Client portal - own data only"),
    ]
    roles_map = {}
    for t in tenants:
        roles_map[t.id] = {}
        for name, desc in role_defs:
            r = Role(tenant_id=t.id, name=name, description=desc)
            db.add(r)
            roles_map[t.id][name] = r
    db.flush()
    print(f"  [+] {len(tenants) * len(role_defs)} roles")
    return roles_map


# -- Excel Employees (CA tenant only) -----------------------------------------

def seed_excel_employees(db: Session, tenant_ca, roles_map: dict) -> list:
    """Seeds all 63 employees from Employee_Register.xlsx into CA tenant."""
    # Build set of team lead names (normalised to lowercase)
    team_leads = {r["team_lead"].lower().strip() for r in EXCEL_EMPLOYEES if r["team_lead"].strip()}
    # Also treat Medipudi Durgaprasad as manager (top-level)
    team_leads.add("medipudi durgaprasad")

    # Pre-hash all unique emp passwords up front (faster than per-loop hashing)
    _pw_cache: dict = {}

    def _hash(code: str) -> str:
        if code not in _pw_cache:
            _pw_cache[code] = pwd_ctx.hash(f"{code}@123")
        return _pw_cache[code]

    created = []
    for i, emp in enumerate(EXCEL_EMPLOYEES):
        is_manager = emp["full_name"].lower().strip() in team_leads
        role_enum  = UserRoleEnum.MANAGER if is_manager else UserRoleEnum.EMPLOYEE
        role_name  = "MANAGER" if is_manager else "EMPLOYEE"
        password   = _hash(emp['emp_code'])
        dept       = CA_DEPTS[i % len(CA_DEPTS)]
        desig      = "Team Lead" if is_manager else CA_DESIGS[i % len(CA_DESIGS)]

        user = User(
            tenant_id=tenant_ca.id,
            full_name=emp["full_name"],
            email=f"{emp['emp_code'].lower()}@sharma-ca.com",
            phone=fake_phone(),
            hashed_password=password,
            role=role_enum,
            is_active=True,
            is_verified=True,
            department=dept,
            designation=desig,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(user_id=user.id, role_id=roles_map[tenant_ca.id][role_name].id))
        created.append(user)

    print(f"  [+] {len(created)} employees from Excel (CA tenant)")
    return created


# -- Standard Users (all tenants) ---------------------------------------------

def seed_users(db: Session, tenants: list, roles_map: dict, excel_employees_map: dict) -> dict:
    DEPTS = {
        IndustryType.CA:  ["Audit", "Tax", "Compliance", "Accounts"],
        IndustryType.LAW: ["Litigation", "Corporate", "Real Estate", "IPR"],
        IndustryType.IT:  ["Backend", "Frontend", "DevOps", "QA"],
        IndustryType.CS:  ["Secretarial", "Compliance", "Corporate Law", "Governance"],
        IndustryType.CONSULTING: ["Strategy", "Operations", "Finance", "Technology"],
        IndustryType.HR:  ["Recruitment", "Talent Acquisition", "HR Operations", "Payroll"],
        IndustryType.MARKETING: ["Digital", "Content", "Brand", "Performance"],
    }
    DESIGS = {
        IndustryType.CA:  ["Senior CA", "Article Assistant", "Tax Manager", "Audit Associate"],
        IndustryType.LAW: ["Senior Advocate", "Junior Associate", "Paralegal", "Legal Researcher"],
        IndustryType.IT:  ["Senior Developer", "Junior Developer", "DevOps Engineer", "QA Engineer"],
        IndustryType.CS:  ["Company Secretary", "CS Associate", "Compliance Officer", "Governance Analyst"],
        IndustryType.CONSULTING: ["Senior Consultant", "Analyst", "Project Manager", "Associate Consultant"],
        IndustryType.HR:  ["Senior Recruiter", "HR Executive", "Talent Acquisition Lead", "HR Analyst"],
        IndustryType.MARKETING: ["Marketing Manager", "Content Strategist", "Digital Analyst", "Brand Executive"],
    }
    users_map = {}
    for t in tenants:
        users_map[t.id] = {
            "admin": None, "manager": None, "super_admin": None,
            "employees": [], "client_users": [],
        }
        tr     = roles_map[t.id]
        depts  = DEPTS.get(t.industry, ["Operations"])
        desigs = DESIGS.get(t.industry, ["Executive"])

        # SUPER_ADMIN
        superadmin = User(
            tenant_id=t.id, full_name="Platform Super Admin",
            email=f"superadmin@{t.slug}.com", phone=fake_phone(),
            hashed_password=DEFAULT_PASSWORD, role=UserRoleEnum.SUPER_ADMIN,
            is_active=True, is_verified=True,
            department="Platform", designation="Super Administrator",
        )
        db.add(superadmin); db.flush()
        db.add(UserRole(user_id=superadmin.id, role_id=tr["SUPER_ADMIN"].id))
        users_map[t.id]["super_admin"] = superadmin

        # ADMIN
        admin = User(
            tenant_id=t.id, full_name=fake.name(),
            email=f"admin@{t.slug}.com", phone=fake_phone(),
            hashed_password=DEFAULT_PASSWORD, role=UserRoleEnum.ADMIN,
            is_active=True, is_verified=True,
            department="Management", designation="Managing Partner",
        )
        db.add(admin); db.flush()
        db.add(UserRole(user_id=admin.id, role_id=tr["ADMIN"].id))
        users_map[t.id]["admin"] = admin

        # MANAGER
        manager = User(
            tenant_id=t.id, full_name=fake.name(),
            email=f"manager@{t.slug}.com", phone=fake_phone(),
            hashed_password=DEFAULT_PASSWORD, role=UserRoleEnum.MANAGER,
            is_active=True, is_verified=True,
            department=random.choice(depts), designation="Senior Manager",
        )
        db.add(manager); db.flush()
        db.add(UserRole(user_id=manager.id, role_id=tr["MANAGER"].id))
        users_map[t.id]["manager"] = manager

        # EMPLOYEES (emp1-emp6)
        for i in range(6):
            emp = User(
                tenant_id=t.id, full_name=fake.name(),
                email=f"emp{i+1}@{t.slug}.com", phone=fake_phone(),
                hashed_password=DEFAULT_PASSWORD, role=UserRoleEnum.EMPLOYEE,
                is_active=True, is_verified=True,
                department=random.choice(depts), designation=random.choice(desigs),
            )
            db.add(emp); db.flush()
            db.add(UserRole(user_id=emp.id, role_id=tr["EMPLOYEE"].id))
            users_map[t.id]["employees"].append(emp)

        # For CA tenant, also include Excel employees in the employees list
        if t.id == TENANT_CA_ID and excel_employees_map:
            users_map[t.id]["employees"].extend(excel_employees_map)

        # CLIENT PORTAL USERS (15 random)
        for i in range(15):
            cu = User(
                tenant_id=t.id, full_name=fake.name(),
                email=fake.unique.email(), phone=fake_phone(),
                hashed_password=DEFAULT_PASSWORD, role=UserRoleEnum.CLIENT,
                is_active=True, is_verified=True,
            )
            db.add(cu); db.flush()
            db.add(UserRole(user_id=cu.id, role_id=tr["CLIENT"].id))
            users_map[t.id]["client_users"].append(cu)

    print(f"  [+] Standard users seeded (super_admin + admin + manager + 6 employees + 15 clients per tenant)")
    return users_map


# -- Portal Demo Client --------------------------------------------------------

def seed_portal_demo_client(db: Session, tenants: list, roles_map: dict) -> None:
    ca_tenant = next(t for t in tenants if t.id == TENANT_CA_ID)
    tr = roles_map[ca_tenant.id]

    portal_user = User(
        id=PORTAL_USER_ID,
        tenant_id=TENANT_CA_ID,
        full_name=PORTAL_NAME,
        email=PORTAL_EMAIL,
        phone=PORTAL_PHONE,
        hashed_password=CLIENT_PASSWORD,
        role=UserRoleEnum.CLIENT,
        is_active=True,
        is_verified=True,
    )
    db.add(portal_user); db.flush()
    db.add(UserRole(user_id=portal_user.id, role_id=tr["CLIENT"].id))

    portal_client = Client(
        id=PORTAL_CLIENT_ID,
        tenant_id=TENANT_CA_ID,
        display_name=PORTAL_NAME,
        client_type=ClientType.INDIVIDUAL,
        status=ClientStatus.ACTIVE,
        email=PORTAL_EMAIL,
        phone=PORTAL_PHONE,
        portal_user_id=portal_user.id,
        portal_enabled=True,
        client_code="SHR-DEMO",
    )
    db.add(portal_client); db.flush()
    print(f"  [+] Portal demo client: {PORTAL_EMAIL} / Client@123")


# -- Clients -------------------------------------------------------------------

def seed_clients(db: Session, tenants: list, users_map: dict) -> dict:
    STATUS_POOL = ([ClientStatus.ACTIVE] * 8 + [ClientStatus.PROSPECT] * 4
                   + [ClientStatus.INACTIVE] * 3)
    clients_map = {}
    for t in tenants:
        clients_map[t.id] = []
        employees    = users_map[t.id]["employees"]
        portal_users = users_map[t.id]["client_users"]
        for idx in range(15):
            is_co = random.random() > 0.4
            ctype = random.choice([ClientType.COMPANY, ClientType.LLP]) if is_co else ClientType.INDIVIDUAL
            pan   = fake_pan()
            c = Client(
                tenant_id=t.id,
                display_name=fake.company() if is_co else fake.name(),
                client_code=f"{t.slug.upper()[:3]}-{str(idx+1).zfill(4)}",
                client_type=ctype,
                status=STATUS_POOL[idx],
                email=fake.unique.email(),
                phone=fake_phone(),
                alternate_phone=fake_phone() if random.random() > 0.6 else None,
                address=fake.street_address(),
                city=fake.city(),
                state=random.choice(STATES),
                pincode=str(random.randint(100000, 999999)),
                country="India",
                pan=pan,
                gstin=fake_gstin(pan) if is_co else None,
                cin=(f"U{random.randint(10000,99999)}MH{random.randint(2000,2023)}"
                     f"PTC{random.randint(100000,999999)}") if ctype == ClientType.COMPANY else None,
                assigned_to=random.choice(employees).id,
                portal_user_id=portal_users[idx].id,
                portal_enabled=True,
                notes=fake.sentence() if random.random() > 0.5 else None,
                tags=",".join(random.sample(
                    ["vip", "priority", "new", "recurring", "corporate"], k=random.randint(1, 3))),
                file_number=f"{t.slug.upper()[:2]}-{str(idx+1).zfill(4)}",
                client_group=random.choice([
                    "GST Group", "ITR Group", "TDS Group",
                    "Audit Group", "Compliance Group", None
                ]),
            )
            db.add(c)
            clients_map[t.id].append(c)
    db.flush()
    print(f"  [+] {15 * len(tenants)} clients (15 per tenant)")
    return clients_map


# -- Service Packages ----------------------------------------------------------

def seed_service_packages(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    PKG_NAMES = {
        IndustryType.CA:  ["GST Filing Monthly", "ITR Filing Annual", "TDS Return Quarterly",
                           "Audit & Assurance", "Bookkeeping Monthly"],
        IndustryType.LAW: ["Court Representation", "Contract Drafting", "Legal Consultation Retainer",
                           "Due Diligence Package", "Compliance Advisory"],
        IndustryType.IT:  ["API Development", "Cloud Migration", "Security Audit",
                           "Support Retainer", "Sprint Delivery"],
        IndustryType.CS:  ["Annual Return Filing", "Board Meeting Management", "Share Registry Maintenance",
                           "MCA Compliance Package", "Director KYC Annual"],
        IndustryType.CONSULTING: ["Strategy Advisory Retainer", "Process Improvement Project",
                                   "Feasibility Study", "Project Management", "Executive Coaching"],
        IndustryType.HR:  ["Recruitment Package", "Bulk Hiring Retainer", "HR Consulting Monthly",
                           "Payroll Processing", "Background Verification"],
        IndustryType.MARKETING: ["Digital Marketing Monthly", "Content Creation Package",
                                  "Brand Strategy", "Social Media Management", "Performance Marketing"],
    }
    count = 0
    for t in tenants:
        names = PKG_NAMES.get(t.industry, PKG_NAMES[IndustryType.IT])
        packages = []
        for name in names:
            pkg = ServicePackage(
                tenant_id=t.id,
                name=name,
                description=fake.sentence(),
                base_price=str(random.randint(2000, 50000)),
                is_active=True,
            )
            db.add(pkg)
            packages.append(pkg)
        db.flush()
        admin = users_map[t.id]["admin"]
        for cl in clients_map[t.id]:
            for pkg in random.sample(packages, min(random.randint(2, 3), len(packages))):
                db.add(ClientServicePackage(
                    tenant_id=t.id,
                    client_id=cl.id,
                    package_id=pkg.id,
                    custom_price=str(random.randint(1500, 45000)),
                    assigned_by=admin.id,
                ))
                count += 1
    db.flush()
    print(f"  [+] Service packages and client assignments seeded")


# -- Tasks ---------------------------------------------------------------------

def seed_tasks(db: Session, tenants: list, users_map: dict, clients_map: dict) -> dict:
    tasks_map = {}
    for t in tenants:
        tasks_map[t.id] = []
        employees = users_map[t.id]["employees"]
        admin     = users_map[t.id]["admin"]
        clients   = clients_map[t.id]
        titles    = TASK_TITLES.get(t.industry, TASK_TITLES[IndustryType.IT])
        parents   = []
        for _ in range(24):
            cl     = random.choice(clients)
            status = pick_task_status()
            due    = future(45) if status not in (TaskStatus.COMPLETED, TaskStatus.CANCELLED) else past(30)
            done   = past(10) if status == TaskStatus.COMPLETED else None
            task = Task(
                tenant_id=t.id,
                title=random.choice(titles).format(c=cl.display_name),
                description=fake.paragraph(nb_sentences=2),
                status=status, priority=random.choice(list(TaskPriority)),
                client_id=cl.id, assigned_to=random.choice(employees).id,
                created_by=admin.id, due_date=due, completed_at=done,
                estimated_hours=random.choice([2, 4, 6, 8, 12, 16, 24]),
                is_recurring=random.random() > 0.8,
                recurrence_rule="FREQ=MONTHLY;BYMONTHDAY=15" if random.random() > 0.8 else None,
                workflow_stage=random.choice(["intake", "in_progress", "review", "delivery", "closed"]),
                tags=",".join(random.sample(
                    ["urgent", "compliance", "client-facing", "internal", "billable"], k=random.randint(1, 3))),
            )
            db.add(task)
            parents.append(task)
        db.flush()
        subtasks = []
        for i in range(6):
            parent = parents[i]
            sub = Task(
                tenant_id=t.id, title=f"Subtask: {fake.bs().capitalize()}",
                description=fake.sentence(),
                status=random.choice([TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.COMPLETED]),
                priority=parent.priority, client_id=parent.client_id,
                assigned_to=parent.assigned_to, created_by=admin.id,
                parent_task_id=parent.id, due_date=parent.due_date,
                estimated_hours=random.choice([1, 2, 3]),
            )
            db.add(sub)
            subtasks.append(sub)
        db.flush()
        tasks_map[t.id] = parents + subtasks
        for task in parents[:10]:
            for _ in range(2):
                db.add(TaskComment(
                    tenant_id=t.id, task_id=task.id,
                    user_id=random.choice(employees).id,
                    content=fake.sentence(), is_internal=random.choice([True, False]),
                ))
    db.flush()
    print(f"  [+] {30 * len(tenants)} tasks + subtasks + comments (30 per tenant)")
    return tasks_map


# -- Task Templates ------------------------------------------------------------

def seed_task_templates(db: Session, tenants: list, users_map: dict) -> None:
    TEMPLATES = {
        IndustryType.CA: [
            ("GST Filing Template", ["Collect invoices", "Reconcile GSTR-2A", "Prepare GSTR-1", "File GSTR-3B", "Download acknowledgement"]),
            ("ITR Filing Template", ["Collect Form 16", "Verify 26AS", "Compute income", "File ITR", "Download ITR-V"]),
            ("Audit Template",      ["Obtain trial balance", "Verify ledgers", "Draft audit report", "Partner review", "Issue signed report"]),
        ],
        IndustryType.LAW: [
            ("Legal Due Diligence", ["Collect documents", "Review contracts", "Check encumbrances", "Draft report", "Client presentation"]),
            ("Court Filing Template", ["Draft petition", "Attach annexures", "File in court", "Obtain case number", "Update client"]),
        ],
        IndustryType.IT: [
            ("Sprint Kickoff",      ["Backlog grooming", "Sprint planning", "Assign tickets", "Set up board", "Kick-off call"]),
            ("Deployment Checklist", ["Code review", "Run tests", "Build artifact", "Deploy to staging", "Smoke test", "Deploy to prod"]),
        ],
        IndustryType.CS: [
            ("Annual Return Template", ["Collect financials", "Prepare MGT-7", "Prepare AOC-4", "Board approval", "File with MCA", "Download SRN"]),
            ("Board Meeting Template", ["Issue notice", "Prepare agenda", "Conduct meeting", "Draft minutes", "Circulate minutes", "File resolutions"]),
        ],
        IndustryType.CONSULTING: [
            ("Project Kickoff Template", ["Scope definition", "Stakeholder meeting", "Resource allocation", "Timeline setup", "Kick-off presentation"]),
            ("Milestone Delivery",       ["Deliverable preparation", "Internal review", "Client presentation", "Feedback incorporation", "Sign-off"]),
        ],
        IndustryType.HR: [
            ("Recruitment Template", ["Job posting", "Resume screening", "Shortlisting", "Interview scheduling", "Offer letter", "Onboarding"]),
            ("Placement Template",   ["Candidate sourcing", "Client briefing", "Candidate presentation", "Interview coordination", "Placement invoice"]),
        ],
        IndustryType.MARKETING: [
            ("Campaign Launch Template", ["Brief creation", "Content planning", "Asset creation", "Review & approval", "Campaign launch", "Performance tracking"]),
            ("Monthly Report Template",  ["Data collection", "Analytics review", "Insights preparation", "Report drafting", "Client presentation"]),
        ],
    }
    count = 0
    for t in tenants:
        admin = users_map[t.id]["admin"]
        for name, items in TEMPLATES.get(t.industry, []):
            checklist = [{"title": item, "sort_order": i} for i, item in enumerate(items)]
            db.add(TaskTemplate(
                tenant_id=t.id,
                name=name,
                description=fake.sentence(),
                estimated_hours=random.choice([4, 8, 16, 24]),
                checklist=checklist,
                tags=",".join(random.sample(["compliance", "billable", "internal", "client-facing"], k=2)),
                created_by=admin.id,
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} task templates")


# -- Todos ---------------------------------------------------------------------

def seed_todos(db: Session, tenants: list, users_map: dict, tasks_map: dict) -> None:
    TODO_TITLES = [
        "Review client documents", "Follow up with client", "Prepare meeting agenda",
        "Update task status", "Send invoice reminder", "Check compliance deadline",
        "Reconcile accounts", "Schedule team meeting", "Review draft report",
        "Submit timesheet", "Respond to client query", "Update project tracker",
    ]
    count = 0
    for t in tenants:
        employees = users_map[t.id]["employees"]
        tasks     = tasks_map[t.id]
        for emp in employees:
            for _ in range(random.randint(3, 5)):
                linked_task = random.choice(tasks) if random.random() > 0.5 else None
                db.add(Todo(
                    tenant_id=t.id,
                    assigned_to=emp.id,
                    created_by=emp.id,
                    title=random.choice(TODO_TITLES),
                    description=fake.sentence() if random.random() > 0.5 else None,
                    is_completed=random.random() < 0.4,
                    due_date=future(14) if random.random() > 0.3 else None,
                    priority=random.choice(list(TaskPriority)),
                    task_id=linked_task.id if linked_task else None,
                    repeat_rule=random.choice([TodoRepeat.NONE, TodoRepeat.DAILY,
                                               TodoRepeat.WEEKLY, TodoRepeat.MONTHLY]),
                ))
                count += 1
    db.flush()
    print(f"  [+] {count} todos")


# -- Checklist Items -----------------------------------------------------------

def seed_checklist_items(db: Session, tenants: list, tasks_map: dict) -> None:
    count = 0
    for t in tenants:
        for task in tasks_map[t.id][:10]:
            for i in range(random.randint(2, 4)):
                db.add(ChecklistItem(
                    tenant_id=t.id, task_id=task.id,
                    title=fake.sentence(nb_words=5),
                    is_completed=random.choice([True, False]),
                    sort_order=i,
                ))
                count += 1
    db.flush()
    print(f"  [+] {count} checklist items")


# -- Contacts ------------------------------------------------------------------

def seed_contacts(db: Session, tenants: list, clients_map: dict) -> None:
    count = 0
    for t in tenants:
        for cl in clients_map[t.id]:
            for i in range(random.randint(1, 3)):
                db.add(Contact(
                    tenant_id=t.id, client_id=cl.id,
                    full_name=fake.name(),
                    designation=random.choice(["Director", "CFO", "Manager", "Partner", "CEO"]),
                    email=fake.unique.email(),
                    phone=fake_phone(),
                    is_primary=(i == 0),
                    department=random.choice(["Finance", "Legal", "Operations", "Management"]),
                ))
                count += 1
    db.flush()
    print(f"  [+] {count} contacts")


# -- Relationship History ------------------------------------------------------

def seed_relationship_history(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    count = 0
    EVENT_TYPES = ["meeting", "call", "email", "proposal", "site_visit", "review"]
    for t in tenants:
        employees = users_map[t.id]["employees"]
        for cl in random.sample(clients_map[t.id], min(8, len(clients_map[t.id]))):
            for _ in range(random.randint(1, 3)):
                db.add(ClientRelationshipHistory(
                    tenant_id=t.id, client_id=cl.id,
                    event_type=random.choice(EVENT_TYPES),
                    summary=fake.paragraph(nb_sentences=2),
                    recorded_by=random.choice(employees).id,
                    event_date=(utcnow() - timedelta(days=random.randint(1, 90))).date().isoformat(),
                ))
                count += 1
    db.flush()
    print(f"  [+] {count} relationship history entries")


# -- Contracts -----------------------------------------------------------------

def seed_contracts(db: Session, tenants: list, clients_map: dict, users_map: dict) -> dict:
    contracts_map = {}
    for t in tenants:
        contracts_map[t.id] = []
        clients = clients_map[t.id]
        for cl in random.sample(clients, min(5, len(clients))):
            c = Contract(
                tenant_id=t.id,
                client_id=cl.id,
                title=f"Retainer Agreement - {cl.display_name}",
                contract_type=random.choice(list(ContractType)),
                status=random.choice([ContractStatus.ACTIVE, ContractStatus.DRAFT]),
                start_date=past(180),
                end_date=future(180),
                value=Decimal(str(random.randint(10000, 500000))),
                auto_renew=random.choice([True, False]),
                billing_frequency=None,
                notes=fake.sentence(),
            )
            db.add(c)
            contracts_map[t.id].append(c)
    db.flush()
    print(f"  [+] {sum(len(v) for v in contracts_map.values())} contracts")
    return contracts_map


# -- Invoices ------------------------------------------------------------------

def seed_invoices(db: Session, tenants: list, clients_map: dict, tasks_map: dict) -> dict:
    invoices_map = {}
    for t in tenants:
        invoices_map[t.id] = []
        clients  = clients_map[t.id]
        tasks    = tasks_map[t.id]
        services = SERVICES.get(t.industry, SERVICES[IndustryType.IT])
        for inv_idx in range(12):
            cl     = random.choice(clients)
            status = pick_invoice_status()
            issue  = past(120)
            due    = issue + timedelta(days=random.choice([15, 30, 45]))
            subtotal = Decimal("0")
            tax_total = Decimal("0")
            line_items_data = []
            for _ in range(random.randint(1, 4)):
                qty        = Decimal(str(random.choice([1, 2, 3, 5, 10])))
                unit_price = Decimal(str(random.randint(2000, 50000)))
                tax_rate   = Decimal(str(random.choice([0, 5, 12, 18])))
                amount     = qty * unit_price
                tax_amt    = (amount * tax_rate / 100).quantize(Decimal("0.01"))
                subtotal  += amount
                tax_total += tax_amt
                line_items_data.append(dict(
                    description=random.choice(services), quantity=qty,
                    unit_price=unit_price, tax_rate=tax_rate, amount=amount,
                    task_id=random.choice(tasks).id if random.random() > 0.5 else None,
                ))
            total_amount = subtotal + tax_total
            paid_amount  = Decimal("0")
            paid_date    = None
            if status == InvoiceStatus.PAID:
                paid_amount = total_amount
                paid_date   = issue + timedelta(days=random.randint(1, 20))
            elif status == InvoiceStatus.PARTIALLY_PAID:
                paid_amount = (total_amount * Decimal(str(round(random.uniform(0.2, 0.8), 2)))).quantize(Decimal("0.01"))
            invoice = Invoice(
                tenant_id=t.id,
                invoice_number=f"INV-{t.slug.upper()[:3]}-{str(inv_idx+1).zfill(5)}",
                client_id=cl.id, status=status, subtotal=subtotal,
                tax_amount=tax_total, discount_amount=Decimal("0"),
                total_amount=total_amount, paid_amount=paid_amount,
                currency="INR", issue_date=issue, due_date=due, paid_date=paid_date,
                notes=fake.sentence() if random.random() > 0.6 else None,
                terms="Payment due within 30 days of invoice date.",
            )
            db.add(invoice); db.flush()
            for li in line_items_data:
                db.add(InvoiceLineItem(invoice_id=invoice.id, **li))
            invoices_map[t.id].append(invoice)
    db.flush()
    print(f"  [+] {12 * len(tenants)} invoices with line items (12 per tenant)")
    return invoices_map


# -- Proforma Invoices ---------------------------------------------------------

def seed_proformas(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    count = 0
    for t in tenants:
        admin = users_map[t.id]["admin"]
        for i in range(3):
            cl = random.choice(clients_map[t.id])
            subtotal = Decimal(str(random.randint(5000, 100000)))
            tax_amt  = (subtotal * Decimal("0.18")).quantize(Decimal("0.01"))
            db.add(Proforma(
                tenant_id=t.id,
                proforma_number=f"PRO-{t.slug.upper()[:3]}-{str(i+1).zfill(5)}",
                client_id=cl.id,
                status=random.choice(list(ProformaStatus)),
                subtotal=subtotal,
                tax_amount=tax_amt,
                total_amount=subtotal + tax_amt,
                issue_date=past(30),
                valid_until=future(30),
                notes=fake.sentence(),
                created_by=admin.id,
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} proforma invoices")


# -- Payments ------------------------------------------------------------------

def seed_payments(db: Session, tenants: list, invoices_map: dict) -> None:
    METHODS = ["upi", "card", "netbanking", "cheque"]
    count = 0
    for t in tenants:
        for invoice in invoices_map[t.id]:
            if invoice.status in (InvoiceStatus.PAID, InvoiceStatus.PARTIALLY_PAID):
                db.add(Payment(
                    tenant_id=t.id,
                    invoice_id=invoice.id,
                    client_id=invoice.client_id,
                    amount=invoice.paid_amount,
                    currency=invoice.currency,
                    status=PaymentStatus.SUCCESS,
                    gateway="razorpay",
                    gateway_order_id=f"order_{uuid.uuid4().hex[:16]}",
                    gateway_payment_id=f"pay_{uuid.uuid4().hex[:16]}",
                    payment_method=random.choice(METHODS),
                    paid_at=invoice.paid_date or past(30),
                ))
                count += 1
            elif invoice.status in (InvoiceStatus.SENT, InvoiceStatus.OVERDUE):
                if random.random() > 0.5:
                    db.add(Payment(
                        tenant_id=t.id,
                        invoice_id=invoice.id,
                        client_id=invoice.client_id,
                        amount=invoice.total_amount,
                        currency=invoice.currency,
                        status=PaymentStatus.PENDING,
                        gateway="razorpay",
                        gateway_order_id=f"order_{uuid.uuid4().hex[:16]}",
                        payment_method=None,
                    ))
                    count += 1
    db.flush()
    print(f"  [+] {count} payment records")


# -- Credit Notes --------------------------------------------------------------

def seed_credit_notes(db: Session, tenants: list, clients_map: dict, invoices_map: dict) -> None:
    count = 0
    for t in tenants:
        paid_invoices = [inv for inv in invoices_map[t.id] if inv.status == InvoiceStatus.PAID]
        for i in range(min(3, len(paid_invoices))):
            inv = paid_invoices[i]
            db.add(CreditNote(
                tenant_id=t.id,
                credit_note_number=f"CN-{t.slug.upper()[:3]}-{str(i+1).zfill(5)}",
                invoice_id=inv.id,
                client_id=inv.client_id,
                amount=(inv.total_amount * Decimal("0.1")).quantize(Decimal("0.01")),
                reason=random.choice(["Service adjustment", "Billing error correction",
                                      "Discount applied", "Partial refund"]),
                issue_date=past(30),
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} credit notes")


# -- Expenses ------------------------------------------------------------------

def seed_expenses(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    count = 0
    for t in tenants:
        employees = users_map[t.id]["employees"]
        clients   = clients_map[t.id]
        for _ in range(10):
            db.add(Expense(
                tenant_id=t.id,
                title=fake.bs().capitalize(),
                category=random.choice(list(ExpenseCategory)),
                amount=Decimal(str(random.randint(500, 20000))),
                expense_date=past(60),
                client_id=random.choice(clients).id if random.random() > 0.4 else None,
                incurred_by=random.choice(employees).id,
                is_billable=random.choice([True, False]),
                is_reimbursed=random.choice([True, False]),
                notes=fake.sentence() if random.random() > 0.5 else None,
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} expenses")


# -- Milestones (IT tenant) ----------------------------------------------------

def seed_milestones(db: Session, tenants: list, contracts_map: dict, clients_map: dict,
                    invoices_map: dict, users_map: dict) -> None:
    it_tenant = next((t for t in tenants if t.id == TENANT_IT_ID), None)
    if not it_tenant:
        return
    admin = users_map[it_tenant.id]["admin"]
    contracts = contracts_map.get(it_tenant.id, [])
    invoices  = invoices_map.get(it_tenant.id, [])
    count = 0
    phases = ["Phase 1 - Discovery", "Phase 2 - Design", "Phase 3 - Development",
              "Phase 4 - Testing", "Phase 5 - Deployment"]
    for contract in contracts[:3]:
        for i, phase in enumerate(phases[:3]):
            status = random.choice(list(MilestoneStatus))
            inv_id = random.choice(invoices).id if status == MilestoneStatus.INVOICED and invoices else None
            db.add(Milestone(
                tenant_id=it_tenant.id,
                contract_id=contract.id,
                client_id=contract.client_id,
                title=phase,
                description=fake.sentence(),
                amount=Decimal(str(random.randint(50000, 200000))),
                due_date=future(30 * (i + 1)),
                status=status,
                invoice_id=inv_id,
                created_by=admin.id,
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} milestones (IT tenant)")


# -- Time Entries --------------------------------------------------------------

def seed_time_entries(db: Session, tenants: list, users_map: dict, tasks_map: dict) -> None:
    count = 0
    for t in tenants:
        employees = users_map[t.id]["employees"]
        tasks     = tasks_map[t.id]
        for emp in employees:
            for _ in range(random.randint(8, 15)):
                started  = past(30)
                duration = random.randint(30, 480)
                ended    = started + timedelta(minutes=duration)
                task     = random.choice(tasks)
                db.add(TimeEntry(
                    tenant_id=t.id,
                    user_id=emp.id,
                    task_id=task.id,
                    client_id=task.client_id,
                    description=fake.sentence(),
                    started_at=started,
                    ended_at=ended,
                    duration_minutes=duration,
                    is_billable=random.random() > 0.3,
                    hourly_rate=Decimal(str(random.choice([500, 750, 1000, 1500, 2000]))),
                    timer_status=TimerStatus.STOPPED,
                    approval_status=random.choice(list(ApprovalStatus)),
                ))
                count += 1
    db.flush()
    print(f"  [+] {count} time entries")


# -- Attendance ----------------------------------------------------------------

def seed_attendance(db: Session, tenants: list, users_map: dict) -> None:
    count = 0
    WORK_MODES  = ["office", "wfh", "field"]
    LEAVE_TYPES = ["casual", "sick", "pl"]
    for t in tenants:
        employees = users_map[t.id]["employees"]
        for emp in employees:
            for day_offset in range(30):
                day = utcnow() - timedelta(days=day_offset)
                if day.weekday() >= 5:
                    continue
                date_str = day.strftime("%Y-%m-%d")
                if random.random() < 0.05:
                    db.add(AttendanceRecord(
                        tenant_id=t.id, user_id=emp.id, date=date_str,
                        is_leave=True, leave_type=random.choice(LEAVE_TYPES),
                        leave_approved=random.choice([True, False, None]),
                    ))
                else:
                    clock_in  = day.replace(hour=9, minute=random.randint(0, 30), second=0, microsecond=0)
                    clock_out = clock_in + timedelta(hours=random.uniform(7.5, 10))
                    total_h   = round((clock_out - clock_in).total_seconds() / 3600, 2)
                    db.add(AttendanceRecord(
                        tenant_id=t.id, user_id=emp.id, date=date_str,
                        clock_in=clock_in, clock_out=clock_out,
                        work_mode=random.choice(WORK_MODES),
                        total_hours=Decimal(str(total_h)),
                        overtime_hours=Decimal(str(round(max(0, total_h - 8), 2))),
                    ))
                count += 1
    db.flush()
    print(f"  [+] {count} attendance records (30 working days per employee)")


# -- Compliance Calendar -------------------------------------------------------

def seed_compliance(db: Session, tenants: list, clients_map: dict) -> None:
    CA_FILINGS = [
        ("GST Return GSTR-1", "GSTR-1", ComplianceFrequency.MONTHLY),
        ("GST Return GSTR-3B", "GSTR-3B", ComplianceFrequency.MONTHLY),
        ("TDS Return 26Q", "26Q", ComplianceFrequency.QUARTERLY),
        ("Advance Tax Challan 280", "Challan 280", ComplianceFrequency.QUARTERLY),
        ("ITR Filing ITR-3", "ITR-3", ComplianceFrequency.ANNUALLY),
        ("ROC Annual Return MGT-7", "MGT-7", ComplianceFrequency.ANNUALLY),
        ("Balance Sheet AOC-4", "AOC-4", ComplianceFrequency.ANNUALLY),
        ("Form 26AS Reconciliation", "26AS", ComplianceFrequency.QUARTERLY),
        ("GST Annual Return GSTR-9", "GSTR-9", ComplianceFrequency.ANNUALLY),
    ]
    LAW_FILINGS = [
        ("Bar Council Renewal", "BC-Form", ComplianceFrequency.ANNUALLY),
        ("Professional Tax", "PT-Return", ComplianceFrequency.ANNUALLY),
        ("Income Tax Return ITR-4", "ITR-4", ComplianceFrequency.ANNUALLY),
        ("GST Return GSTR-3B", "GSTR-3B", ComplianceFrequency.MONTHLY),
    ]
    IT_FILINGS = [
        ("TDS Return 26Q", "26Q", ComplianceFrequency.QUARTERLY),
        ("Advance Tax", "Challan 280", ComplianceFrequency.QUARTERLY),
        ("GST Return GSTR-1", "GSTR-1", ComplianceFrequency.MONTHLY),
        ("GST Return GSTR-3B", "GSTR-3B", ComplianceFrequency.MONTHLY),
        ("Income Tax Return ITR-6", "ITR-6", ComplianceFrequency.ANNUALLY),
        ("ROC Annual Return MGT-7", "MGT-7", ComplianceFrequency.ANNUALLY),
        ("PF/ESI Return ECR", "ECR", ComplianceFrequency.MONTHLY),
    ]
    CS_FILINGS = [
        ("Annual Return MGT-7", "MGT-7", ComplianceFrequency.ANNUALLY),
        ("Financial Statements AOC-4", "AOC-4", ComplianceFrequency.ANNUALLY),
        ("Director KYC DIR-3", "DIR-3 KYC", ComplianceFrequency.ANNUALLY),
        ("Auditor Appointment ADT-1", "ADT-1", ComplianceFrequency.ANNUALLY),
        ("Board Meeting Q1", "BM", ComplianceFrequency.QUARTERLY),
        ("Board Meeting Q2", "BM", ComplianceFrequency.QUARTERLY),
        ("AGM Annual", "AGM", ComplianceFrequency.ANNUALLY),
        ("Beneficial Ownership BEN-2", "BEN-2", ComplianceFrequency.ANNUALLY),
    ]
    CONSULTING_FILINGS = [
        ("GST Return GSTR-3B", "GSTR-3B", ComplianceFrequency.MONTHLY),
        ("TDS Return 26Q", "26Q", ComplianceFrequency.QUARTERLY),
        ("Income Tax Return ITR-6", "ITR-6", ComplianceFrequency.ANNUALLY),
        ("Professional Tax", "PT-Return", ComplianceFrequency.ANNUALLY),
    ]
    HR_FILINGS = [
        ("PF/ESI Monthly Return", "ECR", ComplianceFrequency.MONTHLY),
        ("TDS Return 26Q", "26Q", ComplianceFrequency.QUARTERLY),
        ("GST Return GSTR-3B", "GSTR-3B", ComplianceFrequency.MONTHLY),
        ("Income Tax Return ITR-6", "ITR-6", ComplianceFrequency.ANNUALLY),
        ("Labour Welfare Fund", "LWF", ComplianceFrequency.ANNUALLY),
    ]
    MARKETING_FILINGS = [
        ("GST Return GSTR-1", "GSTR-1", ComplianceFrequency.MONTHLY),
        ("GST Return GSTR-3B", "GSTR-3B", ComplianceFrequency.MONTHLY),
        ("TDS Return 26Q", "26Q", ComplianceFrequency.QUARTERLY),
        ("Income Tax Return ITR-6", "ITR-6", ComplianceFrequency.ANNUALLY),
        ("Professional Tax", "PT-Return", ComplianceFrequency.ANNUALLY),
    ]
    STATUSES = [
        ComplianceStatus.UPCOMING, ComplianceStatus.UPCOMING,
        ComplianceStatus.DUE_TODAY, ComplianceStatus.OVERDUE,
        ComplianceStatus.COMPLETED,
    ]
    INDUSTRY_FILINGS_MAP = {
        IndustryType.CA:          (CA_FILINGS,          "ca"),
        IndustryType.LAW:         (LAW_FILINGS,         "law"),
        IndustryType.IT:          (IT_FILINGS,          "it"),
        IndustryType.CS:          (CS_FILINGS,          "cs"),
        IndustryType.CONSULTING:  (CONSULTING_FILINGS,  "consulting"),
        IndustryType.HR:          (HR_FILINGS,          "hr"),
        IndustryType.MARKETING:   (MARKETING_FILINGS,   "marketing"),
    }
    count = 0
    for t in tenants:
        filings, industry_str = INDUSTRY_FILINGS_MAP.get(t.industry, (IT_FILINGS, "it"))
        clients = clients_map.get(t.id, [])[:8]
        for client in clients:
            for title, form_type, frequency in random.sample(filings, min(len(filings), 4)):
                due_offset = random.randint(-30, 90)
                db.add(ComplianceCalendar(
                    id=uuid.uuid4(),
                    tenant_id=t.id,
                    client_id=client.id,
                    title=f"{title} - {client.display_name[:20]}",
                    form_type=form_type,
                    frequency=frequency,
                    industry=industry_str,
                    due_date=utcnow() + timedelta(days=due_offset),
                    status=random.choice(STATUSES),
                    auto_task_generated=random.choice([True, False]),
                ))
                count += 1
    db.flush()
    print(f"  [+] {count} compliance calendar entries")


# -- Performance Reviews -------------------------------------------------------

def seed_performance_reviews(db: Session, tenants: list, users_map: dict) -> None:
    count = 0
    PERIODS = ["Q1-2025", "Q2-2025", "Q3-2025", "Q4-2024"]
    for t in tenants:
        employees = users_map[t.id]["employees"]
        admin     = users_map[t.id]["admin"]
        for emp in employees:
            db.add(PerformanceReview(
                tenant_id=t.id, user_id=emp.id, reviewer_id=admin.id,
                review_period=random.choice(PERIODS),
                rating=str(round(random.uniform(2.5, 5.0), 1)),
                goals=fake.paragraph(nb_sentences=2),
                achievements=fake.paragraph(nb_sentences=2),
                areas_of_improvement=fake.sentence(),
                comments=fake.sentence(),
                review_date=past(90),
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} performance reviews")


# -- Communication Logs --------------------------------------------------------

def seed_communication_logs(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    count = 0
    SUBJECTS = ["Invoice reminder", "Task update", "Meeting confirmation",
                "Document request", "Compliance deadline alert"]
    for t in tenants:
        employees = users_map[t.id]["employees"]
        clients   = clients_map[t.id]
        for _ in range(5):
            cl  = random.choice(clients)
            emp = random.choice(employees)
            db.add(CommunicationLog(
                tenant_id=t.id,
                channel=random.choice(list(ChannelType)),
                status=random.choice([MessageStatus.SENT, MessageStatus.DELIVERED, MessageStatus.READ]),
                recipient_client_id=cl.id,
                recipient_address=cl.email or fake.email(),
                subject=random.choice(SUBJECTS),
                body=fake.paragraph(nb_sentences=3),
                sent_by=emp.id,
                sent_at=past(30),
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} communication logs")


# -- Notifications -------------------------------------------------------------

def seed_notifications(db: Session, tenants: list, users_map: dict) -> None:
    NOTIF_TYPES = ["task_due", "invoice_overdue", "meeting_scheduled",
                   "payment_received", "compliance_reminder"]
    TITLES = ["Task assigned to you", "Invoice overdue", "Meeting scheduled",
              "Payment received", "Compliance deadline approaching"]
    count = 0
    for t in tenants:
        all_users = ([users_map[t.id]["admin"], users_map[t.id]["manager"]]
                     + users_map[t.id]["employees"])
        for user in all_users:
            for _ in range(3):
                idx = random.randint(0, len(TITLES) - 1)
                db.add(Notification(
                    tenant_id=t.id,
                    user_id=user.id,
                    title=TITLES[idx],
                    body=fake.sentence(),
                    notification_type=NOTIF_TYPES[idx],
                    is_read=random.random() > 0.5,
                ))
                count += 1
    db.flush()
    print(f"  [+] {count} notifications")


# -- Chat Messages -------------------------------------------------------------

def seed_chat_messages(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    count = 0
    for t in tenants:
        employees = users_map[t.id]["employees"]
        clients   = clients_map[t.id]
        # 3 conversations, ~3-4 messages each
        for _ in range(3):
            cl  = random.choice(clients)
            emp = random.choice(employees)
            for j in range(random.randint(3, 4)):
                sender_type = "admin" if j % 2 == 0 else "client"
                sender_id   = emp.id if sender_type == "admin" else (cl.portal_user_id or emp.id)
                db.add(ChatMessage(
                    tenant_id=t.id,
                    client_id=cl.id,
                    sender_type=sender_type,
                    sender_id=sender_id,
                    message=fake.sentence(),
                    is_read=random.random() > 0.4,
                ))
                count += 1

    # Seed demo chat messages for the primary portal demo client (client@sharma-ca.com)
    ca_tenant_clients = clients_map.get(TENANT_CA_ID, [])
    demo_client = next((c for c in ca_tenant_clients if str(c.id) == str(PORTAL_CLIENT_ID)), None)
    if demo_client:
        ca_employees = users_map[TENANT_CA_ID]["employees"]
        admin = users_map[TENANT_CA_ID]["admin"]
        demo_convo = [
            ("admin",  admin.id,          "Hello! Welcome to your client portal. How can I help you today?"),
            ("client", demo_client.portal_user_id or admin.id, "Hi! I wanted to check on the status of my GST return filing."),
            ("admin",  admin.id,          "Your GSTR-3B for March 2026 has been filed successfully. Acknowledgement number: ARN-123456789."),
            ("client", demo_client.portal_user_id or admin.id, "Great, thank you! When will the next filing be due?"),
            ("admin",  admin.id,          "The next GSTR-1 is due on April 11th and GSTR-3B on April 20th. We'll send you a reminder 7 days before."),
            ("client", demo_client.portal_user_id or admin.id, "Perfect. Also, I have a pending invoice — can you share the payment link?"),
            ("admin",  admin.id,          "Sure! I'll generate the payment link and send it to your email shortly. You can also pay directly from the Invoices section in this portal."),
        ]
        for sender_type, sender_id, message in demo_convo:
            db.add(ChatMessage(
                tenant_id=TENANT_CA_ID,
                client_id=demo_client.id,
                sender_type=sender_type,
                sender_id=sender_id,
                message=message,
                is_read=True,
            ))
            count += 1

    db.flush()
    print(f"  [+] {count} chat messages")


# -- Credential Vault ----------------------------------------------------------

def seed_credential_vault(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    CREDS = {
        IndustryType.CA:  [
            ("GST Portal Login", "https://www.gst.gov.in"),
            ("MCA21 Account", "https://www.mca.gov.in"),
            ("Income Tax Portal", "https://www.incometax.gov.in"),
            ("TRACES Portal", "https://www.tdscpc.gov.in"),
            ("EPFO Portal", "https://www.epfindia.gov.in"),
        ],
        IndustryType.LAW: [
            ("eCourts Portal", "https://ecourts.gov.in"),
            ("Bar Council Portal", "https://www.barcouncilofindia.org"),
            ("MCA Portal", "https://www.mca.gov.in"),
            ("GST Portal", "https://www.gst.gov.in"),
            ("Income Tax Portal", "https://www.incometax.gov.in"),
        ],
        IndustryType.IT: [
            ("AWS Console", "https://console.aws.amazon.com"),
            ("GitHub Enterprise", "https://github.com"),
            ("Jira Board", "https://jira.atlassian.com"),
            ("Datadog", "https://app.datadoghq.com"),
            ("Cloudflare", "https://dash.cloudflare.com"),
        ],
    }
    count = 0
    for t in tenants:
        employees = users_map[t.id]["employees"]
        clients   = clients_map[t.id]
        creds     = CREDS.get(t.industry, CREDS[IndustryType.IT])
        for i, (label, url) in enumerate(creds):
            db.add(CredentialVault(
                tenant_id=t.id,
                client_id=random.choice(clients).id,
                label=label,
                portal_url=url,
                username=fake.user_name(),
                encrypted_password="ENCRYPTED_PLACEHOLDER",
                notes=fake.sentence() if random.random() > 0.5 else None,
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} credential vault entries")


# -- Documents -----------------------------------------------------------------

def seed_documents(db: Session, tenants: list, clients_map: dict, users_map: dict) -> dict:
    DOC_NAMES = {
        IndustryType.CA:  ["Balance Sheet FY2024.pdf", "ITR Acknowledgement.pdf",
                           "GST Return GSTR-1.pdf", "Audit Report FY2024.pdf", "Form 26AS.pdf"],
        IndustryType.LAW: ["Retainer Agreement.pdf", "Court Order.pdf",
                           "Legal Notice.pdf", "Affidavit.pdf", "Power of Attorney.pdf"],
        IndustryType.IT:  ["SRS Document.pdf", "API Documentation.pdf",
                           "Deployment Guide.pdf", "Security Audit Report.pdf", "SLA Agreement.pdf"],
    }
    docs_map = {}
    for t in tenants:
        docs_map[t.id] = []
        employees = users_map[t.id]["employees"]
        clients   = clients_map[t.id]
        names     = DOC_NAMES.get(t.industry, DOC_NAMES[IndustryType.IT])
        for name in names:
            cl = random.choice(clients)
            doc = Document(
                tenant_id=t.id,
                client_id=cl.id,
                uploaded_by=random.choice(employees).id,
                name=name,
                original_filename=name,
                file_path=f"documents/{t.id}/{cl.id}/{name.replace(' ', '_')}",
                file_size=random.randint(50000, 5000000),
                mime_type="application/pdf",
                tags=",".join(random.sample(["important", "signed", "draft", "final"], k=2)),
                is_client_visible=random.choice([True, False]),
            )
            db.add(doc)
            docs_map[t.id].append(doc)
    db.flush()
    print(f"  [+] {sum(len(v) for v in docs_map.values())} documents")
    return docs_map


# -- Document In/Out Register --------------------------------------------------

def seed_document_inout(db: Session, tenants: list, clients_map: dict, users_map: dict, docs_map: dict) -> None:
    count = 0
    for t in tenants:
        employees = users_map[t.id]["employees"]
        clients   = clients_map[t.id]
        docs      = docs_map.get(t.id, [])
        if not docs:
            continue
        for _ in range(5):
            cl  = random.choice(clients)
            doc = random.choice(docs)
            db.add(DocumentInOutRegister(
                tenant_id=t.id,
                document_id=doc.id,
                client_id=cl.id,
                action=random.choice(["in", "out"]),
                party_name=fake.company(),
                purpose=fake.sentence(nb_words=6),
                handled_by=random.choice(employees).id,
                action_date=past(30),
                remarks=fake.sentence() if random.random() > 0.5 else None,
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} document in/out register entries")


# -- ITR Filings (CA tenant only) ---------------------------------------------

def seed_itr_filings(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    ca_tenant = next((t for t in tenants if t.id == TENANT_CA_ID), None)
    if not ca_tenant:
        return
    employees = users_map[ca_tenant.id]["employees"]
    clients   = clients_map[ca_tenant.id]
    count = 0
    for i in range(5):
        cl = random.choice(clients)
        db.add(ITRFiling(
            tenant_id=ca_tenant.id,
            client_id=cl.id,
            pan=cl.pan or fake_pan(),
            assessment_year=random.choice(["2024-25", "2023-24", "2022-23"]),
            itr_form=random.choice(["ITR-1", "ITR-3", "ITR-4"]),
            filing_status=random.choice(["filed", "pending", "revised"]),
            filed_at=past(90) if random.random() > 0.3 else None,
            acknowledgement_number=f"ACK{random.randint(100000000000, 999999999999)}",
            refund_amount=Decimal(str(random.randint(0, 50000))),
            tax_payable=Decimal(str(random.randint(0, 100000))),
            notes=fake.sentence() if random.random() > 0.5 else None,
        ))
        count += 1
    db.flush()
    print(f"  [+] {count} ITR filings (CA tenant)")


# -- Plans & Subscriptions -----------------------------------------------------

def seed_plans(db: Session) -> dict:
    plans_data = [
        dict(
            id=PLAN_FREE_ID, name="Free", slug="free",
            price_monthly=Decimal("0"), price_yearly=Decimal("0"),
            max_clients=10, max_users=5, trial_days=14,
            is_recommended=False, sort_order=0,
            features=["Up to 10 clients", "Up to 5 users", "Basic task management",
                      "Invoice generation", "Document storage (1 GB)", "Email support"],
        ),
        dict(
            id=PLAN_PRO_ID, name="Professional", slug="professional",
            price_monthly=Decimal("2999"), price_yearly=Decimal("28790"),
            max_clients=100, max_users=25, trial_days=14,
            is_recommended=True, sort_order=1,
            features=["Up to 100 clients", "Up to 25 users", "Advanced task & compliance",
                      "Recurring invoices", "Razorpay payment integration", "Client portal",
                      "Document storage (50 GB)", "GST & TDS filing tools",
                      "Priority email support", "API access"],
        ),
        dict(
            id=PLAN_ENT_ID, name="Enterprise", slug="enterprise",
            price_monthly=Decimal("7999"), price_yearly=Decimal("76790"),
            max_clients=9999, max_users=100, trial_days=14,
            is_recommended=False, sort_order=2,
            features=["Unlimited clients", "Up to 100 users", "All Professional features",
                      "White-label branding", "Custom integrations", "Dedicated account manager",
                      "Document storage (500 GB)", "SLA-backed support",
                      "Advanced analytics & reports", "SSO / SAML login"],
        ),
    ]
    plans_map = {}
    for pd in plans_data:
        p = Plan(**pd)
        db.merge(p)
        plans_map[pd["slug"]] = p
    db.flush()
    print(f"  [+] 3 plans (Free / Professional / Enterprise)")
    return plans_map


def seed_subscriptions(db: Session, tenants: list, plans_map: dict) -> None:
    mapping = {
        TENANT_CA_ID:  plans_map["professional"],
        TENANT_LAW_ID: plans_map["enterprise"],
        TENANT_IT_ID:  plans_map["professional"],
    }
    now = utcnow()
    count = 0
    for t in tenants:
        plan = mapping.get(t.id, plans_map["free"])
        db.add(TenantSubscription(
            tenant_id=t.id,
            plan_id=plan.id,
            status=SubscriptionStatus.ACTIVE,
            billing_cycle=BillingCycle.MONTHLY,
            start_date=now - timedelta(days=15),
            end_date=now + timedelta(days=15),
        ))
        count += 1
    db.flush()
    print(f"  [+] {count} tenant subscriptions")


# -- Tenant Integrations -------------------------------------------------------

def seed_integrations(db: Session, tenants: list) -> None:
    INTEGRATIONS = {
        IndustryType.CA:  [("razorpay", "payments"), ("gst_portal", "compliance"), ("tally", "accounting")],
        IndustryType.LAW: [("razorpay", "payments"), ("google_calendar", "calendar"), ("slack", "communication")],
        IndustryType.IT:  [("razorpay", "payments"), ("slack", "communication"), ("google_calendar", "calendar")],
    }
    count = 0
    for t in tenants:
        for name, category in INTEGRATIONS.get(t.industry, []):
            db.add(TenantIntegration(
                tenant_id=t.id,
                name=name,
                category=category,
                is_connected=True,
                extra_config="{}",
                last_synced_at=past(7).isoformat(),
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} tenant integrations")


# -- Audit Logs ----------------------------------------------------------------

def seed_audit_logs(db: Session, tenants: list, users_map: dict) -> None:
    ACTIONS = ["CREATE_CLIENT", "UPDATE_INVOICE", "LOGIN", "CREATE_TASK",
               "APPROVE_TIMESHEET", "SEND_INVOICE", "UPDATE_CONTRACT", "DELETE_DOCUMENT",
               "CREATE_USER", "UPDATE_SETTINGS"]
    RESOURCES = ["client", "invoice", "task", "user", "contract", "document", "timesheet"]
    count = 0
    for t in tenants:
        all_users = [users_map[t.id]["admin"]] + users_map[t.id]["employees"][:5]
        for _ in range(10):
            user = random.choice(all_users)
            db.add(AuditLog(
                tenant_id=t.id,
                user_id=user.id,
                action=random.choice(ACTIONS),
                resource_type=random.choice(RESOURCES),
                resource_id=str(uuid.uuid4()),
                ip_address=f"{random.randint(1,255)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}",
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} audit logs")


# -- Security Logs -------------------------------------------------------------

def seed_security_logs(db: Session, tenants: list, users_map: dict) -> None:
    ACTIONS = ["login", "logout", "password_change", "login_failed", "2fa_enabled"]
    count = 0
    for t in tenants:
        all_users = [users_map[t.id]["admin"], users_map[t.id]["manager"]] + users_map[t.id]["employees"][:3]
        for user in all_users:
            for _ in range(random.randint(1, 2)):
                db.add(SecurityLog(
                    user_id=user.id,
                    action=random.choice(ACTIONS),
                    ip_address=f"{random.randint(1,255)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(1,254)}",
                    user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                    status="success",
                ))
                count += 1
    db.flush()
    print(f"  [+] {count} security logs")


# -- HR Module (IT tenant) -----------------------------------------------------

def seed_hr_module(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    it_tenant = next((t for t in tenants if t.id == TENANT_IT_ID), None)
    if not it_tenant:
        return
    admin     = users_map[it_tenant.id]["admin"]
    employees = users_map[it_tenant.id]["employees"]
    clients   = clients_map[it_tenant.id]

    JOB_TITLES = ["Senior React Developer", "Python Backend Engineer",
                  "DevOps Engineer", "QA Automation Engineer", "Product Manager"]
    DEPTS = ["Engineering", "QA", "DevOps", "Product"]

    job_postings = []
    for title in JOB_TITLES[:3]:
        jp = JobPosting(
            tenant_id=it_tenant.id,
            title=title,
            client_id=random.choice(clients).id,
            description=fake.paragraph(nb_sentences=3),
            location=random.choice(["Hyderabad", "Remote", "Bangalore"]),
            skills_required="Python, FastAPI, PostgreSQL, Docker",
            experience_years="3-5 years",
            salary_range="12-20 LPA",
            status=JobPostingStatus.OPEN,
            posted_date=past(30),
            created_by=admin.id,
        )
        db.add(jp)
        job_postings.append(jp)
    db.flush()

    candidates = []
    for jp in job_postings:
        for _ in range(random.randint(2, 4)):
            c = Candidate(
                tenant_id=it_tenant.id,
                job_posting_id=jp.id,
                full_name=fake.name(),
                email=fake.unique.email(),
                phone=fake_phone(),
                status=random.choice(list(CandidateStatus)),
                experience_years=str(random.randint(2, 8)),
                current_ctc=f"{random.randint(8, 20)} LPA",
                expected_ctc=f"{random.randint(12, 30)} LPA",
                notice_period=random.choice(["Immediate", "30 days", "60 days", "90 days"]),
                assigned_to=random.choice(employees).id,
            )
            db.add(c)
            candidates.append(c)
    db.flush()

    count_interviews = 0
    for candidate in candidates[:6]:
        db.add(InterviewSchedule(
            tenant_id=it_tenant.id,
            candidate_id=candidate.id,
            job_posting_id=candidate.job_posting_id,
            interviewer_id=random.choice(employees).id,
            scheduled_at=future(7),
            duration_minutes="60",
            interview_type=random.choice(["phone", "video", "technical", "in-person"]),
            feedback=fake.sentence() if random.random() > 0.5 else None,
            result=random.choice(["pass", "fail", "pending"]),
            is_completed=random.choice([True, False]),
        ))
        count_interviews += 1
    db.flush()
    print(f"  [+] {len(job_postings)} job postings, {len(candidates)} candidates, {count_interviews} interviews (IT tenant)")


# -- Board Meetings & Case Stages (Law tenant) ---------------------------------

def seed_law_module(db: Session, tenants: list, clients_map: dict, tasks_map: dict, users_map: dict) -> None:
    law_tenant = next((t for t in tenants if t.id == TENANT_LAW_ID), None)
    if not law_tenant:
        return
    admin   = users_map[law_tenant.id]["admin"]
    clients = clients_map[law_tenant.id]
    tasks   = tasks_map[law_tenant.id]

    # Board Meetings
    for i in range(3):
        cl = random.choice(clients)
        db.add(BoardMeeting(
            tenant_id=law_tenant.id,
            client_id=cl.id,
            meeting_type=random.choice(["Board Meeting", "AGM", "EGM"]),
            meeting_number=f"BM-2025-{str(i+1).zfill(3)}",
            scheduled_at=past(30),
            venue=random.choice(["Registered Office", "Virtual - Zoom", "Client Office"]),
            agenda=fake.paragraph(nb_sentences=3),
            minutes=fake.paragraph(nb_sentences=5),
            status=BoardMeetingStatus.COMPLETED,
            quorum_met=True,
            created_by=admin.id,
        ))

    # Case Stages
    for i in range(3):
        task = random.choice(tasks)
        cl   = random.choice(clients)
        db.add(CaseStage(
            tenant_id=law_tenant.id,
            task_id=task.id,
            client_id=cl.id,
            stage_name=random.choice(["Filing", "Hearing", "Arguments", "Judgment"]),
            court_name=random.choice(["High Court of Telangana", "District Court Hyderabad",
                                      "Supreme Court of India", "NCLT Hyderabad"]),
            case_number=f"CASE-2025-{str(i+1).zfill(3)}",
            next_hearing_date=future(30),
            hearing_notes=fake.sentence(),
            is_active=True,
            created_by=admin.id,
        ))
    db.flush()
    print(f"  [+] Board meetings and case stages seeded (Law tenant)")


# -- Share Registry (CA tenant) ------------------------------------------------

def seed_share_registry(db: Session, tenants: list, clients_map: dict) -> None:
    ca_tenant = next((t for t in tenants if t.id == TENANT_CA_ID), None)
    if not ca_tenant:
        return
    company_clients = [c for c in clients_map[ca_tenant.id]
                       if c.client_type in (ClientType.COMPANY, ClientType.LLP)][:5]
    count = 0
    for cl in company_clients:
        for _ in range(random.randint(2, 4)):
            db.add(ShareRegistry(
                tenant_id=ca_tenant.id,
                client_id=cl.id,
                shareholder_name=fake.name(),
                folio_number=f"FOL{random.randint(1000, 9999)}",
                share_class=random.choice(["equity", "preference"]),
                shares_held=random.randint(100, 100000),
                face_value=Decimal(str(random.choice([1, 2, 5, 10]))),
                date_of_allotment=past(365).strftime("%Y-%m-%d"),
                pan=fake_pan(),
                is_promoter=random.random() > 0.7,
            ))
            count += 1
    db.flush()
    print(f"  [+] {count} share registry entries (CA tenant)")


# -- Campaigns (IT tenant) -----------------------------------------------------

def seed_campaigns(db: Session, tenants: list, clients_map: dict, users_map: dict) -> None:
    it_tenant = next((t for t in tenants if t.id == TENANT_IT_ID), None)
    if not it_tenant:
        return
    admin   = users_map[it_tenant.id]["admin"]
    clients = clients_map[it_tenant.id]
    CAMPAIGN_NAMES = ["Q1 Product Launch Campaign", "Brand Awareness Drive",
                      "Lead Generation - Q2", "Customer Retention Campaign"]
    count = 0
    for name in CAMPAIGN_NAMES[:3]:
        db.add(Campaign(
            tenant_id=it_tenant.id,
            client_id=random.choice(clients).id,
            name=name,
            description=fake.paragraph(nb_sentences=2),
            campaign_type=random.choice(["email", "social", "ppc", "SEO"]),
            status=random.choice([CampaignStatus.ACTIVE, CampaignStatus.PLANNING, CampaignStatus.COMPLETED]),
            start_date=past(30),
            end_date=future(60),
            budget=Decimal(str(random.randint(50000, 500000))),
            created_by=admin.id,
            assigned_to=random.choice(users_map[it_tenant.id]["employees"]).id,
        ))
        count += 1
    db.flush()
    print(f"  [+] {count} campaigns (IT tenant)")


# -- Truncate ------------------------------------------------------------------

def truncate_all(db: Session) -> None:
    """Truncate every seeded table in dependency-safe order (children first).
    Each table is truncated in its own savepoint so a missing table doesn't
    abort the whole transaction.
    """
    import sqlalchemy
    tables = [
        "client_activity_logs", "chat_messages", "notifications",
        "audit_logs", "security_logs",
        "subscription_payments", "tenant_subscriptions", "plans",
        "performance_reviews", "interview_schedules", "candidates", "job_postings",
        "attendance_records", "time_entries",
        "client_relationship_history", "contacts",
        "communication_logs", "whatsapp_templates", "email_templates",
        "checklist_items", "task_comments", "task_audit_logs",
        "task_custom_field_values", "task_custom_fields",
        "todos", "tasks", "task_templates",
        "compliance_calendar", "board_meetings", "case_stages", "share_registry",
        "contracts",
        "receipts", "invoice_line_items", "payments", "credit_notes",
        "expenses", "milestones", "proformas", "invoices",
        "billing_entities", "payment_reminder_configs",
        "credential_shares", "credential_vault",
        "document_versions", "document_inout_register", "dsc_records", "documents",
        "itr_filings",
        "client_service_packages", "service_packages",
        "tenant_integrations",
        "campaign_items", "campaigns", "content_items", "media_plans", "brand_assets",
        "refresh_tokens", "user_roles", "users",
        "roles", "clients", "tenants",
    ]
    conn = db.connection()
    for table in tables:
        sp = conn.begin_nested()   # SAVEPOINT per table
        try:
            conn.execute(sqlalchemy.text(f'TRUNCATE TABLE "{table}" RESTART IDENTITY CASCADE'))
            sp.commit()
        except Exception:
            sp.rollback()          # roll back only this savepoint, transaction stays alive
    print("  [✓] All tables truncated - starting fresh")


# -- Main ----------------------------------------------------------------------

def run():
    print("\n" + "=" * 65)
    print("  Universal Practice Management Platform - Seed Script")
    print("=" * 65)

    Base.metadata.create_all(bind=sync_engine)
    print("\n[DB] Tables verified / created\n")

    db: Session = SessionLocal()
    try:
        print("[0] Truncating existing data...")
        truncate_all(db)
        print()

        print("[1] Seeding platform super admin...")
        seed_platform_superadmin(db)

        print("[2] Seeding tenants...")
        tenants = seed_tenants(db)

        print("[3] Seeding roles...")
        roles_map = seed_roles(db, tenants)

        print("[4] Seeding Excel employees (CA tenant)...")
        ca_tenant = next(t for t in tenants if t.id == TENANT_CA_ID)
        excel_employees = seed_excel_employees(db, ca_tenant, roles_map)

        print("[5] Seeding standard users (all tenants)...")
        users_map = seed_users(db, tenants, roles_map, excel_employees)

        print("[6] Seeding portal demo client...")
        seed_portal_demo_client(db, tenants, roles_map)

        print("[7] Seeding clients...")
        clients_map = seed_clients(db, tenants, users_map)

        print("[8] Seeding service packages...")
        seed_service_packages(db, tenants, clients_map, users_map)

        print("[8] Seeding contacts & relationship history...")
        seed_contacts(db, tenants, clients_map)
        seed_relationship_history(db, tenants, clients_map, users_map)

        print("[9] Seeding tasks, templates, checklists & todos...")
        tasks_map = seed_tasks(db, tenants, users_map, clients_map)
        seed_task_templates(db, tenants, users_map)
        seed_checklist_items(db, tenants, tasks_map)
        seed_todos(db, tenants, users_map, tasks_map)

        print("[10] Seeding contracts...")
        contracts_map = seed_contracts(db, tenants, clients_map, users_map)

        print("[11] Seeding invoices & proformas...")
        invoices_map = seed_invoices(db, tenants, clients_map, tasks_map)
        seed_proformas(db, tenants, clients_map, users_map)

        print("[12] Seeding payments, credit notes & expenses...")
        seed_payments(db, tenants, invoices_map)
        seed_credit_notes(db, tenants, clients_map, invoices_map)
        seed_expenses(db, tenants, clients_map, users_map)

        print("[13] Seeding milestones (IT tenant)...")
        seed_milestones(db, tenants, contracts_map, clients_map, invoices_map, users_map)

        print("[14] Seeding time entries & attendance...")
        seed_time_entries(db, tenants, users_map, tasks_map)
        seed_attendance(db, tenants, users_map)

        print("[15] Seeding compliance calendar...")
        seed_compliance(db, tenants, clients_map)

        print("[16] Seeding performance reviews...")
        seed_performance_reviews(db, tenants, users_map)

        print("[17] Seeding communication logs, notifications & chat...")
        seed_communication_logs(db, tenants, clients_map, users_map)
        seed_notifications(db, tenants, users_map)
        seed_chat_messages(db, tenants, clients_map, users_map)

        print("[18] Seeding credential vault & documents...")
        seed_credential_vault(db, tenants, clients_map, users_map)
        docs_map = seed_documents(db, tenants, clients_map, users_map)
        seed_document_inout(db, tenants, clients_map, users_map, docs_map)

        print("[19] Seeding ITR filings (CA tenant)...")
        seed_itr_filings(db, tenants, clients_map, users_map)

        print("[20] Seeding plans & subscriptions...")
        plans_map = seed_plans(db)
        seed_subscriptions(db, tenants, plans_map)

        print("[21] Seeding tenant integrations...")
        seed_integrations(db, tenants)

        print("[22] Seeding audit & security logs...")
        seed_audit_logs(db, tenants, users_map)
        seed_security_logs(db, tenants, users_map)

        print("[23] Seeding HR module (IT tenant)...")
        seed_hr_module(db, tenants, clients_map, users_map)

        print("[24] Seeding Law module (board meetings, case stages)...")
        seed_law_module(db, tenants, clients_map, tasks_map, users_map)

        print("[25] Seeding share registry (CA tenant)...")
        seed_share_registry(db, tenants, clients_map)

        print("[26] Seeding campaigns (IT tenant)...")
        seed_campaigns(db, tenants, clients_map, users_map)

        db.commit()

        print("\n" + "=" * 65)
        print("  Seed complete!")
        print("=" * 65)
        print(f"\n  Tenants            : {len(tenants)}")
        print(f"  Excel Employees    : {len(excel_employees)} (CA tenant)")
        print(f"  Clients            : {15 * len(tenants)} (15 per tenant)")
        print(f"  Tasks              : {30 * len(tenants)}+ (30 per tenant)")
        print(f"  Invoices           : {12 * len(tenants)} (12 per tenant)")
        print()
        print("  -- STAFF LOGIN (password: Password@123) --")
        print(f"  CA Firm    admin : admin@sharma-ca.com")
        print(f"  Law Firm   admin : admin@mehta-legal.com")
        print(f"  IT Company admin : admin@technova.com")
        print(f"  CS Firm    admin : admin@kapoor-cs.com")
        print(f"  Consulting admin : admin@vertex-consulting.com")
        print(f"  HR Firm    admin : admin@talentbridge-hr.com")
        print(f"  Marketing  admin : admin@brandspark-mkt.com")
        print()
        print("  -- PLATFORM SUPER ADMIN (all firms) --")
        print(f"  Email     : superadmin@platform.com")
        print(f"  Password  : SuperAdmin@123")
        print(f"  Tenant ID : {PLATFORM_TENANT_ID}")
        print()
        print("  -- EXCEL EMPLOYEE LOGIN (password: EmpCode@123) --")
        print(f"  Example: lev029@sharma-ca.com / LEV029@123")
        print()
        print("  -- CLIENT PORTAL --")
        print(f"  URL      : http://localhost:3000/portal/login")
        print(f"  Email    : {PORTAL_EMAIL}")
        print(f"  Password : Client@123")
        print()
        print("  -- TENANT IDs --")
        print(f"  CA Firm      : {TENANT_CA_ID}")
        print(f"  Law Firm     : {TENANT_LAW_ID}")
        print(f"  IT Company   : {TENANT_IT_ID}")
        print(f"  CS Firm      : {TENANT_CS_ID}")
        print(f"  Consulting   : {TENANT_CON_ID}")
        print(f"  HR Firm      : {TENANT_HR_ID}")
        print(f"  Marketing    : {TENANT_MKT_ID}")
        print()
        print("  -- SUBSCRIPTION PLANS --")
        print(f"  Free         : Rs.0/mo    | ID: {PLAN_FREE_ID}")
        print(f"  Professional : Rs.2999/mo | ID: {PLAN_PRO_ID}")
        print(f"  Enterprise   : Rs.7999/mo | ID: {PLAN_ENT_ID}")
        print("=" * 65 + "\n")

    except Exception as e:
        db.rollback()
        print(f"\n[ERROR] Seed failed: {e}")
        import traceback; traceback.print_exc()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    run()
