"""
Fetch tenant IDs and print all seeded login credentials.
Run while uvicorn is running: python get_credentials.py
"""
import asyncio
import httpx

async def main():
    async with httpx.AsyncClient(base_url="http://localhost:8000") as c:
        h = await c.get("/health")
        print(f"Server: {h.json()['message']}\n")

    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

    from app.db.session import SessionLocal
    from app.models.tenant import Tenant
    from app.models.user import User, UserRoleEnum

    db = SessionLocal()
    tenants = db.query(Tenant).filter(Tenant.is_deleted == False).order_by(Tenant.name).all()

    print("=" * 70)
    print("  CREDENTIALS — paste into Swagger /api/v1/auth/login")
    print("  All passwords: Password@123")
    print("=" * 70)

    ROLE_ORDER = [
        (UserRoleEnum.SUPER_ADMIN, "SUPER_ADMIN"),
        (UserRoleEnum.ADMIN,       "ADMIN      "),
        (UserRoleEnum.MANAGER,     "MANAGER    "),
        (UserRoleEnum.EMPLOYEE,    "EMPLOYEE   "),
    ]

    for t in tenants:
        print(f"\nTenant  : {t.name}  [{t.industry.value}]")
        print(f"  tenant_id : {t.id}")
        for role_enum, label in ROLE_ORDER:
            user = db.query(User).filter(
                User.tenant_id == t.id,
                User.role == role_enum,
                User.is_deleted == False,
            ).first()
            if user:
                print(f"  {label} : {user.email}")

        # Show first employee explicitly
        emp = db.query(User).filter(
            User.tenant_id == t.id,
            User.role == UserRoleEnum.EMPLOYEE,
            User.is_deleted == False,
        ).first()
        if emp:
            print(f"  EMPLOYEE    : {emp.email}  (also emp1–emp6@{t.slug}.com)")

    print("\n" + "=" * 70)
    print("  CLIENT portal users login via OTP — POST /api/v1/auth/otp/request")
    print("=" * 70)
    db.close()

asyncio.run(main())
