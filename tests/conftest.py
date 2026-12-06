import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BOT_TOKEN", "123456:TEST_TOKEN_FOR_TESTS")
os.environ["DATABASE_URL"] = "sqlite+aiosqlite:///./test_animedya.db"
os.environ["ADMIN_IDS"] = "1"

import pytest  # noqa: E402


@pytest.fixture
async def session():
    from database.database import Session, engine, init_db
    from database.models import Base
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await init_db()
    async with Session() as s:
        yield s
    await engine.dispose()
    Path("test_animedya.db").unlink(missing_ok=True)
