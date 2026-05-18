"""Quick import check — run from project root: python scripts/_check_all_imports.py"""
import sys
sys.path.insert(0, ".")

errors = []

checks = [
    ("models", "from app.models import __init__"),
    ("router", "from app.api.v1.router import api_router"),
    ("endpoint:auth", "from app.api.v1.endpoints import auth"),
    ("endpoint:tenants", "from app.api.v1.endpoints import tenants"),
    ("endpoint:users", "from app.api.v1.endpoints import users"),
    ("endpoint:clients", "from app.api.v1.endpoints import clients"),
    ("endpoint:tasks", "from app.api.v1.endpoints import tasks"),
    ("endpoint:billing", "from app.api.v1.endpoints import billing"),
    ("endpoint:documents", "from app.api.v1.endpoints import documents"),
    ("endpoint:timesheets", "from app.api.v1.endpoints import timesheets"),
    ("endpoint:attendance", "from app.api.v1.endpoints import attendance"),
    ("endpoint:compliance", "from app.api.v1.endpoints import compliance"),
    ("endpoint:reports", "from app.api.v1.endpoints import reports"),
    ("endpoint:webhooks", "from app.api.v1.endpoints import webhooks"),
    ("endpoint:credentials", "from app.api.v1.endpoints import credentials"),
    ("endpoint:contracts", "from app.api.v1.endpoints import contracts"),
    ("endpoint:communications", "from app.api.v1.endpoints import communications"),
    ("endpoint:portal", "from app.api.v1.endpoints import portal"),
    ("endpoint:industry_config", "from app.api.v1.endpoints import industry_config"),
    ("endpoint:integrations", "from app.api.v1.endpoints import integrations"),
    ("endpoint:search", "from app.api.v1.endpoints import search"),
    ("endpoint:industry_features", "from app.api.v1.endpoints import industry_features"),
    ("endpoint:dashboard", "from app.api.v1.endpoints import dashboard"),
    ("endpoint:subscriptions", "from app.api.v1.endpoints import subscriptions"),
    ("endpoint:settings", "from app.api.v1.endpoints import settings as settings_ep"),
    ("endpoint:roles", "from app.api.v1.endpoints import roles"),
    ("integration:gst", "from app.integrations.gst import GSTClient"),
    ("integration:mca", "from app.integrations.mca import MCAClient"),
    ("integration:slack", "from app.integrations.slack import SlackClient"),
    ("integration:razorpay", "from app.integrations.razorpay import RazorpayClient"),
    ("integration:tally", "from app.integrations.tally import TallyClient"),
    ("integration:zoho", "from app.integrations.zoho import ZohoClient"),
    ("integration:github", "from app.integrations.github import GitHubClient"),
    ("service:notification", "from app.services.notification import NotificationService"),
    ("service:billing", "from app.services.billing import BillingService"),
    ("service:task", "from app.services.task import TaskService"),
    ("service:client", "from app.services.client import ClientService"),
    ("service:reports", "from app.services.reports import ReportsService"),
    ("utils:pdf", "from app.utils.pdf import generate_invoice_pdf"),
    ("utils:encryption", "from app.utils.encryption import encrypt, decrypt"),
]

for name, stmt in checks:
    try:
        exec(stmt)
        print(f"  OK  {name}")
    except Exception as e:
        print(f"  FAIL {name}: {e}")
        errors.append((name, str(e)))

print()
if errors:
    print(f"FAILED: {len(errors)} import(s) failed")
    for n, e in errors:
        print(f"  - {n}: {e}")
    sys.exit(1)
else:
    print(f"ALL {len(checks)} IMPORTS PASSED")
