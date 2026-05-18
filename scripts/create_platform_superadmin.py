"""
Create a single Platform Super Admin who can access ALL firms/tenants.
This is the one true super admin for the entire platform.

Usage:
    python scripts/create_platform_superadmin.py

Credentials:
    Tenant ID : a0000000-0000-0000-0000-000000000001
    Email     : superadmin@platform.com
    Password  : SuperAdmin@123
"""
import sys, uuid, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from passlib.context import CryptContext
from sqlalchemy.orm import Session
from app.db.session import SessionLocal
from app.models.tenant import Tenant, IndustryType, TenantStatus
from app.models.user import User, UserRoleEnum

PLATFORM_TENANT_ID = uuid.UUID("a0000000-0000-0000-0000-000000000001")
PLATFORM_ADMIN_ID  = uuid.UUID("a0000000-0000-0000-0000-000000000002")

pwd_ctx = CryptContext(schemes=["bcrypt"], deprecated="auto")

def run():
    db: Session = SessionLocal()
    try:
        # Check if already exists
        existing = db.query(Tenant).filter(Tenant.id == PLATFORM_TENANT_ID).first()
        if existing:
            print(f"✅ Platform tenant already exists: {existing.name}")
            user = db.query(User).filter(User.tenant_id == PLATFORM_TENANT_ID, User.role == UserRoleEnum.SUPER_ADMIN).first()
            if user:
                print(f"✅ Platform super admin already exists: {user.email}")
            return

        # Create platform tenant
        tenant = Tenant(
            id=PLATFORM_TENANT_ID,
            name="Platform Administration",
            slug="platform-admin",
            domain="platform.com",
            industry=IndustryType.CA,
            status=TenantStatus.ACTIVE,
            subscription_plan="enterprise",
            max_users=999,
        )
        db.add(tenant)
        db.flush()

        # Create platform super admin user
        admin = User(
            id=PLATFORM_ADMIN_ID,
            tenant_id=PLATFORM_TENANT_ID,
            full_name="Platform Super Admin",
            email="superadmin@platform.com",
            hashed_password=pwd_ctx.hash("SuperAdmin@123"),
            role=UserRoleEnum.SUPER_ADMIN,
            is_active=True,
            designation="Platform Administrator",
        )
        db.add(admin)
        db.commit()

        print("=" * 60)
        print("✅ Platform Super Admin created successfully!")
        print("=" * 60)
        print(f"  Tenant ID : {PLATFORM_TENANT_ID}")
        print(f"  Email     : superadmin@platform.com")
        print(f"  Password  : SuperAdmin@123")
        print("=" * 60)
        print("This account can access ALL firms via the Super Admin panel.")

    except Exception as e:
        db.rollback()
        print(f"❌ Error: {e}")
        raise
    finally:
        db.close()

if __name__ == "__main__":
    run()
