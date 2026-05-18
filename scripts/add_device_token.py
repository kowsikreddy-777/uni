"""
Add device_token column to users table.
Run: python scripts/add_device_token.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from app.db.session import SessionLocal

def run():
    db = SessionLocal()
    try:
        db.execute(text("""
            ALTER TABLE users
            ADD COLUMN IF NOT EXISTS device_token VARCHAR(500);
        """))
        db.commit()
        print("[✓] device_token column added to users table")
    except Exception as e:
        db.rollback()
        print(f"[ERROR] {e}")
    finally:
        db.close()

if __name__ == "__main__":
    run()
