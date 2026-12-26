"""Check whether EPA chunks enter the global vector candidate pool."""

import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from regulasense.config import settings
from regulasense.embeddings import embed_query

QUERY = "Summarize the letter's purpose, recipient and requested action."

EPA_ID = "a9941a6e-7ead-4e5f-9558-0152b3f7c8ba"


async def main():
    engine = create_async_engine(settings.database_url)

    try:
        vector = await embed_query(QUERY)

        if not vector:
            print("Query embedding unavailable.")
            return

        vector_string = "[" + ",".join(
            str(float(value)) for value in vector
        ) + "]"

        async with engine.connect() as conn:
            print("GLOBAL VECTOR CANDIDATES")
            print("=" * 75)

            result = await conn.execute(
                text("""
                    SELECT
                        d.title,
                        c.id,
                        c.page_start,
                        c.embedding <=> CAST(:embedding AS vector)
                            AS distance,
                        CASE
                            WHEN d.id = CAST(:epa_id AS uuid)
                            THEN 'EPA'
                            ELSE 'OTHER'
                        END AS document_group,
                        LEFT(c.content, 350) AS excerpt
                    FROM document_chunks c
                    JOIN documents d ON d.id = c.document_id
                    WHERE c.tenant_id = d.tenant_id
                      AND c.embedding IS NOT NULL
                    ORDER BY c.embedding <=> CAST(:embedding AS vector)
                    LIMIT 30
                """),
                {
                    "embedding": vector_string,
                    "epa_id": EPA_ID,
                },
            )

            rows = result.mappings().all()

            for index, row in enumerate(rows, 1):
                print(
                    f"\n{index}. [{row['document_group']}] "
                    f"Page {row['page_start']} "
                    f"Distance={row['distance']:.5f}"
                )
                print("Document:", row["title"])
                print("Excerpt:", row["excerpt"])

            epa_positions = [
                index
                for index, row in enumerate(rows, 1)
                if row["document_group"] == "EPA"
            ]

            print("\nSUMMARY")
            print("Candidates:", len(rows))
            print("EPA candidates:", len(epa_positions))
            print("EPA positions:", epa_positions)

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

# Command to run this script:
# docker cp scripts/inspect_global_epa_candidates.py "$(docker-compose ps -q api):/app/scripts/inspect_global_epa_candidates.py"
# MSYS_NO_PATHCONV=1 docker-compose exec -T api python /app/scripts/inspect_global_epa_candidates.py