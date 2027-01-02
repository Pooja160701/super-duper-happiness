"""Report embedding lifecycle health for a tenant."""

import argparse
import asyncio
from uuid import UUID

from sqlalchemy import func, select

from regulasense.db import SessionLocal
from regulasense.models import Chunk


async def get_embedding_health(tenant_id: UUID) -> dict:
    async with SessionLocal() as db:
        result = await db.execute(
            select(
                func.count(Chunk.id).label("total"),
                func.count(Chunk.id).filter(
                    Chunk.embedding_status == "ready"
                ).label("ready"),
                func.count(Chunk.id).filter(
                    Chunk.embedding_status == "pending"
                ).label("pending"),
                func.count(Chunk.id).filter(
                    Chunk.embedding_status == "failed"
                ).label("failed"),
                func.count(Chunk.id).filter(
                    Chunk.embedding.is_(None)
                ).label("missing_vectors"),
                func.count(Chunk.id).filter(
                    Chunk.embedding_model.is_(None)
                ).label("missing_model"),
                func.count(Chunk.id).filter(
                    Chunk.embedding_input_hash.is_(None)
                ).label("missing_hash"),
                func.count(Chunk.id).filter(
                    Chunk.embedding_dimensions.is_(None)
                ).label("missing_dimensions"),
            ).where(Chunk.tenant_id == tenant_id)
        )

        row = result.one()

        return {
            "tenant_id": str(tenant_id),
            "total": row.total,
            "ready": row.ready,
            "pending": row.pending,
            "failed": row.failed,
            "missing_vectors": row.missing_vectors,
            "missing_model": row.missing_model,
            "missing_hash": row.missing_hash,
            "missing_dimensions": row.missing_dimensions,
            "ready_ratio": (
                round(row.ready / row.total, 4)
                if row.total else 1.0
            ),
        }


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", required=True)
    args = parser.parse_args()

    result = await get_embedding_health(UUID(args.tenant_id))
    print(result)


if __name__ == "__main__":
    asyncio.run(main())