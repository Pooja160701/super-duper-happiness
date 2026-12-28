"""Re-embed only missing, failed, or outdated tenant-owned chunks.

Usage:
    python -m scripts.reembed_embeddings --tenant-id TENANT_UUID
"""

import argparse
import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select

from regulasense.config import settings
from regulasense.db import SessionLocal
from regulasense.embeddings import (
    embed_texts_detailed,
    embedding_input_hash,
)
from regulasense.models import Chunk

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def needs_embedding(chunk: Chunk) -> bool:
    expected_hash = embedding_input_hash(chunk.content)

    return (
        chunk.embedding is None
        or chunk.embedding_status != "ready"
        or chunk.embedding_model != settings.openai_embedding_model
        or chunk.embedding_dimensions != settings.openai_embedding_dimensions
        or chunk.embedding_input_hash != expected_hash
    )


async def reembed_tenant(tenant_id: UUID) -> dict:
    batch_size = settings.embedding_batch_size
    processed = 0
    succeeded = 0
    failed = 0
    skipped = 0

    async with SessionLocal() as db:
        last_id = None

        while True:
            stmt = (
                select(Chunk)
                .where(Chunk.tenant_id == tenant_id)
                .order_by(Chunk.id)
                .limit(batch_size)
            )

            if last_id is not None:
                stmt = stmt.where(Chunk.id > last_id)

            rows = list((await db.scalars(stmt)).all())

            if not rows:
                break

            last_id = rows[-1].id
            stale = [chunk for chunk in rows if needs_embedding(chunk)]
            skipped += len(rows) - len(stale)

            if not stale:
                continue

            vectors, error = await embed_texts_detailed(
                [chunk.content for chunk in stale]
            )

            now = datetime.now(timezone.utc)

            if vectors is None:
                for chunk in stale:
                    chunk.embedding_status = "failed"
                    chunk.embedding_error = error or "unknown_embedding_error"
                failed += len(stale)
            else:
                for chunk, vector in zip(stale, vectors):
                    chunk.embedding = vector
                    chunk.embedding_model = settings.openai_embedding_model
                    chunk.embedding_dimensions = (
                        settings.openai_embedding_dimensions
                    )
                    chunk.embedding_input_hash = embedding_input_hash(
                        chunk.content
                    )
                    chunk.embedding_status = "ready"
                    chunk.embedding_error = None
                    chunk.embedding_updated_at = now

                    metadata = dict(chunk.metadata_json or {})
                    metadata.update({
                        "embedding_model": settings.openai_embedding_model,
                        "embedding_dimensions": (
                            settings.openai_embedding_dimensions
                        ),
                        "embedding_input_hash": chunk.embedding_input_hash,
                    })
                    chunk.metadata_json = metadata

                succeeded += len(stale)

            processed += len(stale)
            await db.commit()

            logger.info(
                "Embedding recovery batch: processed=%d succeeded=%d failed=%d",
                processed,
                succeeded,
                failed,
            )

    return {
        "tenant_id": str(tenant_id),
        "processed": processed,
        "succeeded": succeeded,
        "failed": failed,
        "skipped": skipped,
        "model": settings.openai_embedding_model,
        "dimensions": settings.openai_embedding_dimensions,
    }


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", required=True)
    args = parser.parse_args()

    tenant_id = UUID(args.tenant_id)
    result = await reembed_tenant(tenant_id)
    print(result)


if __name__ == "__main__":
    asyncio.run(main())
