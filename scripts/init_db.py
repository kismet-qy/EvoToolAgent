"""独立脚本：初始化数据库并插入 mock 数据。"""
import asyncio
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.storage.database import init_db, async_session
from app.storage.seed import seed_database


async def main():
    print("Creating database tables...")
    await init_db()
    print("Seeding mock data...")
    async with async_session() as db:
        await seed_database(db)
    print("Database initialized successfully!")


if __name__ == "__main__":
    asyncio.run(main())
