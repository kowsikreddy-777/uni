"""add todos and missing tables

Revision ID: l2g3h4i5j6k7
Revises: k1f2g3h4i5j6
Create Date: 2026-03-25 00:01:00.000000

"""
from alembic import op

revision = 'l2g3h4i5j6k7'
down_revision = 'k1f2g3h4i5j6'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS todos (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            title VARCHAR(500) NOT NULL,
            description TEXT,
            is_completed BOOLEAN NOT NULL DEFAULT false,
            completed_at TIMESTAMPTZ,
            due_date TIMESTAMPTZ,
            repeat_rule VARCHAR(20) NOT NULL DEFAULT 'none',
            category VARCHAR(100),
            assigned_to UUID REFERENCES users(id) ON DELETE SET NULL,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            priority VARCHAR(20) NOT NULL DEFAULT 'medium',
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_todos_tenant_id ON todos(tenant_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_todos_due_date ON todos(due_date)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_todos_assigned_to ON todos(assigned_to)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS task_audit_logs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            user_id UUID REFERENCES users(id) ON DELETE SET NULL,
            action VARCHAR(100) NOT NULL,
            field_name VARCHAR(100),
            old_value TEXT,
            new_value TEXT,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_task_audit_logs_tenant_id ON task_audit_logs(tenant_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_task_audit_logs_task_id ON task_audit_logs(task_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS task_custom_fields (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            field_type VARCHAR(50) NOT NULL DEFAULT 'text',
            options JSONB,
            is_required BOOLEAN NOT NULL DEFAULT false,
            sort_order INTEGER NOT NULL DEFAULT 0,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_task_custom_fields_tenant_id ON task_custom_fields(tenant_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS task_custom_field_values (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            task_id UUID NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
            field_id UUID NOT NULL REFERENCES task_custom_fields(id) ON DELETE CASCADE,
            value TEXT,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_task_custom_field_values_tenant_id ON task_custom_field_values(tenant_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_task_custom_field_values_task_id ON task_custom_field_values(task_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS sprint_boards (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            client_id UUID REFERENCES clients(id) ON DELETE SET NULL,
            goal VARCHAR(1000),
            status VARCHAR(20) NOT NULL DEFAULT 'planning',
            start_date TIMESTAMPTZ,
            end_date TIMESTAMPTZ,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_sprint_boards_tenant_id ON sprint_boards(tenant_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS bug_reports (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            title VARCHAR(500) NOT NULL,
            description TEXT,
            severity VARCHAR(20) NOT NULL DEFAULT 'medium',
            status VARCHAR(30) NOT NULL DEFAULT 'todo',
            client_id UUID REFERENCES clients(id) ON DELETE SET NULL,
            sprint_id UUID REFERENCES sprint_boards(id) ON DELETE SET NULL,
            reported_by UUID REFERENCES users(id) ON DELETE SET NULL,
            assigned_to UUID REFERENCES users(id) ON DELETE SET NULL,
            steps_to_reproduce TEXT,
            expected_behavior TEXT,
            actual_behavior TEXT,
            resolved_at TIMESTAMPTZ,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_bug_reports_tenant_id ON bug_reports(tenant_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS sla_configs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            client_id UUID REFERENCES clients(id) ON DELETE SET NULL,
            priority VARCHAR(20) NOT NULL DEFAULT 'medium',
            response_time_hours INTEGER NOT NULL DEFAULT 4,
            resolution_time_hours INTEGER NOT NULL DEFAULT 24,
            is_active BOOLEAN NOT NULL DEFAULT true,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_sla_configs_tenant_id ON sla_configs(tenant_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS billing_entities (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL,
            gstin VARCHAR(20),
            address TEXT,
            city VARCHAR(100),
            state VARCHAR(100),
            pincode VARCHAR(10),
            email VARCHAR(255),
            phone VARCHAR(20),
            is_default BOOLEAN NOT NULL DEFAULT false,
            bank_name VARCHAR(255),
            bank_account VARCHAR(50),
            bank_ifsc VARCHAR(20),
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_billing_entities_tenant_id ON billing_entities(tenant_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS proformas (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            proforma_number VARCHAR(50) NOT NULL,
            client_id UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
            status VARCHAR(20) NOT NULL DEFAULT 'draft',
            line_items JSONB,
            subtotal NUMERIC(12,2) DEFAULT 0,
            tax_amount NUMERIC(12,2) DEFAULT 0,
            total_amount NUMERIC(12,2) DEFAULT 0,
            currency VARCHAR(10) DEFAULT 'INR',
            issue_date TIMESTAMPTZ,
            valid_until TIMESTAMPTZ,
            notes TEXT,
            converted_invoice_id UUID REFERENCES invoices(id) ON DELETE SET NULL,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_proformas_tenant_id ON proformas(tenant_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS payment_reminder_configs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            name VARCHAR(255) NOT NULL DEFAULT 'Default Reminder',
            interval_days INTEGER NOT NULL DEFAULT 7,
            channel VARCHAR(20) NOT NULL DEFAULT 'email',
            message_template TEXT,
            is_active BOOLEAN NOT NULL DEFAULT true,
            send_payment_link BOOLEAN NOT NULL DEFAULT true,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_payment_reminder_configs_tenant_id ON payment_reminder_configs(tenant_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS milestones (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
            contract_id UUID REFERENCES contracts(id) ON DELETE SET NULL,
            client_id UUID NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
            title VARCHAR(255) NOT NULL,
            description TEXT,
            amount NUMERIC(12,2) NOT NULL,
            currency VARCHAR(10) DEFAULT 'INR',
            due_date TIMESTAMPTZ,
            completed_at TIMESTAMPTZ,
            status VARCHAR(20) NOT NULL DEFAULT 'pending',
            invoice_id UUID REFERENCES invoices(id) ON DELETE SET NULL,
            created_by UUID REFERENCES users(id) ON DELETE SET NULL,
            is_deleted BOOLEAN NOT NULL DEFAULT false,
            deleted_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_milestones_tenant_id ON milestones(tenant_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS milestones")
    op.execute("DROP TABLE IF EXISTS payment_reminder_configs")
    op.execute("DROP TABLE IF EXISTS proformas")
    op.execute("DROP TABLE IF EXISTS billing_entities")
    op.execute("DROP TABLE IF EXISTS sla_configs")
    op.execute("DROP TABLE IF EXISTS bug_reports")
    op.execute("DROP TABLE IF EXISTS sprint_boards")
    op.execute("DROP TABLE IF EXISTS task_custom_field_values")
    op.execute("DROP TABLE IF EXISTS task_custom_fields")
    op.execute("DROP TABLE IF EXISTS task_audit_logs")
    op.execute("DROP TABLE IF EXISTS todos")
