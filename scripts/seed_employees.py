"""
Seed employees from Employee_Register.xlsx into the database.

Usage:
    python scripts/seed_employees.py --tenant-id <UUID> [--xlsx Employee_Register.xlsx]

The script:
  - Reads SN, Employee Code, Employee Name, Team Lead from the xlsx
  - Maps Team Lead names to manager role
  - Creates users with role=employee (or manager if they appear as a Team Lead)
  - Skips duplicates (by full_name + tenant_id)
  - Generates a default password: EmpCode@123 (e.g. LEV029@123)
  - Prints a summary at the end

Requirements:
    pip install openpyxl asyncpg sqlalchemy[asyncio] passlib[bcrypt]
"""

import asyncio
import argparse
import sys
import os

# Allow running from project root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.models.user import User, UserRoleEnum


# ── Data from Employee_Register.xlsx ─────────────────────────────────────────
# Columns: SN | Employee Code | Employee Name | Team Lead

DEPARTMENTS = [
    "Engineering", "Finance", "Operations", "HR", "Sales",
    "Marketing", "Legal", "Compliance", "Accounts", "IT",
]

DESIGNATIONS = [
    "Software Engineer", "Senior Engineer", "Team Lead", "Manager",
    "Analyst", "Senior Analyst", "Associate", "Consultant",
    "Senior Consultant", "Executive",
]


def load_xlsx(path: str) -> list[dict]:
    wb = openpyxl.load_workbook(path)
    ws = wb.active
    rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        sn, emp_code, emp_name, team_lead = row
        if not emp_name:
            continue
        rows.append({
            "sn": sn,
            "emp_code": str(emp_code).strip() if emp_code else "",
            "full_name": str(emp_name).strip(),
            "team_lead": str(team_lead).strip() if team_lead else None,
        })
    return rows


def determine_roles(rows: list[dict]) -> dict[str, str]:
    """
    Returns {full_name_normalized: role}
    Anyone who appears as a Team Lead gets 'manager', rest get 'employee'.
    """
    team_leads = set()
    for r in rows:
        if r["team_lead"]:
            team_leads.add(r["team_lead"].lower().strip())

    roles = {}
    for r in rows:
        name_lower = r["full_name"].lower().strip()
        roles[r["full_name"]] = "manager" if name_lower in team_leads else "employee"
    return roles


async def seed(tenant_id: str, xlsx_path: str, dry_run: bool = False):
    rows = load_xlsx(xlsx_path)
    role_map = determine_roles(rows)

    print(f"\n📋 Loaded {len(rows)} employees from {xlsx_path}")
    print(f"   Managers (team leads): {sum(1 for v in role_map.values() if v == 'manager')}")
    print(f"   Employees: {sum(1 for v in role_map.values() if v == 'employee')}")

    if dry_run:
        print("\n[DRY RUN] Would create:")
        for r in rows:
            role = role_map[r["full_name"]]
            print(f"  [{role:8}] {r['emp_code']:8} | {r['full_name']}")
        return

    engine = create_async_engine(
        settings.DATABASE_URL.replace("postgresql://", "postgresql+asyncpg://"),
        echo=False,
    )
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    created = 0
    skipped = 0
    errors = []

    async with async_session() as db:
        for i, row in enumerate(rows):
            try:
                full_name = row["full_name"]
                emp_code = row["emp_code"]
                role = role_map[full_name]

                # Check duplicate by full_name + tenant
                stmt = select(User).where(
                    User.full_name == full_name,
                    User.tenant_id == tenant_id,
                    User.is_deleted == False,
                )
                existing = (await db.execute(stmt)).scalar_one_or_none()
                if existing:
                    skipped += 1
                    continue

                # Generate email from emp_code
                email = f"{emp_code.lower()}@company.internal"

                # Assign department/designation deterministically
                dept = DEPARTMENTS[i % len(DEPARTMENTS)]
                desig = "Team Lead" if role == "manager" else DESIGNATIONS[i % len(DESIGNATIONS)]

                # Password: EmpCode@123
                password = f"{emp_code}@123"

                user = User(
                    tenant_id=tenant_id,
                    full_name=full_name,
                    email=email,
                    role=role,
                    department=dept,
                    designation=desig,
                    hashed_password=hash_password(password),
                    is_active=True,
                    is_verified=True,
                )
                db.add(user)
                created += 1

                if created % 10 == 0:
                    await db.flush()
                    print(f"  ✓ {created} created so far…")

            except Exception as e:
                errors.append(f"{row['full_name']}: {e}")

        await db.commit()

    await engine.dispose()

    print(f"\n✅ Done!")
    print(f"   Created : {created}")
    print(f"   Skipped : {skipped} (already exist)")
    if errors:
        print(f"   Errors  : {len(errors)}")
        for e in errors:
            print(f"     ✗ {e}")

    print(f"\n🔑 Default passwords: <EmpCode>@123  (e.g. LEV029@123)")
    print(f"   Change them after first login!\n")


def main():
    parser = argparse.ArgumentParser(description="Seed employees from Excel into UPMP database")
    parser.add_argument("--tenant-id", required=True, help="Tenant UUID to seed into")
    parser.add_argument("--xlsx", default="Employee_Register.xlsx", help="Path to xlsx file")
    parser.add_argument("--dry-run", action="store_true", help="Preview without writing to DB")
    args = parser.parse_args()

    asyncio.run(seed(
        tenant_id=args.tenant_id,
        xlsx_path=args.xlsx,
        dry_run=args.dry_run,
    ))


if __name__ == "__main__":
    main()
