"""
Add missing deleted_at column to tables that were created before SoftDeleteMixin
included it. Run once: python scripts/add_deleted_at_columns.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg2

# Read DB URL from env
from dotenv import load_dotenv
load_dotenv()
db_url = os.environ.get("DATABASE_URL", "postgresql://postgres:1234@localhost:5432/upmp_db")
# Convert to psycopg2 DSN
db_url = db_url.replace("postgresql+asyncpg://", "postgresql://").replace("postgresql+psycopg2://", "postgresql://")

TABLES = [
    "campaigns", "content_items", "media_plans", "brand_assets",
    "job_postings", "candidates", "interview_schedules",
    "sprint_boards", "bug_reports", "sla_configs", "milestones",
    "board_meetings", "case_stages", "share_registry", "itr_filings",
    "task_templates", "task_custom_fields", "task_custom_field_values",
    "task_audit_logs", "todos", "billing_entities", "proformas",
    "payment_reminder_configs", "document_versions", "credential_shares",
    "whatsapp_templates", "email_templates", "unsubscribe_list",
    "service_packages", "client_service_packages",
    "tenant_websites", "tenant_smtp_configs", "tenant_integrations",
    "tenant_subscriptions", "subscription_payments", "plans",
    "roles", "user_roles", "performance_reviews", "user_settings",
    "security_logs", "checklist_items", "document_inout_register",
    "dsc_records", "contacts", "client_relationship_history",
    "chat_messages", "client_activity_logs", "notifications",
    "communication_logs",
]

try:
    conn = psycopg2.connect(db_url, connect_timeout=5)
    conn.autocommit = True
    cur = conn.cursor()
    ok = skip = 0
    for table in TABLES:
        sql = f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMP WITH TIME ZONE"
        try:
            cur.execute(sql)
            print(f"  OK    {table}.deleted_at")
            ok += 1
        except Exception as e:
            err = str(e).split('\n')[0]
            print(f"  SKIP  {table}: {err}")
            skip += 1
    cur.close()
    conn.close()
    print(f"\nDone: {ok} added, {skip} skipped.")
except Exception as e:
    print(f"DB connection failed: {e}")
    sys.exit(1)
