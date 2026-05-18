from celery import Celery
from celery.schedules import crontab
from app.core.config import settings

celery_app = Celery(
    "upmp_worker",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Asia/Kolkata",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    beat_schedule={
        # Daily at midnight IST — generate recurring task instances
        "generate-recurring-tasks": {
            "task": "app.workers.tasks.generate_recurring_tasks",
            "schedule": crontab(hour=0, minute=0),
        },
        # Daily at 9 AM IST — send overdue invoice reminders
        "send-payment-reminders": {
            "task": "app.workers.tasks.send_payment_reminders",
            "schedule": crontab(hour=9, minute=0),
        },
        # Daily at 8 AM IST — send compliance due date reminders
        "send-compliance-reminders": {
            "task": "app.workers.tasks.send_compliance_reminders",
            "schedule": crontab(hour=8, minute=0),
        },
        # Daily at 1 AM IST — generate recurring invoices
        "generate-recurring-invoices": {
            "task": "app.workers.tasks.generate_recurring_invoices",
            "schedule": crontab(hour=1, minute=0),
        },
        # Daily at 7 AM IST — check credential and DSC expiry alerts
        "check-credential-expiry": {
            "task": "app.workers.tasks.check_credential_expiry",
            "schedule": crontab(hour=7, minute=0),
        },
        # Hourly — check for SLA breaches on open bugs
        "check-sla-breaches": {
            "task": "app.workers.tasks.check_sla_breaches",
            "schedule": crontab(minute=0),  # every hour
        },
        # Daily at 7:30 AM IST — send hearing date reminders
        "send-hearing-alerts": {
            "task": "app.workers.tasks.send_hearing_alerts",
            "schedule": crontab(hour=7, minute=30),
        },
        # Daily at 2 AM IST — generate retainer invoices
        "generate-retainer-invoices": {
            "task": "app.workers.tasks.generate_retainer_invoices",
            "schedule": crontab(hour=2, minute=0),
        },
        # Daily at 2:30 AM IST — generate retainer tasks
        "generate-retainer-tasks": {
            "task": "app.workers.tasks.generate_retainer_tasks",
            "schedule": crontab(hour=2, minute=30),
        },
        # Daily at 9:30 AM IST — send configured payment reminders
        "send-configured-payment-reminders": {
            "task": "app.workers.tasks.send_configured_payment_reminders",
            "schedule": crontab(hour=9, minute=30),
        },
        # Daily at 6 AM IST — auto-generate compliance tasks
        "auto-generate-compliance-tasks": {
            "task": "app.workers.tasks.auto_generate_compliance_tasks",
            "schedule": crontab(hour=6, minute=0),
        },
        # Daily at 6:30 AM IST — alert on contracts expiring within 30 days
        "send-contract-expiry-alerts": {
            "task": "app.workers.tasks.send_contract_expiry_alerts",
            "schedule": crontab(hour=6, minute=30),
        },
        # Every Monday at 8 AM IST — email weekly summary report to admins
        "send-scheduled-reports": {
            "task": "app.workers.tasks.send_scheduled_reports",
            "schedule": crontab(hour=8, minute=0, day_of_week=1),
        },
    },
)
