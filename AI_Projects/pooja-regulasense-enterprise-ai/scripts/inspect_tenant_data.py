"""Read-only inspection of tenant, document and chunk distribution."""

import asyncio
import json

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from regulasense.config import settings


QUERY = text("""
    SELECT
        t.id AS tenant_id,
        COUNT(DISTINCT d.id) AS document_count,
        COUNT(DISTINCT c.id) AS chunk_count,
        COUNT(DISTINCT CASE
            WHEN c.id IS NOT NULL AND c.embedding IS NOT NULL
            THEN c.id
        END) AS embedded_chunk_count
    FROM tenants t
    LEFT JOIN documents d
        ON d.tenant_id = t.id
    LEFT JOIN document_chunks c
        ON c.document_id = d.id
       AND c.tenant_id = t.id
    GROUP BY t.id
    ORDER BY t.id
""")


async def main():
    engine = create_async_engine(settings.database_url)

    try:
        async with engine.connect() as connection:
            result = await connection.execute(QUERY)
            rows = [dict(row) for row in result.mappings().all()]

            print(json.dumps({
                "tenant_count": len(rows),
                "tenants": [
                    {
                        key: str(value) if key == "tenant_id" else value
                        for key, value in row.items()
                    }
                    for row in rows
                ],
                "two_tenants_with_documents": sum(
                    row["document_count"] > 0 for row in rows
                ) >= 2,
                "two_tenants_with_chunks": sum(
                    row["chunk_count"] > 0 for row in rows
                ) >= 2,
            }, indent=2))

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
