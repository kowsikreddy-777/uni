import asyncpg, asyncio

async def check():
    conn = await asyncpg.connect('postgresql://postgres:1234@localhost:5432/upmp_db')
    tables = await conn.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")
    print("Tables:", [r['tablename'] for r in tables])
    # Check users columns
    cols = await conn.fetch("SELECT column_name FROM information_schema.columns WHERE table_name='users' ORDER BY column_name")
    print("Users columns:", [r['column_name'] for r in cols])
    await conn.close()

asyncio.run(check())
