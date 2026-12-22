"""Generate embeddings for existing chunks that do not yet have vectors.

Run from repository root after activating .venv and applying migration 002:
    python scripts/backfill_embeddings.py [--batch-size 64]
"""

import argparse
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from sqlalchemy import select
from regulasense.db import SessionLocal
from regulasense.models import Chunk
from regulasense.embeddings import embed_texts


async def main(batch_size: int) -> None:
    total = 0
    async with SessionLocal() as db:
        while True:
            rows = (
                (
                    await db.execute(
                        select(Chunk)
                        .where(Chunk.embedding.is_(None))
                        .order_by(Chunk.tenant_id, Chunk.document_id, Chunk.chunk_no)
                        .limit(batch_size)
                    )
                )
                .scalars()
                .all()
            )
            if not rows:
                break
            vectors = await embed_texts([row.content for row in rows])
            if not vectors:
                raise RuntimeError(
                    "Embedding provider unavailable; no rows were modified in this batch"
                )
            for row, vector in zip(rows, vectors, strict=True):
                row.embedding = vector
            await db.commit()
            total += len(rows)
            print(f"Embedded {total} chunks")
    print(f"Backfill complete: {total} chunks")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--batch-size", type=int, default=64)
    args = parser.parse_args()
    if not 1 <= args.batch_size <= 128:
        raise SystemExit("--batch-size must be between 1 and 128")
    asyncio.run(main(args.batch_size))
