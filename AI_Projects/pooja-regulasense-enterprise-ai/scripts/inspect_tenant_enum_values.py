import asyncio
import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from regulasense.config import settings


async def main():
    engine = create_async_engine(settings.database_url)

    async with engine.connect() as conn:
        # Inspect actual CHECK constraints.
        query = text("""
            SELECT
                tc.table_name,
                tc.constraint_name,
                cc.check_clause
            FROM information_schema.table_constraints tc
            JOIN information_schema.check_constraints cc
              ON cc.constraint_name = tc.constraint_name
             AND cc.constraint_schema = tc.constraint_schema
            WHERE tc.table_schema = 'public'
              AND tc.table_name IN (
                  'tenants', 'users', 'memberships', 'documents'
              )
              AND tc.constraint_type = 'CHECK'
            ORDER BY tc.table_name, tc.constraint_name;
        """)

        rows = (await conn.execute(query)).mappings().all()
        print("CHECK CONSTRAINTS:")
        print(json.dumps([dict(row) for row in rows], indent=2))

        # Inspect existing values without modifying records.
        for table, column in [
            ("tenants", "status"),
            ("users", "status"),
            ("memberships", "status"),
            ("memberships", "role"),
            ("documents", "classification"),
        ]:
            result = await conn.execute(
                text(f'SELECT DISTINCT "{column}" FROM "{table}"')
            )
            print(f"{table}.{column}: {result.scalars().all()}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
