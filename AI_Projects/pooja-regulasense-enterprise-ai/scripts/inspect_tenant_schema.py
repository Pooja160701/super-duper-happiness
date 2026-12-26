"""Read-only PostgreSQL schema inspection for tenant-isolation fixtures."""

import asyncio
import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from regulasense.config import settings


QUERY = text("""
SELECT
    table_name,
    column_name,
    data_type,
    is_nullable,
    column_default
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name IN (
      'tenants',
      'documents',
      'document_versions',
      'document_chunks',
      'users',
      'memberships'
  )
ORDER BY table_name, ordinal_position
""")


async def main():
    engine = create_async_engine(settings.database_url)

    try:
        async with engine.connect() as connection:
            result = await connection.execute(QUERY)
            rows = [dict(row) for row in result.mappings().all()]
            print(json.dumps(rows, indent=2, default=str))
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
