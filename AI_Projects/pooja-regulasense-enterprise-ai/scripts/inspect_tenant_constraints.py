import asyncio
import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from regulasense.config import settings


async def main():
    engine = create_async_engine(settings.database_url)

    query = text("""
        SELECT
            tc.table_name,
            tc.constraint_name,
            tc.constraint_type,
            kcu.column_name,
            ccu.table_name AS foreign_table_name,
            ccu.column_name AS foreign_column_name
        FROM information_schema.table_constraints tc
        LEFT JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
         AND tc.constraint_schema = kcu.constraint_schema
        LEFT JOIN information_schema.constraint_column_usage ccu
          ON tc.constraint_name = ccu.constraint_name
         AND tc.constraint_schema = ccu.constraint_schema
        WHERE tc.table_schema = 'public'
          AND tc.table_name IN (
              'tenants',
              'users',
              'memberships',
              'documents',
              'document_versions',
              'document_chunks'
          )
        ORDER BY tc.table_name, tc.constraint_type, tc.constraint_name;
    """)

    async with engine.connect() as conn:
        rows = (await conn.execute(query)).mappings().all()
        print(json.dumps([dict(row) for row in rows], indent=2, default=str))

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
