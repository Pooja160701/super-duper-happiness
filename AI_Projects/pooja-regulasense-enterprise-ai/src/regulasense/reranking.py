"""Context-aware local cross-encoder reranking using FlashRank.

Only a bounded candidate pool is sent to the cross-encoder.
Remaining candidates retain their existing first-stage order.

Original chunk content and citation metadata are preserved.
"""

from __future__ import annotations

import logging
from functools import lru_cache
from typing import Any

from .config import settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _get_ranker():
    """Load the local ONNX reranker once per application process."""
    from flashrank import Ranker

    return Ranker(
        model_name=settings.reranker_model,
        cache_dir=settings.reranker_cache_dir,
        max_length=settings.reranker_max_length,
    )


def warmup_reranker() -> bool:
    """Load the model before the first user search."""
    if not settings.reranker_enabled:
        return False

    try:
        _get_ranker()
        logger.info("FlashRank model warm-up completed")
        return True
    except Exception:
        logger.exception("FlashRank model warm-up failed; heuristic fallback remains available")
        return False


def _build_contextual_passage(chunk: dict[str, Any]) -> str:
    """Build temporary contextual text without modifying source content."""
    parts: list[str] = []

    title = str(chunk.get("title") or "").strip()
    if title:
        parts.append(f"Document: {title}")

    metadata = chunk.get("chunk_metadata") or {}
    if not isinstance(metadata, dict):
        metadata = {}

    heading = metadata.get("heading")
    if heading:
        if isinstance(heading, (list, tuple)):
            heading = " > ".join(str(value) for value in heading)
        parts.append(f"Section: {heading}")

    page_start = chunk.get("page_start")
    page_end = chunk.get("page_end")

    if page_start is not None:
        if page_end is not None and page_end != page_start:
            parts.append(f"Pages: {page_start}-{page_end}")
        else:
            parts.append(f"Page: {page_start}")

    content = str(chunk.get("content") or "").strip()
    if content:
        parts.append(f"Evidence: {content}")

    return "\n".join(parts)


def rerank_chunks(
    query: str,
    chunks: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Rerank a bounded candidate pool and preserve remaining candidates."""
    if not chunks or not query.strip() or not settings.reranker_enabled:
        return chunks

    candidate_limit = settings.reranker_candidate_limit
    rerank_candidates = chunks[:candidate_limit]
    remaining_candidates = chunks[candidate_limit:]

    if not rerank_candidates:
        return chunks

    try:
        from flashrank import RerankRequest

        passages: list[dict[str, Any]] = []
        original_indices: dict[int, int] = {}

        for original_index, chunk in enumerate(rerank_candidates):
            contextual_text = _build_contextual_passage(chunk)

            if not contextual_text:
                continue

            passage_id = len(passages)
            original_indices[passage_id] = original_index
            passages.append({
                "id": passage_id,
                "text": contextual_text,
            })

        if not passages:
            return chunks

        results = _get_ranker().rerank(
            RerankRequest(
                query=query,
                passages=passages,
            )
        )

        reranked: list[dict[str, Any]] = []
        seen_ids: set[int] = set()

        for result in results:
            try:
                passage_id = int(result["id"])
                score = float(result["score"])
            except (KeyError, TypeError, ValueError):
                logger.warning("Ignoring malformed cross-encoder result")
                continue

            if passage_id not in original_indices or passage_id in seen_ids:
                logger.warning("Ignoring invalid or duplicate reranker result ID")
                continue

            seen_ids.add(passage_id)
            original_index = original_indices[passage_id]

            item = dict(rerank_candidates[original_index])
            item["cross_encoder_score"] = score
            item["reranking_method"] = "flashrank_cross_encoder"
            reranked.append(item)

        if len(reranked) != len(passages):
            logger.warning(
                "Incomplete reranker response; preserving heuristic ranking"
            )
            return chunks

        ranked_indices = set(original_indices.values())

        for index, chunk in enumerate(rerank_candidates):
            if index not in ranked_indices:
                item = dict(chunk)
                item["reranking_method"] = "no_content_fallback"
                reranked.append(item)

        # Candidates outside the cross-encoder pool keep their first-stage order.
        reranked.extend(remaining_candidates)

        return reranked

    except Exception:
        logger.exception(
            "Cross-encoder reranking failed; preserving heuristic ranking"
        )
        return chunks
