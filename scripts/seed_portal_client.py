"""
Seed a demo portal client for testing.
Creates a client + portal user with known credentials.

Usage:
    python scripts/seed_portal_client.py

Login credentials after running:
    Tenant ID : 37eb7e83-d414-4c86-96c4-191a68da42f1
    Email     : client@sharma-ca.com
    Password  : Client@123
"""
import asyncio
import sys
import uuid
sys.path.insert(0, '.')

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import text, select

TENANT_ID = '37eb7e83-d414-4c86-96c4-191a68da42f1'
CLIENT_EMAIL = 'client@sharma-ca.com'
CLIENT_PASSWORD = 'Client@123'
CLIENT_NAME = 'Demo Client (Portal Test)'

async def seed():
    from app.core.security import hash_password
    from app.models.user import User, UserRoleEnum
    from app.models.client import Client, ClientType, ClientStatus

    engine = create_async_engine('postgresql+asyncpg://postgres:1234@localhost:5432/upmp_db')
    Session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with Session() as db:
        # Check if already exists
        r = await db.execute(text(f"SELECT id FROM users WHERE email='{CLIENT_EMAIL}' AND tenant_id='{TENANT_ID}' AND is_deleted=false"))
        existing = r.scalar()
        if existing:
            print(f"Portal user already exists: {CLIENT_EMAIL}")
            print(f"  Tenant ID : {TENANT_ID}")
            print(f"  Email     : {CLIENT_EMAIL}")
            print(f"  Password  : {CLIENT_PASSWORD}")
            await engine.dispose()
            return

        # Create portal user
        portal_user = User(
            id=uuid.uuid4(),
            tenant_id=TENANT_ID,
            full_name=CLIENT_NAME,
            email=CLIENT_EMAIL,
            hashed_password=hash_password(CLIENT_PASSWORD),
            role=UserRoleEnum.CLIENT,
            is_active=True,
            is_verified=True,
        )
        db.add(portal_user)
        await db.flush()

        # Create client record linked to portal user
        client = Client(
            id=uuid.uuid4(),
            tenant_id=TENANT_ID,
            display_name=CLIENT_NAME,
            client_type=ClientType.INDIVIDUAL,
            status=ClientStatus.ACTIVE,
            email=CLIENT_EMAIL,
            phone='+919999999999',
            portal_user_id=portal_user.id,
            portal_enabled=True,
        )
        db.add(client)
        await db.commit()

        print("✅ Portal client seeded successfully!")
        print(f"  Tenant ID : {TENANT_ID}")
        print(f"  Email     : {CLIENT_EMAIL}")
        print(f"  Password  : {CLIENT_PASSWORD}")
        print(f"  Client ID : {client.id}")
        print(f"  User ID   : {portal_user.id}")
        print()
        print("Login at: http://localhost:3000/portal/login")

    await engine.dispose()

asyncio.run(seed())
