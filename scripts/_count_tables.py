import sys; sys.path.insert(0,'.')
import app.models
from app.db.base import Base
tables = sorted(Base.metadata.tables.keys())
print(f"Total tables: {len(tables)}")
for t in tables:
    print(f"  {t}")
