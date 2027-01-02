import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from regulasense.config import settings


async def main():
    engine = create_async_engine(settings.database_url)

    try:
        async with engine.connect() as connection:
            result = await connection.execute(text("SELECT current_database(), current_user"))
            database, user = result.one()

            print("Database connection successful")
            print(f"Database: {database}")
            print(f"User: {user}")
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())