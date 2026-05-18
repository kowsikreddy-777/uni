"""
Celery background tasks.
All DB operations use the synchronous SessionLocal (not async).
"""
from datetime import datetime, timezone, timedelta
from app.workers.celery_app import celery_app
from app.core.logging import logger


def _get_db():
    """Get a synchronous DB session for Celery tasks."""
    from app.db.session import SessionLocal
    return SessionLocal()


def _get_tenant_admin_email(db, tenant_id: str) -> str:
    """Fetch the admin email for a given tenant. Falls back to empty string."""
    try:
        from sqlalchemy import select
        from app.models.user import User
        stmt = select(User.email).where(
            User.tenant_id == tenant_id,
            User.role == "admin",
            User.is_active == True,
            User.is_deleted == False,
        ).limit(1)
        result = db.execute(stmt).scalar_one_or_none()
        return result or ""
    except Exception:
        return ""


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def process_payment_webhook(self, event: dict):
    """
    Process Razorpay payment webhook events.
    Updates invoice + payment status in DB.
    """
    try:
        event_type = event.get("event", "")
        logger.info(f"Processing payment webhook: {event_type}")

        if event_type == "payment.captured":
            entity = event.get("payload", {}).get("payment", {}).get("entity", {})
            gateway_payment_id = entity.get("id")
            gateway_order_id = entity.get("order_id")
            amount = entity.get("amount", 0) / 100  # paise → rupees

            db = _get_db()
            try:
                from sqlalchemy import select
                from app.models.billing import Payment, Invoice, PaymentStatus, InvoiceStatus
                from decimal import Decimal

                stmt = select(Payment).where(
                    Payment.gateway_order_id == gateway_order_id,
                    Payment.is_deleted == False,
                )
                payment = db.execute(stmt).scalar_one_or_none()
                if payment:
                    payment.gateway_payment_id = gateway_payment_id
                    payment.status = PaymentStatus.SUCCESS
                    payment.paid_at = datetime.now(timezone.utc)

                    # Mark invoice as paid
                    invoice = db.get(Invoice, payment.invoice_id)
                    if invoice:
                        invoice.paid_amount = Decimal(str(amount))
                        invoice.status = InvoiceStatus.PAID
                        invoice.paid_date = datetime.now(timezone.utc)

                    db.commit()
                    logger.info(f"Payment captured: {gateway_payment_id}, amount: {amount}")

            finally:
                db.close()

        elif event_type == "payment.failed":
            entity = event.get("payload", {}).get("payment", {}).get("entity", {})
            gateway_order_id = entity.get("order_id")

            db = _get_db()
            try:
                from sqlalchemy import select
                from app.models.billing import Payment, PaymentStatus

                stmt = select(Payment).where(
                    Payment.gateway_order_id == gateway_order_id,
                    Payment.is_deleted == False,
                )
                payment = db.execute(stmt).scalar_one_or_none()
                if payment:
                    payment.status = PaymentStatus.FAILED
                    db.commit()
                    logger.warning(f"Payment failed: {entity.get('id')}")
            finally:
                db.close()

    except Exception as exc:
        logger.error(f"Webhook processing failed: {exc}")
        raise self.retry(exc=exc)


def _advance_occurrence(current: datetime, rrule_str: str | None) -> datetime:
    """Advance a datetime to the next occurrence using RRULE or simple rules."""
    if rrule_str:
        rule_upper = rrule_str.upper()
        try:
            from dateutil.relativedelta import relativedelta
            if "FREQ=DAILY" in rule_upper:
                return current + timedelta(days=1)
            elif "FREQ=WEEKLY" in rule_upper:
                return current + timedelta(weeks=1)
            elif "FREQ=MONTHLY" in rule_upper:
                return current + relativedelta(months=1)
            elif "FREQ=YEARLY" in rule_upper:
                return current + relativedelta(years=1)
            # Try full RRULE parsing
            from dateutil.rrule import rrulestr
            rule = rrulestr(rrule_str, dtstart=current)
            nxt = rule.after(current)
            if nxt:
                return nxt
        except Exception:
            pass
        # Simple keyword fallback
        rule_lower = rrule_str.lower()
        if "daily" in rule_lower:
            return current + timedelta(days=1)
        elif "weekly" in rule_lower:
            return current + timedelta(weeks=1)
        elif "quarterly" in rule_lower:
            return current + timedelta(days=91)
        elif "half" in rule_lower:
            return current + timedelta(days=182)
        elif "yearly" in rule_lower or "annual" in rule_lower:
            return current + timedelta(days=365)
    return current + timedelta(days=30)


