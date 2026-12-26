"""Test EPA retrieval using the same lexical logic as production."""

import asyncio
import re

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from regulasense.config import settings
from regulasense.main import build_retrieval_queries
from regulasense.embeddings import embed_query

DOCUMENT_ID = "a9941a6e-7ead-4e5f-9558-0152b3f7c8ba"

QUERY = "Summarize the letter's purpose, recipient and requested action."


async def main():
    engine = create_async_engine(settings.database_url)

    try:
        facets = build_retrieval_queries(QUERY)

        async with engine.connect() as conn:
            print("PRODUCTION-STYLE EPA RETRIEVAL TEST")
            print("=" * 75)

            print("\nFACETS:")
            for facet in facets:
                print("-", facet)

            for facet in facets:
                terms = list(dict.fromkeys(
                    re.findall(r"[A-Za-z0-9]+", facet.lower())
                ))

                if not terms:
                    continue

                ts_query = " OR ".join(terms[:50])

                result = await conn.execute(
                    text("""
                        SELECT c.page_start,
                               ts_rank_cd(
                                   to_tsvector('english', c.content),
                                   websearch_to_tsquery('english', :q),
                                   32
                               ) AS rank,
                               LEFT(c.content, 700) AS excerpt
                        FROM document_chunks c
                        WHERE c.document_id = CAST(:doc_id AS uuid)
                          AND to_tsvector('english', c.content)
                              @@ websearch_to_tsquery('english', :q)
                        ORDER BY rank DESC
                        LIMIT 10
                    """),
                    {"doc_id": DOCUMENT_ID, "q": ts_query},
                )

                rows = result.mappings().all()

                print("\nFACET:", facet)
                print("SQL QUERY:", ts_query)
                print("EPA MATCHES:", len(rows))

                for row in rows:
                    print("\nPage:", row["page_start"])
                    print("Rank:", row["rank"])
                    print("Content:", row["excerpt"])

            print("\nVECTOR RETRIEVAL TEST")
            vector = await embed_query(QUERY)

            if not vector:
                print("Query embedding unavailable.")
                return

            vector_string = "[" + ",".join(
                str(float(value)) for value in vector
            ) + "]"

            result = await conn.execute(
                text("""
                    SELECT c.page_start,
                           c.embedding <=> CAST(:embedding AS vector)
                               AS distance,
                           LEFT(c.content, 500) AS excerpt
                    FROM document_chunks c
                    WHERE c.document_id = CAST(:doc_id AS uuid)
                      AND c.embedding IS NOT NULL
                    ORDER BY c.embedding <=> CAST(:embedding AS vector)
                    LIMIT 5
                """),
                {
                    "doc_id": DOCUMENT_ID,
                    "embedding": vector_string,
                },
            )

            for row in result.mappings():
                print("\nPage:", row["page_start"])
                print("Cosine distance:", row["distance"])
                print("Content:", row["excerpt"])

    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())

# Command to run this script:
# docker cp scripts/test_epa_retrieval.py "$(docker-compose ps -q api):/app/scripts/test_epa_retrieval.py"
# MSYS_NO_PATHCONV=1 docker-compose exec -T api python /app/scripts/test_epa_retrieval.py