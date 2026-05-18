"""Create chat_messages and client_activity_logs tables directly."""
import asyncio, sys
sys.path.insert(0, '.')
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy import text

async def create():
    engine = create_async_engine('postgresql+asyncpg://postgres:1234@localhost:5432/upmp_db')
    async with engine.begin() as conn:
        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
                client_id UUID NOT NULL REFERENCES clients(id),
                sender_type VARCHAR(20) NOT NULL,
                sender_id UUID NOT NULL REFERENCES users(id),
                message TEXT NOT NULL,
                is_read BOOLEAN NOT NULL DEFAULT false,
                read_at TIMESTAMPTZ,
                is_deleted BOOLEAN NOT NULL DEFAULT false,
                deleted_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_tenant_id ON chat_messages(tenant_id)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_client_id ON chat_messages(client_id)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_chat_messages_sender_id ON chat_messages(sender_id)"))

        await conn.execute(text("""
            CREATE TABLE IF NOT EXISTS client_activity_logs (
                id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                tenant_id UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
                client_id UUID NOT NULL REFERENCES clients(id),
                user_id UUID REFERENCES users(id),
                action VARCHAR(200) NOT NULL,
                resource_type VARCHAR(100),
                resource_id VARCHAR(100),
                ip_address VARCHAR(50),
                extra_data TEXT,
                is_deleted BOOLEAN NOT NULL DEFAULT false,
                deleted_at TIMESTAMPTZ,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
        """))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_client_activity_logs_tenant_id ON client_activity_logs(tenant_id)"))
        await conn.execute(text("CREATE INDEX IF NOT EXISTS ix_client_activity_logs_client_id ON client_activity_logs(client_id)"))

    print("✅ Tables created: chat_messages, client_activity_logs")
    await engine.dispose()

asyncio.run(create())
