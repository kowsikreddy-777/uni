"""Add marketing vertical tables: campaigns, content_items, media_plans, brand_assets

Revision ID: x1y2z3a4b5c6
Revises: fc08a04f25db
Create Date: 2026-04-04
"""
from alembic import op
import sqlalchemy as sa

revision = 'x1y2z3a4b5c6'
down_revision = 'fc08a04f25db'
branch_labels = None
depends_on = None

def upgrade() -> None:
    # Using op.execute for mission-critical reliability where standard Alembic
    # syntax tripped on specific PostgreSQL foreign key uniqueness validation
    op.execute("""
        CREATE TABLE IF NOT EXISTS campaigns (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id),
            name VARCHAR(255) NOT NULL,
            client_id UUID REFERENCES clients(id),
            description TEXT,
            campaign_type VARCHAR(100),
            status VARCHAR(50) DEFAULT 'planning' NOT NULL,
            start_date TIMESTAMP WITH TIME ZONE,
            end_date TIMESTAMP WITH TIME ZONE,
            budget NUMERIC(12,2),
            spent NUMERIC(12,2) DEFAULT 0 NOT NULL,
            target_audience VARCHAR(500),
            goals TEXT,
            created_by UUID NOT NULL REFERENCES users(id),
            assigned_to UUID REFERENCES users(id),
            is_deleted BOOLEAN DEFAULT FALSE NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_campaigns_tenant_id ON campaigns (tenant_id)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campaigns_status ON campaigns (status)")
    op.execute("CREATE INDEX IF NOT EXISTS ix_campaigns_name ON campaigns (name)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS content_items (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id),
            campaign_id UUID REFERENCES campaigns(id),
            title VARCHAR(255) NOT NULL,
            content_type VARCHAR(100),
            platform VARCHAR(100),
            body TEXT,
            media_url VARCHAR(1000),
            status VARCHAR(50) DEFAULT 'draft' NOT NULL,
            scheduled_publish_at TIMESTAMP WITH TIME ZONE,
            published_at TIMESTAMP WITH TIME ZONE,
            created_by UUID NOT NULL REFERENCES users(id),
            reviewed_by UUID REFERENCES users(id),
            review_notes TEXT,
            is_deleted BOOLEAN DEFAULT FALSE NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
        )
    """)
    op.execute("CREATE INDEX IF NOT EXISTS ix_content_items_campaign_id ON content_items (campaign_id)")

    op.execute("""
        CREATE TABLE IF NOT EXISTS media_plans (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id),
            campaign_id UUID REFERENCES campaigns(id),
            client_id UUID REFERENCES clients(id),
            title VARCHAR(255) NOT NULL,
            channel VARCHAR(100) NOT NULL,
            platform VARCHAR(100),
            start_date TIMESTAMP WITH TIME ZONE,
            end_date TIMESTAMP WITH TIME ZONE,
            budget NUMERIC(12,2),
            spent NUMERIC(12,2) DEFAULT 0 NOT NULL,
            impressions_target INTEGER,
            actual_impressions INTEGER,
            reach_target INTEGER,
            actual_reach INTEGER,
            status VARCHAR(50) DEFAULT 'planning' NOT NULL,
            notes TEXT,
            created_by UUID NOT NULL REFERENCES users(id),
            is_deleted BOOLEAN DEFAULT FALSE NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
        )
    """)

    op.execute("""
        CREATE TABLE IF NOT EXISTS brand_assets (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            tenant_id UUID NOT NULL REFERENCES tenants(id),
            client_id UUID REFERENCES clients(id),
            name VARCHAR(255) NOT NULL,
            asset_type VARCHAR(100) NOT NULL,
            file_url VARCHAR(1000),
            description TEXT,
            tags VARCHAR(500),
            version VARCHAR(50),
            created_by UUID NOT NULL REFERENCES users(id),
            is_deleted BOOLEAN DEFAULT FALSE NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW() NOT NULL
        )
    """)
    
    op.execute(
        "CREATE INDEX IF NOT EXISTS idx_campaigns_fts "
        "ON campaigns USING gin(to_tsvector('english', "
        "coalesce(name,'') || ' ' || coalesce(description,'')))"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS brand_assets CASCADE")
    op.execute("DROP TABLE IF EXISTS media_plans CASCADE")
    op.execute("DROP TABLE IF EXISTS content_items CASCADE")
    op.execute("DROP TABLE IF EXISTS campaigns CASCADE")