@celery_app.task
def generate_recurring_tasks():
    """
    Generate task instances for all recurring tasks whose next_occurrence is today or past.
    Runs daily via Celery beat.
    """
    logger.info("Running recurring task generation...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.task import Task, TaskStatus
        import uuid

        now = datetime.now(timezone.utc)
        stmt = select(Task).where(
            Task.is_recurring == True,
            Task.is_deleted == False,
            Task.next_occurrence <= now,
        )
        tasks = db.execute(stmt).scalars().all()
        created = 0

        for task in tasks:
            # Create new instance
            new_task = Task(
                tenant_id=task.tenant_id,
                title=task.title,
                description=task.description,
                status=TaskStatus.TODO,
                priority=task.priority,
                client_id=task.client_id,
                assigned_to=task.assigned_to,
                created_by=task.created_by,
                due_date=task.next_occurrence,
                estimated_hours=task.estimated_hours,
                is_recurring=False,  # instance is not itself recurring
                tags=task.tags,
                workflow_stage=task.workflow_stage,
            )
            db.add(new_task)

            # Advance next_occurrence using RRULE if available, else fallback to 30 days
            task.next_occurrence = _advance_occurrence(task.next_occurrence, task.recurrence_rule)
            created += 1

            # Auto-send document checklist to client on recurring task creation
            if new_task.client_id:
                send_automated_comm_triggers.delay(
                    event="document_request",
                    tenant_id=str(task.tenant_id),
                    client_id=str(new_task.client_id),
                    resource_type="task",
                    resource_id=str(new_task.id),
                    extra={"task_title": new_task.title, "checklist": [], "message": "A new recurring task has been created for you. Please upload any required documents via your portal."},
                )

        db.commit()
        logger.info(f"Recurring task generation complete: {created} tasks created")

    except Exception as e:
        db.rollback()
        logger.error(f"Recurring task generation failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_payment_reminders():
    """
    Send payment reminders for overdue invoices.
    Runs daily via Celery beat.
    """
    logger.info("Sending payment reminders...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.billing import Invoice, InvoiceStatus
        from app.models.client import Client

        now = datetime.now(timezone.utc)
        stmt = (
            select(Invoice, Client)
            .join(Client, Invoice.client_id == Client.id)
            .where(
                Invoice.status == InvoiceStatus.OVERDUE,
                Invoice.is_deleted == False,
                Invoice.due_date < now,
            )
        )
        rows = db.execute(stmt).all()
        count = 0

        for invoice, client in rows:
            if client.phone:
                send_notification.delay(
                    channel="sms",
                    recipient=client.phone,
                    message=(
                        f"Reminder: Invoice #{invoice.invoice_number} of "
                        f"₹{invoice.total_amount} is overdue. Please pay at your earliest."
                    ),
                )
                count += 1

        logger.info(f"Payment reminders dispatched: {count}")

    except Exception as e:
        logger.error(f"Payment reminder task failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_compliance_reminders():
    """
    Send reminders for compliance items due within reminder_days_before.
    Runs daily via Celery beat.
    """
    logger.info("Sending compliance reminders...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.compliance import ComplianceCalendar, ComplianceStatus
        from app.models.user import User

        now = datetime.now(timezone.utc)
        stmt = select(ComplianceCalendar).where(
            ComplianceCalendar.is_deleted == False,
            ComplianceCalendar.status == ComplianceStatus.UPCOMING,
        )
        items = db.execute(stmt).scalars().all()
        count = 0

        for item in items:
            days_until_due = (item.due_date - now).days
            if 0 <= days_until_due <= item.reminder_days_before:
                if item.assigned_to:
                    user = db.get(User, item.assigned_to)
                    if user and user.email:
                        send_notification.delay(
                            channel="email",
                            recipient=user.email,
                            message=f"Compliance reminder: {item.title} is due on {item.due_date.strftime('%d %b %Y')}",
                        )
                        count += 1

        logger.info(f"Compliance reminders dispatched: {count}")

    except Exception as e:
        logger.error(f"Compliance reminder task failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_notification(channel: str, recipient: str, message: str):
    """
    Generic notification dispatcher.
    Routes to SMS / Email / WhatsApp based on channel.
    """
    logger.info(f"Sending {channel} notification to {recipient}")
    try:
        import asyncio
        from app.services.notification import NotificationService
        svc = NotificationService()

        if channel == "sms":
            asyncio.run(svc.send_sms(recipient, message))
        elif channel == "email":
            asyncio.run(svc.send_email(recipient, "UPMP Notification", f"<p>{message}</p>"))
        elif channel == "whatsapp":
            asyncio.run(svc.send_whatsapp(recipient, message))
        else:
            logger.warning(f"Unknown notification channel: {channel}")

    except Exception as e:
        logger.error(f"Notification send failed [{channel}→{recipient}]: {e}")


@celery_app.task
def generate_recurring_invoices():
    """
    Auto-invoicing: generate invoice instances for recurring invoices.
    SOW: auto-invoicing (recurring). Runs daily via Celery beat.
    """
    logger.info("Running recurring invoice generation...")
    db = _get_db()
    try:
        from sqlalchemy import select, func
        from app.models.billing import Invoice, InvoiceLineItem, InvoiceStatus
        from decimal import Decimal
        import uuid as _uuid

        now = datetime.now(timezone.utc)
        stmt = select(Invoice).where(
            Invoice.is_recurring == True,
            Invoice.is_deleted == False,
            Invoice.status != InvoiceStatus.CANCELLED,
        )
        invoices = db.execute(stmt).scalars().all()
        created = 0

        for inv in invoices:
            # Only generate if due_date has passed (next cycle)
            if inv.due_date and inv.due_date > now:
                continue

            # Count existing invoices for number generation
            count_stmt = select(func.count()).select_from(Invoice).where(
                Invoice.tenant_id == inv.tenant_id, Invoice.is_deleted == False
            )
            count = db.execute(count_stmt).scalar_one()
            new_number = f"INV-{str(count + 1).zfill(5)}"

            new_inv = Invoice(
                tenant_id=inv.tenant_id,
                invoice_number=new_number,
                client_id=inv.client_id,
                status=InvoiceStatus.DRAFT,
                subtotal=inv.subtotal,
                tax_amount=inv.tax_amount,
                discount_amount=inv.discount_amount,
                total_amount=inv.total_amount,
                paid_amount=Decimal("0"),
                currency=inv.currency,
                issue_date=now,
                due_date=now + timedelta(days=30),
                notes=f"Auto-generated from recurring invoice {inv.invoice_number}",
                terms=inv.terms,
                is_recurring=False,
            )
            db.add(new_inv)
            created += 1

        db.commit()
        logger.info(f"Recurring invoice generation complete: {created} invoices created")

    except Exception as e:
        db.rollback()
        logger.error(f"Recurring invoice generation failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_fcm_push(device_token: str, title: str, body: str, data: dict | None = None):
    """Send FCM push notification to a mobile device."""
    logger.info(f"Sending FCM push to {device_token[:10]}...")
    try:
        import asyncio
        from app.integrations.fcm import FCMClient
        fcm = FCMClient()
        asyncio.run(fcm.send_to_device(device_token, title, body, data))
    except Exception as e:
        logger.error(f"FCM push failed: {e}")


@celery_app.task
def check_sla_breaches():
    """
    Check for SLA breaches on open bugs/tasks.
    SOW IT: 'SLA breach alerts'.
    Runs hourly via Celery beat.
    """
    logger.info("Checking SLA breaches...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.task import BugReport, SLAConfig

        now = datetime.now(timezone.utc)
        # Fetch all open bugs
        stmt = select(BugReport).where(
            BugReport.is_deleted == False,
            BugReport.status.notin_(["resolved", "closed", "completed"]),
        )
        bugs = db.execute(stmt).scalars().all()
        alerts = 0

        for bug in bugs:
            # Find matching SLA config by priority
            sla_stmt = select(SLAConfig).where(
                SLAConfig.tenant_id == bug.tenant_id,
                SLAConfig.priority == bug.severity,
                SLAConfig.is_deleted == False,
            )
            sla = db.execute(sla_stmt).scalar_one_or_none()
            if not sla:
                continue

            age_hours = (now - bug.created_at).total_seconds() / 3600
            admin_email = _get_tenant_admin_email(db, str(bug.tenant_id))
            if not admin_email:
                continue

            # Response SLA breach
            if age_hours > sla.response_time_hours and not bug.assigned_to:
                send_notification.delay(
                    channel="email",
                    recipient=admin_email,
                    message=(
                        f"SLA BREACH: Bug '{bug.title}' (severity: {bug.severity}) "
                        f"has not been assigned after {int(age_hours)}h. "
                        f"Response SLA is {sla.response_time_hours}h."
                    ),
                )
                alerts += 1

            # Resolution SLA breach
            elif age_hours > sla.resolution_time_hours:
                send_notification.delay(
                    channel="email",
                    recipient=admin_email,
                    message=(
                        f"SLA BREACH: Bug '{bug.title}' (severity: {bug.severity}) "
                        f"unresolved after {int(age_hours)}h. "
                        f"Resolution SLA is {sla.resolution_time_hours}h."
                    ),
                )
                alerts += 1

        logger.info(f"SLA breach check complete: {alerts} alerts sent")

    except Exception as e:
        logger.error(f"SLA breach check failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_hearing_alerts():
    """
    Send hearing date reminders for upcoming court hearings.
    SOW Law: 'hearing alerts'.
    Runs daily via Celery beat.
    """
    logger.info("Sending hearing alerts...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.compliance import CaseStage
        from app.models.user import User

        now = datetime.now(timezone.utc)
        # Alert for hearings within the next 3 days
        alert_window = now + timedelta(days=3)

        stmt = select(CaseStage).where(
            CaseStage.is_deleted == False,
            CaseStage.is_active == True,
            CaseStage.next_hearing_date.isnot(None),
            CaseStage.next_hearing_date >= now,
            CaseStage.next_hearing_date <= alert_window,
        )
        stages = db.execute(stmt).scalars().all()
        count = 0

        for stage in stages:
            days_until = (stage.next_hearing_date - now).days
            user = db.get(User, stage.created_by)
            if user and user.email:
                send_notification.delay(
                    channel="email",
                    recipient=user.email,
                    message=(
                        f"Hearing Reminder: Case '{stage.case_number or stage.stage_name}' "
                        f"at {stage.court_name or 'court'} is scheduled in {days_until} day(s) "
                        f"on {stage.next_hearing_date.strftime('%d %b %Y')}."
                    ),
                )
                count += 1

        logger.info(f"Hearing alerts dispatched: {count}")

    except Exception as e:
        logger.error(f"Hearing alert task failed: {e}")
    finally:
        db.close()


@celery_app.task
def expire_subscriptions():
    """
    Mark subscriptions as expired when end_date has passed.
    Runs daily via Celery beat.
    """
    logger.info("Checking subscription expiry...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.subscription import TenantSubscription, SubscriptionStatus

        now = datetime.now(timezone.utc)
        stmt = select(TenantSubscription).where(
            TenantSubscription.is_deleted == False,
            TenantSubscription.status.in_([
                SubscriptionStatus.TRIAL,
                SubscriptionStatus.ACTIVE,
            ]),
            TenantSubscription.end_date <= now,
        )
        subs = db.execute(stmt).scalars().all()
        count = 0
        for sub in subs:
            sub.status = SubscriptionStatus.EXPIRED
            count += 1

        db.commit()
        logger.info(f"Subscription expiry check complete: {count} subscriptions expired")

    except Exception as e:
        db.rollback()
        logger.error(f"Subscription expiry check failed: {e}")
    finally:
        db.close()


@celery_app.task
def check_credential_expiry():
    """
    Check for credentials (DSC, portal logins, license keys) expiring within 30 days.
    SOW Credential Vault: 'license keys with expiry alerts'.
    Runs daily via Celery beat.
    """
    logger.info("Checking credential expiry...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.document import CredentialVault, DSCRecord
        from app.models.user import User
        from datetime import date

        now = datetime.now(timezone.utc)
        alert_threshold = now + timedelta(days=30)

        # Check CredentialVault expiry_date (stored as string YYYY-MM-DD)
        cred_stmt = select(CredentialVault).where(CredentialVault.is_deleted == False)
        creds = db.execute(cred_stmt).scalars().all()
        cred_alerts = 0
        for cred in creds:
            if not cred.expiry_date:
                continue
            try:
                exp = datetime.strptime(cred.expiry_date, "%Y-%m-%d").replace(tzinfo=timezone.utc)
                if now <= exp <= alert_threshold:
                    admin_email = _get_tenant_admin_email(db, str(cred.tenant_id))
                    if admin_email:
                        send_notification.delay(
                            channel="email",
                            recipient=admin_email,
                            message=f"Credential '{cred.label}' for client is expiring on {cred.expiry_date}. Please renew.",
                        )
                        cred_alerts += 1
            except ValueError:
                pass

        # Check DSC expiry
        dsc_stmt = select(DSCRecord).where(
            DSCRecord.is_deleted == False,
            DSCRecord.is_active == True,
            DSCRecord.expiry_date.isnot(None),
            DSCRecord.expiry_date <= alert_threshold,
            DSCRecord.expiry_date >= now,
        )
        dscs = db.execute(dsc_stmt).scalars().all()
        dsc_alerts = 0
        for dsc in dscs:
            admin_email = _get_tenant_admin_email(db, str(dsc.tenant_id))
            if admin_email:
                send_notification.delay(
                    channel="email",
                    recipient=admin_email,
                    message=f"DSC for '{dsc.holder_name}' (Token: {dsc.token_serial or 'N/A'}) expires on {dsc.expiry_date.strftime('%d %b %Y')}. Please renew.",
                )
                dsc_alerts += 1

        logger.info(f"Credential expiry check complete: {cred_alerts} credential alerts, {dsc_alerts} DSC alerts")

    except Exception as e:
        logger.error(f"Credential expiry check failed: {e}")
    finally:
        db.close()


@celery_app.task
def generate_retainer_invoices():
    """
    Auto-generate invoices from active retainer contracts based on billing_frequency.
    Runs daily via Celery beat.
    """
    logger.info("Running retainer invoice generation...")
    db = _get_db()
    try:
        from sqlalchemy import select, func
        from app.models.contract import Contract, ContractStatus, ContractType
        from app.models.billing import Invoice, InvoiceStatus
        from decimal import Decimal

        now = datetime.now(timezone.utc)
        stmt = select(Contract).where(
            Contract.is_deleted == False,
            Contract.status == ContractStatus.ACTIVE,
            Contract.contract_type == ContractType.RETAINER,
            Contract.retainer_amount.isnot(None),
        )
        contracts = db.execute(stmt).scalars().all()
        created = 0

        for contract in contracts:
            # Check if invoice already generated this cycle
            freq = getattr(contract, "billing_frequency", None) or "monthly"
            if freq == "monthly":
                cycle_days = 30
            elif freq == "quarterly":
                cycle_days = 91
            elif freq == "half_yearly":
                cycle_days = 182
            elif freq == "yearly":
                cycle_days = 365
            else:
                cycle_days = 30

            # Check last invoice for this contract
            last_inv_stmt = select(Invoice).where(
                Invoice.tenant_id == contract.tenant_id,
                Invoice.client_id == contract.client_id,
                Invoice.notes.like(f"%{contract.contract_number}%"),
                Invoice.is_deleted == False,
            ).order_by(Invoice.created_at.desc()).limit(1)
            last_inv = db.execute(last_inv_stmt).scalar_one_or_none()

            if last_inv:
                days_since = (now - last_inv.created_at).days
                if days_since < cycle_days:
                    continue

            count_stmt = select(func.count()).select_from(Invoice).where(Invoice.tenant_id == contract.tenant_id)
            count = db.execute(count_stmt).scalar_one()
            invoice = Invoice(
                tenant_id=contract.tenant_id,
                invoice_number=f"INV-{str(count + 1).zfill(5)}",
                client_id=contract.client_id,
                status=InvoiceStatus.DRAFT,
                subtotal=contract.retainer_amount,
                tax_amount=Decimal("0"),
                discount_amount=Decimal("0"),
                total_amount=contract.retainer_amount,
                paid_amount=Decimal("0"),
                currency="INR",
                issue_date=now,
                due_date=now + timedelta(days=15),
                notes=f"Retainer invoice: {contract.title} ({contract.contract_number})",
            )
            db.add(invoice)
            created += 1

        db.commit()
        logger.info(f"Retainer invoice generation complete: {created} invoices created")

    except Exception as e:
        db.rollback()
        logger.error(f"Retainer invoice generation failed: {e}")
    finally:
        db.close()


@celery_app.task
def generate_retainer_tasks():
    """
    Auto-generate tasks from active retainer contracts on billing cycle.
    Runs daily via Celery beat.
    """
    logger.info("Running retainer task generation...")
    db = _get_db()
    try:
        import json
        from sqlalchemy import select
        from app.models.contract import Contract, ContractStatus, ContractType
        from app.models.task import Task, TaskStatus, TaskPriority

        now = datetime.now(timezone.utc)
        stmt = select(Contract).where(
            Contract.is_deleted == False,
            Contract.status == ContractStatus.ACTIVE,
            Contract.contract_type == ContractType.RETAINER,
            Contract.services_included.isnot(None),
        )
        contracts = db.execute(stmt).scalars().all()
        created = 0

        for contract in contracts:
            freq = getattr(contract, "billing_frequency", None) or "monthly"
            cycle_days = {"monthly": 30, "quarterly": 91, "half_yearly": 182, "yearly": 365}.get(freq, 30)

            # Check last task for this contract
            last_task_stmt = select(Task).where(
                Task.tenant_id == contract.tenant_id,
                Task.client_id == contract.client_id,
                Task.description.like(f"%{contract.contract_number}%"),
                Task.is_deleted == False,
            ).order_by(Task.created_at.desc()).limit(1)
            last_task = db.execute(last_task_stmt).scalar_one_or_none()

            if last_task:
                days_since = (now - last_task.created_at).days
                if days_since < cycle_days:
                    continue

            services = []
            try:
                services = json.loads(contract.services_included)
            except Exception:
                services = [contract.services_included]

            for service in services:
                task = Task(
                    tenant_id=contract.tenant_id,
                    title=service,
                    description=f"Retainer task: {contract.title} ({contract.contract_number})",
                    status=TaskStatus.TODO,
                    priority=TaskPriority.MEDIUM,
                    client_id=contract.client_id,
                    assigned_to=contract.assigned_to,
                    created_by=contract.assigned_to,
                    due_date=now + timedelta(days=cycle_days),
                )
                db.add(task)
                created += 1

        db.commit()
        logger.info(f"Retainer task generation complete: {created} tasks created")

    except Exception as e:
        db.rollback()
        logger.error(f"Retainer task generation failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_configured_payment_reminders():
    """
    Send payment reminders using tenant-configured PaymentReminderConfig settings.
    Runs daily via Celery beat.
    """
    logger.info("Sending configured payment reminders...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.billing import Invoice, InvoiceStatus, PaymentReminderConfig
        from app.models.client import Client

        now = datetime.now(timezone.utc)
        configs_stmt = select(PaymentReminderConfig).where(
            PaymentReminderConfig.is_deleted == False,
            PaymentReminderConfig.is_active == True,
        )
        configs = db.execute(configs_stmt).scalars().all()

        for config in configs:
            overdue_stmt = (
                select(Invoice, Client)
                .join(Client, Invoice.client_id == Client.id)
                .where(
                    Invoice.tenant_id == config.tenant_id,
                    Invoice.status.in_([InvoiceStatus.OVERDUE, InvoiceStatus.SENT]),
                    Invoice.is_deleted == False,
                    Invoice.due_date < now,
                )
            )
            rows = db.execute(overdue_stmt).all()
            for invoice, client in rows:
                days_overdue = (now - invoice.due_date).days
                if days_overdue % config.interval_days != 0:
                    continue

                recipient = client.email if config.channel == "email" else client.phone
                if not recipient:
                    continue

                template = config.message_template or (
                    f"Dear {client.display_name}, your invoice #{invoice.invoice_number} "
                    f"of ₹{invoice.total_amount} is overdue by {days_overdue} days. Please pay at your earliest."
                )
                message = template.replace("{{name}}", client.display_name).replace(
                    "{{invoice_number}}", invoice.invoice_number).replace(
                    "{{amount}}", str(invoice.total_amount)).replace(
                    "{{days}}", str(days_overdue))

                send_notification.delay(channel=config.channel, recipient=recipient, message=message)

        logger.info("Configured payment reminders dispatched")

    except Exception as e:
        logger.error(f"Configured payment reminder task failed: {e}")
    finally:
        db.close()


@celery_app.task
def auto_generate_compliance_tasks():
    """
    Auto-generate tasks from compliance items N days before due_date.
    Runs daily via Celery beat.
    """
    logger.info("Auto-generating compliance tasks...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.compliance import ComplianceCalendar, ComplianceStatus
        from app.models.task import Task, TaskStatus, TaskPriority

        now = datetime.now(timezone.utc)
        stmt = select(ComplianceCalendar).where(
            ComplianceCalendar.is_deleted == False,
            ComplianceCalendar.status == ComplianceStatus.UPCOMING,
            ComplianceCalendar.auto_task_generated == False,
        )
        items = db.execute(stmt).scalars().all()
        created = 0

        for item in items:
            days_until = (item.due_date - now).days
            if days_until != item.reminder_days_before:
                continue

            # Check if task already exists for this compliance item
            existing_stmt = select(Task).where(
                Task.tenant_id == item.tenant_id,
                Task.description.like(f"%compliance:{str(item.id)}%"),
                Task.is_deleted == False,
            ).limit(1)
            existing = db.execute(existing_stmt).scalar_one_or_none()
            if existing:
                continue

            task = Task(
                tenant_id=item.tenant_id,
                title=f"{item.title} — Due {item.due_date.strftime('%d %b %Y')}",
                description=f"Auto-generated compliance task. compliance:{item.id}",
                status=TaskStatus.TODO,
                priority=TaskPriority.HIGH,
                client_id=item.client_id if hasattr(item, "client_id") else None,
                assigned_to=item.assigned_to,
                created_by=item.assigned_to,
                due_date=item.due_date,
            )
            db.add(task)
            item.auto_task_generated = True  # mark so we don't regenerate
            created += 1

        db.commit()
        logger.info(f"Auto compliance task generation complete: {created} tasks created")

    except Exception as e:
        db.rollback()
        logger.error(f"Auto compliance task generation failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_contract_expiry_alerts():
    """
    Alert on contracts expiring within 30 days.
    Runs daily via Celery beat.
    """
    logger.info("Checking contract expiry...")
    db = _get_db()
    try:
        from sqlalchemy import select
        from app.models.contract import Contract, ContractStatus

        now = datetime.now(timezone.utc)
        alert_threshold = now + timedelta(days=30)

        stmt = select(Contract).where(
            Contract.is_deleted == False,
            Contract.status == ContractStatus.ACTIVE,
            Contract.end_date.isnot(None),
            Contract.end_date >= now,
            Contract.end_date <= alert_threshold,
        )
        contracts = db.execute(stmt).scalars().all()
        count = 0

        for contract in contracts:
            days_left = (contract.end_date - now).days
            admin_email = _get_tenant_admin_email(db, str(contract.tenant_id))
            if not admin_email:
                continue
            send_notification.delay(
                channel="email",
                recipient=admin_email,
                message=(
                    f"Contract Expiry Alert: '{contract.title}' ({contract.contract_number}) "
                    f"expires in {days_left} day(s) on "
                    f"{contract.end_date.strftime('%d %b %Y')}. "
                    f"Please renew or close the contract."
                ),
            )
            count += 1

        logger.info(f"Contract expiry alerts dispatched: {count}")

    except Exception as e:
        logger.error(f"Contract expiry alert task failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_scheduled_reports():
    """
    Email weekly revenue + productivity summary to tenant admins.
    Runs every Monday at 8 AM IST via Celery beat.
    """
    logger.info("Sending scheduled weekly reports...")
    db = _get_db()
    try:
        from sqlalchemy import select, func
        from app.models.tenant import Tenant
        from app.models.billing import Invoice, InvoiceStatus
        from app.models.task import Task, TaskStatus
        from app.models.timesheet import TimeEntry

        now = datetime.now(timezone.utc)
        week_start = now - timedelta(days=7)

        # Get all active tenants
        tenants_stmt = select(Tenant).where(
            Tenant.is_deleted == False,
            Tenant.status == "active",
        )
        tenants = db.execute(tenants_stmt).scalars().all()

        for tenant in tenants:
            admin_email = _get_tenant_admin_email(db, str(tenant.id))
            if not admin_email:
                continue

            # Revenue this week
            rev_stmt = select(func.coalesce(func.sum(Invoice.total_amount), 0)).where(
                Invoice.tenant_id == tenant.id,
                Invoice.is_deleted == False,
                Invoice.status == InvoiceStatus.PAID,
                Invoice.paid_date >= week_start,
            )
            revenue = float(db.execute(rev_stmt).scalar_one() or 0)

            # Tasks completed this week
            tasks_stmt = select(func.count(Task.id)).where(
                Task.tenant_id == tenant.id,
                Task.is_deleted == False,
                Task.status == TaskStatus.COMPLETED,
                Task.updated_at >= week_start,
            )
            tasks_done = db.execute(tasks_stmt).scalar_one() or 0

            # Overdue tasks
            overdue_stmt = select(func.count(Task.id)).where(
                Task.tenant_id == tenant.id,
                Task.is_deleted == False,
                Task.status.notin_([TaskStatus.COMPLETED]),
                Task.due_date < now,
            )
            overdue = db.execute(overdue_stmt).scalar_one() or 0

            # Billable hours this week
            hours_stmt = select(func.coalesce(func.sum(TimeEntry.duration_minutes), 0)).where(
                TimeEntry.tenant_id == tenant.id,
                TimeEntry.is_deleted == False,
                TimeEntry.is_billable == True,
                TimeEntry.started_at >= week_start,
            )
            billable_minutes = db.execute(hours_stmt).scalar_one() or 0
            billable_hours = round(billable_minutes / 60, 1)

            message = (
                f"Weekly Summary for {tenant.name}\n\n"
                f"Period: {week_start.strftime('%d %b')} – {now.strftime('%d %b %Y')}\n\n"
                f"Revenue Collected : ₹{revenue:,.0f}\n"
                f"Tasks Completed   : {tasks_done}\n"
                f"Overdue Tasks     : {overdue}\n"
                f"Billable Hours    : {billable_hours}h\n\n"
                f"Log in to your dashboard for full details."
            )

            send_notification.delay(
                channel="email",
                recipient=admin_email,
                message=message,
            )

        logger.info(f"Scheduled weekly reports sent to {len(tenants)} tenants")

    except Exception as e:
        logger.error(f"Scheduled report task failed: {e}")
    finally:
        db.close()


@celery_app.task
def send_automated_comm_triggers(
    event: str,
    tenant_id: str,
    client_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    extra: dict | None = None,
):
    """
    Event-driven automated communication dispatcher.
    Called directly (not via beat) when business events occur.

    Supported events:
      - task_status_changed   : notify client when task moves to in_review / completed
      - invoice_sent          : notify client when invoice is issued
      - invoice_overdue       : notify client when invoice becomes overdue
      - payment_received      : notify client when payment is confirmed
      - document_shared       : notify client when a document is shared
      - compliance_completed  : notify client when compliance item is marked done
    """
    logger.info(f"Automated comm trigger: event={event} tenant={tenant_id}")
    db = _get_db()
    try:
        from sqlalchemy import select
        import uuid as _uuid

        tenant_uuid = _uuid.UUID(tenant_id)
        extra = extra or {}

        # ── Resolve client contact details ────────────────────────────────────
        client_email: str | None = None
        client_phone: str | None = None
        client_name: str = "Valued Client"

        if client_id:
            from app.models.client import Client
            client = db.get(Client, _uuid.UUID(client_id))
            if client and not client.is_deleted:
                client_email = client.email
                client_phone = client.phone
                client_name = client.display_name

        if not client_email and not client_phone:
            logger.info(f"No contact info for client {client_id}, skipping trigger")
            return

        # ── Build message per event ───────────────────────────────────────────
        message: str | None = None
        subject: str | None = None
        channel = "email" if client_email else "sms"
        recipient = client_email or client_phone

        if event == "task_status_changed":
            new_status = extra.get("new_status", "")
            task_title = extra.get("task_title", "your task")
            if new_status in ("in_review", "completed"):
                subject = f"Task Update: {task_title}"
                message = (
                    f"Dear {client_name},\n\n"
                    f"Your task '{task_title}' has been updated to "
                    f"'{new_status.replace('_', ' ').title()}'.\n\n"
                    f"Log in to your portal to view details."
                )

        elif event == "invoice_sent":
            invoice_number = extra.get("invoice_number", "")
            amount = extra.get("amount", "")
            due_date = extra.get("due_date", "")
            subject = f"Invoice {invoice_number} from your service provider"
            message = (
                f"Dear {client_name},\n\n"
                f"Invoice {invoice_number} of ₹{amount} has been issued.\n"
                f"Due date: {due_date}\n\n"
                f"Log in to your portal to view and pay."
            )

        elif event == "invoice_overdue":
            invoice_number = extra.get("invoice_number", "")
            amount = extra.get("amount", "")
            days_overdue = extra.get("days_overdue", 0)
            subject = f"Overdue Invoice: {invoice_number}"
            message = (
                f"Dear {client_name},\n\n"
                f"Invoice {invoice_number} of ₹{amount} is overdue by {days_overdue} day(s).\n"
                f"Please make the payment at your earliest convenience."
            )

        elif event == "payment_received":
            amount = extra.get("amount", "")
            receipt_number = extra.get("receipt_number", "")
            subject = "Payment Received — Thank You"
            message = (
                f"Dear {client_name},\n\n"
                f"We have received your payment of ₹{amount}.\n"
                f"Receipt: {receipt_number}\n\n"
                f"Thank you for your prompt payment."
            )

        elif event == "document_shared":
            doc_name = extra.get("doc_name", "a document")
            subject = "New Document Shared With You"
            message = (
                f"Dear {client_name},\n\n"
                f"A document '{doc_name}' has been shared with you.\n"
                f"Log in to your portal to download it."
            )

        elif event == "compliance_completed":
            title = extra.get("title", "a compliance item")
            subject = f"Compliance Update: {title}"
            message = (
                f"Dear {client_name},\n\n"
                f"The compliance item '{title}' has been marked as completed.\n"
                f"Log in to your portal to view the updated status."
            )

        elif event == "document_request":
            task_title = extra.get("task_title", "your task")
            checklist = extra.get("checklist", [])
            custom_msg = extra.get("message", "")
            subject = f"Documents Required: {task_title}"
            checklist_text = "\n".join(f"  • {item}" for item in checklist) if checklist else "  • (see portal for details)"
            message = (
                f"Dear {client_name},\n\n"
                f"The following documents are required for '{task_title}':\n\n"
                f"{checklist_text}\n\n"
                + (f"{custom_msg}\n\n" if custom_msg else "")
                + f"Please upload them via your client portal."
            )

        if not message:
            logger.info(f"No message template for event '{event}', skipping")
            return

        # ── Log to CommunicationLog ───────────────────────────────────────────
        try:
            from app.models.communication import CommunicationLog, ChannelType, MessageStatus
            import uuid as _uuid2
            log = CommunicationLog(
                id=_uuid2.uuid4(),
                tenant_id=tenant_uuid,
                channel=ChannelType.EMAIL if channel == "email" else ChannelType.SMS,
                status=MessageStatus.QUEUED,
                recipient_address=recipient,
                subject=subject,
                body=message,
                recipient_client_id=_uuid2.UUID(client_id) if client_id else None,
            )
            db.add(log)
            db.commit()
        except Exception as log_err:
            logger.warning(f"Failed to log automated comm: {log_err}")

        # ── Dispatch ──────────────────────────────────────────────────────────
        send_notification.delay(channel=channel, recipient=recipient, message=message)
        logger.info(f"Automated comm dispatched: event={event} → {recipient}")

    except Exception as e:
        logger.error(f"Automated comm trigger failed: {e}")
    finally:
        db.close()


