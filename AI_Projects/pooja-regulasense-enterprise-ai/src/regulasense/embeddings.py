"""Validated, version-aware embedding generation with bounded retries."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import math

from openai import AsyncOpenAI

from .config import settings

logger = logging.getLogger(__name__)


def embedding_input_hash(text: str) -> str:
    """Fingerprint the exact text sent to the embedding provider."""
    normalized = text[:12000]
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def validate_embedding(vector: list[float], dimensions: int) -> list[float]:
    """Reject malformed, non-finite, or wrong-sized vectors."""
    if not isinstance(vector, (list, tuple)) or len(vector) != dimensions:
        raise ValueError("Embedding dimension mismatch")

    validated = [float(value) for value in vector]

    if not all(math.isfinite(value) for value in validated):
        raise ValueError("Embedding contains non-finite values")

    if not any(value != 0.0 for value in validated):
        raise ValueError("Embedding is an all-zero vector")

    return validated


async def embed_texts_detailed(
    texts: list[str],
) -> tuple[list[list[float]] | None, str | None]:
    """Generate and validate vectors, returning a safe error code on failure."""
    if not texts:
        return [], None

    if not settings.embedding_enabled:
        return None, "embedding_disabled"

    if not settings.openai_api_key:
        return None, "provider_not_configured"

    if any(not isinstance(value, str) or not value.strip() for value in texts):
        return None, "invalid_embedding_input"

    client = AsyncOpenAI(
        api_key=settings.openai_api_key,
        timeout=30,
        max_retries=0,
    )
    vectors: list[list[float] | None] = [None] * len(texts)

    try:
        batch_size = settings.embedding_batch_size

        for offset in range(0, len(texts), batch_size):
            batch = texts[offset:offset + batch_size]
            response = None
            last_error = None

            for attempt in range(settings.embedding_max_attempts):
                try:
                    response = await client.embeddings.create(
                        model=settings.openai_embedding_model,
                        input=[value[:12000] for value in batch],
                        dimensions=settings.openai_embedding_dimensions,
                    )
                    break
                except Exception as exc:
                    last_error = type(exc).__name__
                    if attempt + 1 < settings.embedding_max_attempts:
                        await asyncio.sleep(min(2 ** attempt, 4))

            if response is None:
                logger.warning("Embedding batch failed: %s", last_error)
                return None, f"provider_error:{last_error or 'unknown'}"

            if len(response.data) != len(batch):
                return None, "provider_response_count_mismatch"

            seen = set()
            for item in response.data:
                index = item.index
                if not isinstance(index, int) or index < 0 or index >= len(batch):
                    return None, "provider_response_invalid_index"
                if index in seen:
                    return None, "provider_response_duplicate_index"
                seen.add(index)

                try:
                    vectors[offset + index] = validate_embedding(
                        item.embedding,
                        settings.openai_embedding_dimensions,
                    )
                except (TypeError, ValueError, OverflowError):
                    return None, "invalid_embedding_vector"

            if len(seen) != len(batch):
                return None, "provider_response_missing_index"

        if any(vector is None for vector in vectors):
            return None, "incomplete_embedding_result"

        return [vector for vector in vectors if vector is not None], None

    except Exception as exc:
        logger.exception("Unexpected embedding pipeline failure")
        return None, f"embedding_pipeline_error:{type(exc).__name__}"

    finally:
        await client.close()


async def embed_texts(texts: list[str]) -> list[list[float]] | None:
    """Backward-compatible API used by existing callers."""
    vectors, error = await embed_texts_detailed(texts)
    if error:
        logger.warning("Embedding generation unavailable: %s", error)
    return vectors


async def embed_query(query: str) -> list[float] | None:
    result = await embed_texts([query])
    return result[0] if result else None
