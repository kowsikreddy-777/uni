
```bash
# Create environment
conda create -n upmp_env python=3.11 -y
conda activate upmp_env
pip install -r requirements.txt

cp .env.example .env
# Edit .env — minimum required:
# DATABASE_URL=postgresql://postgres:1234@localhost:5432/upmp_db
# SECRET_KEY=any-random-string-32-chars-minimum
# REDIS_URL=redis://localhost:6379/0

# Database
psql -U postgres -c "CREATE DATABASE upmp_db;"
alembic upgrade head          # applies all migrations including z3a4b5c6d7e8
python scripts/add_deleted_at_columns.py   # add missing columns if needed
python script.py                           # seed all demo data

# Start
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```