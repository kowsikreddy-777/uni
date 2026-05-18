import asyncio
import asyncpg

async def check():
    conn = await asyncpg.connect('postgresql://postgres:1234@localhost:5432/upmp_db')
    rows = await conn.fetch(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name='tenant_integrations' ORDER BY ordinal_position"
    )
    if rows:
        print(f"✅ tenant_integrations exists with {len(rows)} columns:")
        for r in rows:
            print(f"   - {r['column_name']}")
    else:
        print("❌ tenant_integrations table NOT found")
    await conn.close()

asyncio.run(check())
