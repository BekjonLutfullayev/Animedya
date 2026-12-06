import asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from config import settings

async def main():
    print("Neon PostgreSQL bilan bog'lanish tekshirilmoqda...")
    engine = create_async_engine(
        settings.DATABASE_URL,
        connect_args={"ssl": True},
        pool_pre_ping=True
    )
    try:
        async with engine.connect() as conn:
            result = await conn.execute(text("SELECT version()"))
            print("\nNEON POSTGRESQL ULANDI!")
            print(result.scalar())
    except Exception as e:
        print("\nULANISHDA XATOLIK:")
        print(type(e).__name__, str(e))
    finally:
        await engine.dispose()

if __name__ == "__main__":
    asyncio.run(main())
