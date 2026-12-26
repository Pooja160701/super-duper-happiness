"""Inspect indexed EPA document metadata and chunks."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from regulasense.config import settings


async def main():
    engine = create_async_engine(settings.database_url)

    try:
        async with engine.connect() as connection:
            print("EPA DOCUMENT INSPECTION")
            print("=" * 75)

            result = await connection.execute(
                text("""
                    SELECT
                        d.id,
                        d.title,
                        d.tenant_id,
                        v.version_no,
                        COUNT(c.id) AS chunk_count,
                        MIN(c.page_start) AS first_page,
                        MAX(c.page_end) AS last_page
                    FROM documents d
                    JOIN document_versions v
                        ON v.document_id = d.id
                    LEFT JOIN document_chunks c
                        ON c.document_id = d.id
                        AND c.version_id = v.id
                    WHERE LOWER(d.title) LIKE '%epa%'
                       OR LOWER(d.title) LIKE '%commissioner%'
                       OR LOWER(d.title) LIKE '%letter%'
                    GROUP BY d.id, d.title, d.tenant_id, v.version_no
                    ORDER BY d.title
                """)
            )

            rows = result.mappings().all()

            if not rows:
                print("No matching document titles found.")

            for row in rows:
                print("\nDOCUMENT:", row["title"])
                print("Document ID:", row["id"])
                print("Version:", row["version_no"])
                print("Chunks:", row["chunk_count"])
                print("Pages:", row["first_page"], "-", row["last_page"])

                chunks = await connection.execute(
                    text("""
                        SELECT
                            c.id,
                            c.page_start,
                            c.page_end,
                            LEFT(c.content, 1200) AS content,
                            c.embedding IS NOT NULL AS has_embedding
                        FROM document_chunks c
                        WHERE c.document_id = :document_id
                        ORDER BY c.page_start, c.chunk_no
                        LIMIT 5
                    """),
                    {"document_id": row["id"]},
                )

                for chunk in chunks.mappings():
                    print("\n  CHUNK PAGE:", chunk["page_start"])
                    print("  Embedded:", chunk["has_embedding"])
                    print("  Content:", chunk["content"])

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
