import asyncpg, asyncio

async def check():
    conn = await asyncpg.connect('postgresql://postgres:1234@localhost:5432/upmp_db')
    cols = await conn.fetch("SELECT column_name FROM information_schema.columns WHERE table_name='tenants' ORDER BY column_name")
    print('Tenants columns:', [r['column_name'] for r in cols])
    await conn.close()

asyncio.run(check())
