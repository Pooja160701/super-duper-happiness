"""Re-embed only missing, failed, or outdated tenant-owned chunks.

Usage:
    python -m scripts.reembed_embeddings --tenant-id TENANT_UUID
"""

import argparse
import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, or_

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


async def reembed_tenant(
    tenant_id: UUID,
    *,
    dry_run: bool = False,
    max_batches: int | None = None,
) -> dict:
    """Re-embed stale chunks in bounded, resumable batches.

    Failed chunks remain marked as failed and are eligible on the next run.
    Each successful batch is committed independently.
    """
    batch_size = settings.embedding_batch_size
    processed = 0
    succeeded = 0
    failed = 0
    skipped = 0
    batches = 0

    async with SessionLocal() as db:
        while True:
            stmt = (
                select(Chunk)
                .where(
                    Chunk.tenant_id == tenant_id,
                    or_(
                        Chunk.embedding.is_(None),
                        Chunk.embedding_status != "ready",
                        Chunk.embedding_model != settings.openai_embedding_model,
                        Chunk.embedding_dimensions
                        != settings.openai_embedding_dimensions,
                        Chunk.embedding_input_hash.is_(None),
                    ),
                )
                .order_by(Chunk.id)
                .limit(batch_size)
            )

            rows = list((await db.scalars(stmt)).all())

            # Hash comparison is performed in Python because the input hash
            # is derived from the exact provider input representation.
            stale = [chunk for chunk in rows if needs_embedding(chunk)]

            if not stale:
                break

            batches += 1
            if max_batches is not None and batches > max_batches:
                break

            processed += len(stale)

            if dry_run:
                logger.info(
                    "DRY RUN: would re-embed %d chunks in batch %d",
                    len(stale),
                    batches,
                )
                break

            vectors, error = await embed_texts_detailed(
                [chunk.content for chunk in stale]
            )

            now = datetime.now(timezone.utc)

            if vectors is None:
                for chunk in stale:
                    chunk.embedding_status = "failed"
                    chunk.embedding_error = error or "unknown_embedding_error"
                    chunk.embedding_updated_at = now

                failed += len(stale)
                await db.commit()

                logger.error(
                    "Embedding batch %d failed: %s",
                    batches,
                    error,
                )

                # Stop rather than immediately retrying the same failed rows.
                break

            for chunk, vector in zip(stale, vectors, strict=True):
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
            await db.commit()

            logger.info(
                "Embedding recovery batch=%d processed=%d succeeded=%d failed=%d",
                batches,
                processed,
                succeeded,
                failed,
            )

            # Continue until no stale chunks remain. The successful rows
            # no longer match the stale predicate.

    return {
        "tenant_id": str(tenant_id),
        "processed": processed,
        "succeeded": succeeded,
        "failed": failed,
        "skipped": skipped,
        "batches": batches,
        "dry_run": dry_run,
        "model": settings.openai_embedding_model,
        "dimensions": settings.openai_embedding_dimensions,
    }


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", required=True)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--max-batches", type=int, default=None)
    args = parser.parse_args()

    if args.max_batches is not None and args.max_batches < 1:
        parser.error("--max-batches must be greater than zero")

    tenant_id = UUID(args.tenant_id)

    result = await reembed_tenant(
        tenant_id,
        dry_run=args.dry_run,
        max_batches=args.max_batches,
    )

    print(result)


if __name__ == "__main__":
    asyncio.run(main())