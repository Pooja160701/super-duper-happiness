"""Bounded OpenAI embedding helpers; failures are non-fatal to document ingestion."""

from __future__ import annotations

import logging
from openai import AsyncOpenAI
from .config import settings

logger = logging.getLogger(__name__)


async def embed_texts(texts: list[str]) -> list[list[float]] | None:
    if not texts or not settings.embedding_enabled or not settings.openai_api_key:
        return None
    client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=30, max_retries=1)
    vectors: list[list[float]] = []
    try:
        # Keep requests modest and preserve input ordering for chunk-to-vector mapping.
        for offset in range(0, len(texts), 64):
            batch = texts[offset : offset + 64]
            response = await client.embeddings.create(
                model=settings.openai_embedding_model,
                input=[value[:12000] for value in batch],
                dimensions=1536,
            )
            ordered = sorted(response.data, key=lambda item: item.index)
            vectors.extend(item.embedding for item in ordered)
        return vectors if len(vectors) == len(texts) else None
    except Exception as exc:
        logger.warning("Embedding generation unavailable: %s", type(exc).__name__)
        return None
    finally:
        await client.close()


async def embed_query(query: str) -> list[float] | None:
    result = await embed_texts([query])
    return result[0] if result else None
