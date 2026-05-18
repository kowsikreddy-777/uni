"""
Migration script for industry-specific tables added in SOW Gap Analysis Round 2.
New tables: sprint_boards, bug_reports, sla_configs, milestones, dsc_records,
            board_meetings, case_stages, job_postings, candidates, interview_schedules,
            campaigns, content_items
"""
import sys
from sqlalchemy import create_engine, text, inspect

DATABASE_URL = "postgresql://postgres:1234@localhost:5432/upmp_db"

# Import all models to register them
from app.db.base import BaseModel
import app.models  # noqa — triggers all model imports

engine = create_engine(DATABASE_URL)

NEW_TABLES = [
    "sprint_boards",
    "bug_reports",
    "sla_configs",
    "milestones",
    "dsc_records",
    "board_meetings",
    "case_stages",
    "job_postings",
    "candidates",
    "interview_schedules",
    "campaigns",
    "content_items",
]


def migrate():
    inspector = inspect(engine)
    existing = inspector.get_table_names()

    to_create = [t for t in NEW_TABLES if t not in existing]
    already_exist = [t for t in NEW_TABLES if t in existing]

    if already_exist:
        print(f"Already exist: {already_exist}")

    if not to_create:
        print("All new tables already exist. Nothing to do.")
        return

    print(f"Creating tables: {to_create}")
    BaseModel.metadata.create_all(engine, checkfirst=True)
    print("Migration complete.")

    # Verify
    inspector2 = inspect(engine)
    after = inspector2.get_table_names()
    for t in to_create:
        status = "OK" if t in after else "MISSING"
        print(f"  {t}: {status}")


if __name__ == "__main__":
    migrate()
