import asyncio
from sqlalchemy import text
from database.database import engine

async def main():
    async with engine.connect() as conn:
        result = await conn.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
        ))
        print("NEON BAZASIDAGI JADVALLAR:")
        for row in result:
            print("-", row[0])
    await engine.dispose()

asyncio.run(main())
