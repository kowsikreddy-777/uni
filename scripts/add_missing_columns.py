"""Add all missing columns from audit fixes."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.db.session import sync_engine
from sqlalchemy import text

migrations = [
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS password_reset_token VARCHAR(255)",
    "ALTER TABLE users ADD COLUMN IF NOT EXISTS device_token VARCHAR(500)",
    # Ensure tenant columns exist
    "ALTER TABLE tenants ADD COLUMN IF NOT EXISTS email VARCHAR(255)",
    "ALTER TABLE tenants ADD COLUMN IF NOT EXISTS phone VARCHAR(50)",
    "ALTER TABLE tenants ADD COLUMN IF NOT EXISTS address TEXT",
    "ALTER TABLE tenants ADD COLUMN IF NOT EXISTS gstin VARCHAR(50)",
]

with sync_engine.connect() as conn:
    for sql in migrations:
        try:
            conn.execute(text(sql))
            print(f"OK: {sql[:60]}...")
        except Exception as e:
            print(f"SKIP: {e}")
    conn.commit()
    print("\nAll done.")
