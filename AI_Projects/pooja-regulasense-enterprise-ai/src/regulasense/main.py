import asyncio
import uuid
import logging
import difflib
from .retrieval_cache import query_embedding_cache
from .citation_verification import verify_citation_provenance
from fastapi import Response
from starlette.concurrency import run_in_threadpool
from .storage import get_object
from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Request, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, desc, text
from sqlalchemy.ext.asyncio import AsyncSession
from .config import settings
from .db import engine, SessionLocal, get_db
from .models import (
    Base,
    Tenant,
    User,
    Membership,
    Document,
    DocumentVersion,
    Chunk,
    AuditEvent,
    Approval,
)
from .security import current_principal, require_roles, Principal
from .documents import ingest_pdf
from .audit import record
from .ai import build_retrieval_queries, generate_answer

logging.basicConfig(level=settings.log_level)
logger = logging.getLogger(__name__)



@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.app_env in ("local", "test"):
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        if settings.dev_auth_enabled:
            async with SessionLocal() as db:
                tenant = await db.scalar(select(Tenant).where(Tenant.name == "Pooja Workspace"))
                if not tenant:
                    tenant = Tenant(name="Pooja Workspace")
                    db.add(tenant)
                    await db.flush()
                user = await db.scalar(select(User).where(User.oidc_subject == "local-pooja-admin"))
                if not user:
                    user = User(
                        oidc_subject="local-pooja-admin",
                        email="admin@pooja.local",
                        display_name="Pooja",
                    )
                    db.add(user)
                    await db.flush()
                membership = await db.scalar(
                    select(Membership).where(
                        Membership.tenant_id == tenant.id, Membership.user_id == user.id
                    )
                )
                if not membership:
                    db.add(Membership(tenant_id=tenant.id, user_id=user.id, role="admin"))
                await db.commit()

    if settings.reranker_enabled:
        try:
            from .reranking import warmup_reranker

            await asyncio.to_thread(warmup_reranker)
        except Exception:
            logger.exception("Reranker startup warm-up failed; heuristic fallback remains available")

    yield
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Enterprise regulatory intelligence with evidence-grounded AI.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)


@app.middleware("http")
async def request_context(request: Request, call_next):
    supplied = request.headers.get("X-Request-ID", "")
    try:
        rid = str(uuid.UUID(supplied)) if supplied else str(uuid.uuid4())
    except (ValueError, AttributeError):
        rid = str(uuid.uuid4())
    request.state.request_id = rid
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@app.exception_handler(Exception)
async def safe_error(request, exc):
    logging.error(
        "Unhandled request error id=%s type=%s",
        getattr(request.state, "request_id", "unknown"),
        type(exc).__name__,
    )
    return JSONResponse(
        status_code=500,
        content={
            "detail": "Internal server error",
            "request_id": getattr(request.state, "request_id", "unknown"),
        },
    )


@app.get("/health")
async def health():
    return {"status": "alive", "service": settings.app_name}


@app.get("/health/ready")
async def ready(db: AsyncSession = Depends(get_db)):
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "Database unavailable")
    return {"status": "ready", "database": "ok"}


@app.get("/v1/me")
async def me(p: Principal = Depends(current_principal)):
    return {
        "user_id": str(p.user_id),
        "tenant_id": str(p.tenant_id),
        "role": p.role,
        "product": "Pooja RegulaSense",
    }


@app.post("/v1/documents", status_code=201)
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    p: Principal = Depends(require_roles("admin", "compliance_officer", "analyst")),
    db: AsyncSession = Depends(get_db),
):
    if not file.filename or len(file.filename) > 255 or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(415, "A PDF filename of at most 255 characters is required")
    data = await file.read(settings.upload_max_bytes + 1)
    if len(data) > settings.upload_max_bytes:
        raise HTTPException(413, "File exceeds configured upload limit")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(415, "File signature is not a PDF")
    try:
        doc, ver, count, duplicate, extraction = await ingest_pdf(
            db, p.tenant_id, p.user_id, file.filename, data
        )
    except ValueError as exc:
        await db.rollback()
        raise HTTPException(422, str(exc)) from exc
    except Exception:
        await db.rollback()
        raise
    rid = request.state.request_id
    await record(
        db,
        p,
        "document.ingested" if not duplicate else "document.duplicate",
        "document",
        str(doc.id),
        rid,
        {"version": ver.version_no, "chunks": count, "sha256": ver.sha256},
    )
    await db.commit()
    return {
        "document_id": str(doc.id),
        "version_id": str(ver.id),
        "version": ver.version_no,
        "title": doc.title,
        "sha256": ver.sha256,
        "pages": ver.page_count,
        "chunks_created": count,
        "duplicate": duplicate,
        "extraction": extraction,
    }


@app.get("/v1/documents")
async def list_documents(
    p: Principal = Depends(current_principal), db: AsyncSession = Depends(get_db)
):
    rows = (
        (
            await db.execute(
                select(Document)
                .where(Document.tenant_id == p.tenant_id)
                .order_by(desc(Document.created_at))
            )
        )
        .scalars()
        .all()
    )
    return [
        {"id": str(x.id), "title": x.title, "created_at": x.created_at.isoformat()} for x in rows
    ]


@app.get("/v1/documents/{document_id}/versions")
async def versions(
    document_id: uuid.UUID,
    p: Principal = Depends(current_principal),
    db: AsyncSession = Depends(get_db),
):
    doc = await db.scalar(
        select(Document).where(Document.id == document_id, Document.tenant_id == p.tenant_id)
    )
    if not doc:
        raise HTTPException(404, "Document not found")
    rows = (
        (
            await db.execute(
                select(DocumentVersion)
                .where(
                    DocumentVersion.document_id == doc.id,
                    DocumentVersion.tenant_id == p.tenant_id,
                )
                .order_by(DocumentVersion.version_no)
            )
        )
        .scalars()
        .all()
    )
    version_ids = [v.id for v in rows]
    chunk_rows = (
        (
            await db.execute(
                select(Chunk.version_id, Chunk.metadata_json).where(
                    Chunk.document_id == doc.id,
                    Chunk.tenant_id == p.tenant_id,
                    Chunk.version_id.in_(version_ids),
                )
            )
        ).all()
        if version_ids
        else []
    )
    summaries: dict[uuid.UUID, dict] = {}
    for version_id, metadata in chunk_rows:
        summary = summaries.setdefault(
            version_id, {"chunks": 0, "extractors": set(), "ocr_pages": set(), "table_chunks": 0}
        )
        metadata = metadata or {}
        summary["chunks"] += 1
        if metadata.get("extractor"):
            summary["extractors"].add(metadata["extractor"])
        summary["ocr_pages"].update(metadata.get("ocr_pages", []))
        if metadata.get("contains_table"):
            summary["table_chunks"] += 1
    return [
        {
            "id": str(v.id),
            "version": v.version_no,
            "sha256": v.sha256,
            "pages": v.page_count,
            "original_filename": v.original_filename,
            "chunks": summaries.get(v.id, {}).get("chunks", 0),
            "extractors": sorted(summaries.get(v.id, {}).get("extractors", set())),
            "ocr_pages": sorted(summaries.get(v.id, {}).get("ocr_pages", set())),
            "table_chunks": summaries.get(v.id, {}).get("table_chunks", 0),
            "created_at": v.created_at.isoformat(),
        }
        for v in rows
    ]

def _flatten_lines_with_pages(
    chunks: list[tuple[int, str]],
) -> tuple[list[str], list[int]]:
    lines: list[str] = []
    line_pages: list[int] = []

    for page, text_value in chunks:
        for line in text_value.splitlines():
            line = line.strip()
            if line:
                lines.append(line)
                line_pages.append(page)

    return lines, line_pages

@app.get("/v1/documents/{document_id}/compare")
async def compare_document_versions(
    document_id: uuid.UUID,
    from_version: int = Query(ge=1),
    to_version: int = Query(ge=1),
    p: Principal = Depends(current_principal),
    db: AsyncSession = Depends(get_db),
):
    """Compare two versions of a tenant-owned document using extracted page chunks."""
    if from_version == to_version:
        raise HTTPException(422, "Choose two different document versions")
    doc = await db.scalar(
        select(Document).where(Document.id == document_id, Document.tenant_id == p.tenant_id)
    )
    if not doc:
        raise HTTPException(404, "Document not found")
    versions_by_no = (
        (
            await db.execute(
                select(DocumentVersion).where(
                    DocumentVersion.document_id == doc.id,
                    DocumentVersion.tenant_id == p.tenant_id,
                    DocumentVersion.version_no.in_([from_version, to_version]),
                )
            )
        )
        .scalars()
        .all()
    )
    version_map = {v.version_no: v for v in versions_by_no}
    if from_version not in version_map or to_version not in version_map:
        raise HTTPException(404, "One or both document versions were not found")

    async def version_text(version_id):
        chunks = (
            (
                await db.execute(
                    select(Chunk)
                    .where(
                        Chunk.document_id == doc.id,
                        Chunk.version_id == version_id,
                        Chunk.tenant_id == p.tenant_id,
                    )
                    .order_by(Chunk.page_start, Chunk.chunk_no)
                )
            )
            .scalars()
            .all()
        )
        return [(c.page_start, c.content) for c in chunks]

    before = await version_text(version_map[from_version].id)
    after = await version_text(version_map[to_version].id)
    before_lines, before_line_pages = _flatten_lines_with_pages(before)
    after_lines, after_line_pages = _flatten_lines_with_pages(after)
    matcher = difflib.SequenceMatcher(a=before_lines, b=after_lines, autojunk=False)
    changes = []
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        old_text = " ".join(before_lines[i1:i2])[:1600]
        new_text = " ".join(after_lines[j1:j2])[:1600]
        old_page = (
            before_line_pages[min(i1, len(before_line_pages) - 1)]
            if before_line_pages and tag in ("replace", "delete")
            else None
        )

        new_page = (
            after_line_pages[min(j1, len(after_line_pages) - 1)]
            if after_line_pages and tag in ("replace", "insert")
            else None
        )
        changes.append(
            {
                "change_type": {"replace": "modified", "delete": "removed", "insert": "added"}[tag],
                "from_page": old_page if tag in ("replace", "delete") else None,
                "to_page": new_page if tag in ("replace", "insert") else None,
                "before": old_text or None,
                "after": new_text or None,
            }
        )
    return {
        "document_id": str(doc.id),
        "document": doc.title,
        "from_version": from_version,
        "to_version": to_version,
        "from_sha256": version_map[from_version].sha256,
        "to_sha256": version_map[to_version].sha256,
        "change_count": len(changes),
        "changes": changes[:100],
        "truncated": len(changes) > 100,
        "method": "extracted_text_sequence_diff",
        "limitations": [
            "This is a text-level comparison, not a legal significance assessment.",
            "PDF extraction and reflow can create apparent changes; review the original pages.",
            "Scanned pages with no OCR text cannot be compared reliably.",
        ],
    }


async def retrieve_chunks(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    query: str,
    limit: int,
):
    """Tenant-scoped hybrid retrieval with precision-focused reranking."""
    import re
    import hashlib
    from collections import defaultdict
    from time import perf_counter

    from .embeddings import embed_query

    started = perf_counter()
    timings = {}
    threshold = settings.retrieval_similarity_threshold

    facets = list(dict.fromkeys(
        facet.strip()
        for facet in build_retrieval_queries(query)
        if facet and facet.strip()
    ))
    if not facets:
        facets = [query]

    candidate_limit = min(
        settings.retrieval_candidate_limit,
        max(
            limit,
            limit * settings.retrieval_candidate_multiplier,
        ),
    )

    # 1. Lexical retrieval
    lexical = {}
    lexical_started = perf_counter()

    lexical_stmt = text("""
        SELECT
            c.id,
            c.document_id,
            c.version_id,
            c.content,
            c.page_start,
            c.page_end,
            c.chunk_no,
            c.metadata AS chunk_metadata,
            d.title,
            v.version_no,
            ts_rank_cd(
                to_tsvector('english', c.content),
                websearch_to_tsquery('english', :q),
                32
            ) AS rank,
            CASE
                WHEN length(:phrase) >= 5
                 AND position(lower(:phrase) in lower(c.content)) > 0
                THEN 1
                ELSE 0
            END AS phrase_match
        FROM document_chunks c
        JOIN documents d
          ON d.id = c.document_id
         AND d.tenant_id = :tenant
        JOIN document_versions v
          ON v.id = c.version_id
         AND v.tenant_id = :tenant
        WHERE c.tenant_id = :tenant
          AND to_tsvector('english', c.content)
              @@ websearch_to_tsquery('english', :q)
        ORDER BY phrase_match DESC, rank DESC, c.page_start, c.chunk_no
        LIMIT :lim
    """)

    for facet in facets:
        terms = list(dict.fromkeys(
            re.findall(r"[A-Za-z0-9]+", facet.lower())
        ))
        if not terms:
            continue

        facet_query = " OR ".join(terms[:50])

        rows = (
            await db.execute(
                lexical_stmt,
                {
                    "q": facet_query,
                    "phrase": facet[:200],
                    "tenant": tenant_id,
                    "lim": candidate_limit,
                },
            )
        ).mappings().all()

        for position, row in enumerate(rows, 1):
            key = str(row["id"])
            item = lexical.setdefault(key, dict(row))
            item.setdefault("lexical_facet_ranks", []).append(position)
            item["lexical_rank"] = min(
                item.get("lexical_rank", position),
                position,
            )
            item["lexical_facets"] = (
                item.get("lexical_facets", 0) + 1
            )

    timings["lexical_ms"] = round(
        (perf_counter() - lexical_started) * 1000, 2
    )

    # 2. Query embedding
    vector = {}
    embedding_started = perf_counter()
    query_vector = None
    cache_hit = False

    if settings.embedding_enabled and settings.retrieval_vector_enabled:
        query_vector, cache_hit = await query_embedding_cache.get_or_create(
            tenant_id=str(tenant_id),
            model=settings.openai_embedding_model,
            query=query,
            factory=lambda: embed_query(query),
        )

    timings["embedding_ms"] = round(
        (perf_counter() - embedding_started) * 1000, 2
    )
    timings["embedding_cache_hit"] = cache_hit

    # 3. Vector retrieval
    vector_started = perf_counter()

    if query_vector:
        embedding_literal = (
            "[" + ",".join(str(float(value)) for value in query_vector) + "]"
        )

        vector_stmt = text("""
            SELECT
                c.id,
                c.document_id,
                c.version_id,
                c.content,
                c.page_start,
                c.page_end,
                c.chunk_no,
                c.metadata AS chunk_metadata,
                d.title,
                v.version_no,
                (c.embedding <=> CAST(:embedding AS vector)) AS distance
            FROM document_chunks c
            JOIN documents d
              ON d.id = c.document_id
             AND d.tenant_id = :tenant
            JOIN document_versions v
              ON v.id = c.version_id
             AND v.tenant_id = :tenant
            WHERE c.tenant_id = :tenant
              AND c.embedding IS NOT NULL
              AND c.embedding_status = 'ready'
              AND (
                  CAST(:threshold AS double precision) IS NULL
                  OR (c.embedding <=> CAST(:embedding AS vector))
                     <= CAST(:threshold AS double precision)
              )
            ORDER BY c.embedding <=> CAST(:embedding AS vector)
            LIMIT :lim
        """)

        try:
            await db.execute(
                text("SELECT set_config('hnsw.ef_search', :ef, true)"),
                {"ef": str(settings.retrieval_hnsw_ef_search)},
            )

            rows = (
                await db.execute(
                    vector_stmt,
                    {
                        "embedding": embedding_literal,
                        "tenant": tenant_id,
                        "threshold": threshold,
                        "lim": candidate_limit,
                    },
                )
            ).mappings().all()

            vector = {
                str(row["id"]): {
                    **dict(row),
                    "vector_rank": position,
                }
                for position, row in enumerate(rows, 1)
            }

        except Exception as exc:
            logger.warning(
                "Vector retrieval unavailable; lexical fallback: %s",
                type(exc).__name__,
            )

    timings["vector_ms"] = round(
        (perf_counter() - vector_started) * 1000, 2
    )

    # 4. Weighted multi-facet reciprocal rank fusion
    merged = {}
    rrf_k = settings.retrieval_rrf_k
    facet_count = max(1, len(facets))

    for key in set(lexical) | set(vector):
        item = dict(lexical.get(key) or vector.get(key) or {})

        if key in vector:
            item.update({
                field: value
                for field, value in vector[key].items()
                if value is not None
            })

        lexical_score = 0.0
        vector_score = 0.0

        if key in lexical:
            facet_ranks = lexical[key].get(
                "lexical_facet_ranks",
                [lexical[key]["lexical_rank"]],
            )

            lexical_score = sum(
                1.0 / (rrf_k + rank)
                for rank in facet_ranks
            )

            if settings.retrieval_rrf_facet_normalization:
                lexical_score /= facet_count

            lexical_score *= settings.retrieval_lexical_weight

        if key in vector:
            vector_score = (
                settings.retrieval_vector_weight
                / (rrf_k + vector[key]["vector_rank"])
            )

        item["lexical_rrf_score"] = lexical_score
        item["vector_rrf_score"] = vector_score
        item["retrieval_score"] = lexical_score + vector_score

        item["rank"] = float(item.get("rank") or 0.0)

        item["retrieval_sources"] = [
            source
            for source, collection in (
                ("lexical", lexical),
                ("vector", vector),
            )
            if key in collection
        ]

        item["retrieval_facet_count"] = (
            lexical[key].get("lexical_facets", 0)
            if key in lexical else 0
        )

        merged[key] = item

        score = 0.0

        if key in lexical:
            score += settings.retrieval_lexical_weight / (
                rrf_k + lexical[key]["lexical_rank"]
            )

        if key in vector:
            score += settings.retrieval_vector_weight / (
                rrf_k + vector[key]["vector_rank"]
            )

        item["retrieval_score"] = score
        item["rank"] = float(item.get("rank") or 0.0)
        item["retrieval_sources"] = [
            source
            for source, collection in (
                ("lexical", lexical),
                ("vector", vector),
            )
            if key in collection
        ]
        merged[key] = item

    # 5. Query-aware relevance features
    query_terms = set(re.findall(r"[a-z0-9]+", query.lower()))
    meaningful_terms = {term for term in query_terms if len(term) > 2}

    for item in merged.values():
        content = str(item.get("content") or "").lower()
        metadata = item.get("chunk_metadata") or {}
        heading = str(metadata.get("heading") or "").lower()

        content_terms = set(re.findall(r"[a-z0-9]+", content))
        heading_terms = set(re.findall(r"[a-z0-9]+", heading))

        matched_terms = meaningful_terms & content_terms
        heading_matches = meaningful_terms & heading_terms

        coverage = len(matched_terms) / max(1, len(meaningful_terms))
        heading_coverage = (
            len(heading_matches) / max(1, len(meaningful_terms))
        )

        phrase_match = bool(
            item.get("phrase_match")
            or (
                len(query.strip()) >= 8
                and query.strip().lower() in content
            )
        )

        source_agreement = (
            1 if len(item["retrieval_sources"]) == 2 else 0
        )

        table_bonus = 0.0
        if metadata.get("contains_table") and any(
            term in meaningful_terms
            for term in ("table", "total", "amount", "rate", "percentage")
        ):
            table_bonus = 0.015

        item["facet_term_coverage"] = round(coverage, 4)
        item["heading_coverage"] = round(heading_coverage, 4)
        item["source_agreement"] = source_agreement

        item["rerank_score"] = (
            item["retrieval_score"]
            + coverage * 0.025
            + heading_coverage * 0.025
            + (0.025 if phrase_match else 0.0)
            + (0.015 if source_agreement else 0.0)
            + table_bonus
        )

        item["reranking_method"] = "hybrid_feature_fallback"

    ranked = sorted(
        merged.values(),
        key=lambda row: row["rerank_score"],
        reverse=True,
    )

    # 6. Cross-encoder reranking
    reranking_started = perf_counter()

    if settings.reranker_enabled and ranked:
        try:
            from .reranking import rerank_chunks

            ranked = await asyncio.to_thread(
                rerank_chunks,
                query,
                ranked,
            )
        except Exception as exc:
            logger.warning(
                "Cross-encoder reranking unavailable: %s",
                type(exc).__name__,
            )

    timings["reranking_ms"] = round(
        (perf_counter() - reranking_started) * 1000, 2
    )

    # 7. Remove exact and near-duplicate passages.
    # Preserve distinct passages even when they belong to the same document.
    dedup_started = perf_counter()
    seen_hashes = set()
    accepted = []
    accepted_tokens = []

    for item in ranked:
        content = re.sub(
            r"\s+",
            " ",
            str(item.get("content") or "").lower(),
        ).strip()

        if not content:
            continue

        digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
        if digest in seen_hashes:
            continue

        tokens = set(re.findall(r"[a-z0-9]+", content))
        duplicate = False

        for previous in accepted_tokens:
            if not tokens or not previous:
                continue

            overlap = len(tokens & previous) / max(
                1, len(tokens | previous)
            )
            if overlap >= settings.retrieval_duplicate_similarity:
                duplicate = True
                break

        if duplicate:
            continue

        seen_hashes.add(digest)
        accepted.append(item)
        accepted_tokens.append(tokens)

    timings["deduplication_ms"] = round(
        (perf_counter() - dedup_started) * 1000, 2
    )

    # 8. Document diversity: avoid filling the first page with one document.
    if settings.retrieval_document_diversity:
        diversity_started = perf_counter()
        per_document = defaultdict(int)
        diversified = []
        deferred = []

        for item in accepted:
            document_id = str(item.get("document_id"))

            if (
                per_document[document_id]
                < settings.retrieval_max_chunks_per_document
            ):
                diversified.append(item)
                per_document[document_id] += 1
            else:
                deferred.append(item)

        accepted = diversified + deferred

        timings["diversity_ms"] = round(
            (perf_counter() - diversity_started) * 1000, 2
        )

    timings.update({
        "lexical_candidates": len(lexical),
        "vector_candidates": len(vector),
        "merged_candidates": len(merged),
        "deduplicated_candidates": len(accepted),
        "candidate_limit": candidate_limit,
        "hnsw_ef_search": settings.retrieval_hnsw_ef_search,
        "similarity_threshold": threshold if query_vector else None,
        "total_ms": round((perf_counter() - started) * 1000, 2),
        "facet_count": len(facets),
        "rrf_k": settings.retrieval_rrf_k,
        "lexical_weight": settings.retrieval_lexical_weight,
        "vector_weight": settings.retrieval_vector_weight,
        "facet_normalization": (
            settings.retrieval_rrf_facet_normalization
        ),
        "lexical_facet_matches": sum(
            1 for item in merged.values()
            if item.get("retrieval_facet_count", 0) > 1
        ),
    })

    logger.info("retrieval_performance %s", timings)

    return accepted[:limit]

class SearchRequest(BaseModel):
    query: str = Field(min_length=3, max_length=2000)
    limit: int = Field(default=8, ge=1, le=20)


@app.post("/v1/search")
async def search(
    body: SearchRequest,
    p: Principal = Depends(current_principal),
    db: AsyncSession = Depends(get_db),
):
    rows = await retrieve_chunks(db, p.tenant_id, body.query, body.limit)

    return {
        "query": body.query,
        "results": [
            {
                "chunk_id": str(r["id"]),
                "content": r["content"],
                "page": r["page_start"],
                "page_end": r["page_end"],
                "title": r["title"],
                "version": r["version_no"],
                "score": float(r.get("retrieval_score", r.get("rank", 0.0))),
                "lexical_score": float(r.get("rank", 0.0)),
                "retrieval_sources": r.get("retrieval_sources", ["lexical"]),
                "metadata": r.get("chunk_metadata") or {},
                "facet_term_coverage": r.get("facet_term_coverage", 0.0),
                "reranking_method": r.get("reranking_method", "unknown"),
                "cross_encoder_score": (
                    float(r["cross_encoder_score"])
                    if r.get("cross_encoder_score") is not None
                    else None
                ),
                "rerank_score": (
                    float(r["rerank_score"])
                    if r.get("rerank_score") is not None
                    else None
                ),
            }
            for r in rows
        ],
        "retrieval_method": (
            "hybrid_rrf"
            if any("vector" in r.get("retrieval_sources", []) for r in rows)
            else "postgres_full_text_lexical_fallback"
        ),
        "semantic_vector_search": any(
            "vector" in r.get("retrieval_sources", []) for r in rows
        ),
    }



class AnswerRequest(BaseModel):
    question: str = Field(min_length=5, max_length=4000)
    limit: int = Field(default=6, ge=1, le=12)


@app.post("/v1/answers")
async def answer(
    request: Request,
    body: AnswerRequest,
    p: Principal = Depends(current_principal),
    db: AsyncSession = Depends(get_db),
):
    rows = await retrieve_chunks(
        db,
        p.tenant_id,
        body.question,
        body.limit,
    )

    # Build evidence without assuming it has already been verified.
    evidence = [
        {
            "label": f"S{i + 1}",
            "chunk_id": str(r["id"]),
            "document_id": str(r["document_id"]),
            "version_id": str(r["version_id"]),
            "content": r["content"],
            "page": r["page_start"],
            "page_end": r["page_end"],
            "title": r["title"],
            "version": r["version_no"],
            "retrieval_sources": r.get("retrieval_sources", ["lexical"]),
            "metadata": r.get("chunk_metadata") or {},
        }
        for i, r in enumerate(rows)
    ]

    # Verify source ownership and exact passage integrity.
    provenance_ok, verified_evidence = await verify_citation_provenance(
        db,
        p.tenant_id,
        evidence,
    )

    if not provenance_ok:
        logger.error(
            "Citation provenance verification failed tenant=%s request=%s",
            p.tenant_id,
            request.state.request_id,
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "Citation provenance verification failed; "
                "answer generation was withheld."
            ),
        )

    evidence = verified_evidence

    # Generate and semantically verify claims.
    result, model = await generate_answer(
        body.question,
        evidence,
    )

    # Return only citations actually referenced in the answer.
    citations = [
        {
            "label": item["label"],
            "chunk_id": item["chunk_id"],
            "document_id": item["document_id"],
            "version_id": item["version_id"],
            "document": item["title"],
            "version": item["version"],
            "page": item["page"],
            "page_end": item["page_end"],
            "provenance_status": item["provenance_status"],
            "retrieval_sources": item["retrieval_sources"],
        }
        for item in evidence
        if f"[{item['label']}]" in result
    ]

    # Persist a tenant-scoped audit event without storing document passages.
    await record(
        db,
        p,
        "answer.generated",
        "answer_request",
        request.state.request_id,
        request.state.request_id,
        {
            "citation_count": len(citations),
            "evidence_count": len(evidence),
            "citation_provenance": "verified",
            "citation_validation": model.get(
                "citation_validation",
                "unknown",
            ),
            "semantic_verification": model.get(
                "semantic_verification",
                "unknown",
            ),
            "provider": model.get("provider"),
            "model": model.get("model"),
        },
    )

    await db.commit()

    return {
        "request_id": request.state.request_id,
        "question": body.question,
        "answer": result,
        "citations": citations,
        "verification": model,
        "citation_validation_scope": (
            "database_provenance_and_content_verified;"
            "semantic_claim_support_model_verified;"
            "human_review_required"
        ),
        "human_review_required": True,
    }

class ApprovalRequest(BaseModel):
    rationale: str = Field(min_length=10, max_length=2000)


@app.get("/v1/approvals")
async def list_approvals(
    limit: int = 50, p: Principal = Depends(current_principal), db: AsyncSession = Depends(get_db)
):
    rows = (
        (
            await db.execute(
                select(Approval)
                .where(Approval.tenant_id == p.tenant_id)
                .order_by(desc(Approval.created_at))
                .limit(min(max(limit, 1), 200))
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(a.id),
            "decision": a.decision,
            "rationale": a.rationale,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@app.post("/v1/approvals", status_code=201)
async def create_approval(
    body: ApprovalRequest,
    p: Principal = Depends(current_principal),
    db: AsyncSession = Depends(get_db),
):
    obj = Approval(tenant_id=p.tenant_id, requested_by=p.user_id, rationale=body.rationale)
    db.add(obj)
    await db.commit()
    await db.refresh(obj)
    await record(db, p, "approval.requested", "approval", str(obj.id), "approval-create")
    await db.commit()
    return {"id": str(obj.id), "decision": obj.decision}


@app.post("/v1/approvals/{approval_id}/decision")
async def decide(
    approval_id: uuid.UUID,
    decision: str,
    p: Principal = Depends(require_roles("admin", "compliance_officer")),
    db: AsyncSession = Depends(get_db),
):
    if decision not in ("approved", "rejected"):
        raise HTTPException(422, "Decision must be approved or rejected")
    obj = await db.scalar(
        select(Approval)
        .where(Approval.id == approval_id, Approval.tenant_id == p.tenant_id)
        .with_for_update()
    )
    if not obj:
        raise HTTPException(404, "Approval not found")
    if obj.decision != "pending":
        raise HTTPException(409, "Approval has already been decided")
    from datetime import datetime, timezone

    obj.decision = decision
    obj.decided_by = p.user_id
    obj.decided_at = datetime.now(timezone.utc)
    await record(db, p, f"approval.{decision}", "approval", str(obj.id), "approval-decision")
    await db.commit()
    return {"id": str(obj.id), "decision": obj.decision}


@app.get("/v1/audit-events")
async def audit_events(
    limit: int = 50,
    p: Principal = Depends(require_roles("admin", "compliance_officer", "auditor")),
    db: AsyncSession = Depends(get_db),
):
    rows = (
        (
            await db.execute(
                select(AuditEvent)
                .where(AuditEvent.tenant_id == p.tenant_id)
                .order_by(desc(AuditEvent.occurred_at))
                .limit(min(max(limit, 1), 200))
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(e.id),
            "action": e.action,
            "resource_type": e.resource_type,
            "resource_id": e.resource_id,
            "request_id": e.request_id,
            "occurred_at": e.occurred_at.isoformat(),
            "metadata": e.metadata_json,
        }
        for e in rows
    ]


@app.get("/v1/documents/{document_id}/content")
async def document_content(
    document_id: uuid.UUID,
    version_id: uuid.UUID | None = None,
    download: bool = False,
    db: AsyncSession = Depends(get_db),
    p: Principal = Depends(current_principal),
):
    # Verify that the document belongs to the authenticated tenant.
    document = await db.scalar(
        select(Document).where(
            Document.id == document_id,
            Document.tenant_id == p.tenant_id,
        )
    )

    if not document:
        raise HTTPException(status_code=404, detail="Document not found")

    # Retrieve the requested version, or the latest version.
    query = select(DocumentVersion).where(
        DocumentVersion.document_id == document_id,
        DocumentVersion.tenant_id == p.tenant_id,
    )

    if version_id:
        query = query.where(DocumentVersion.id == version_id)
    else:
        query = query.order_by(DocumentVersion.version_no.desc())

    version = await db.scalar(query)

    if not version:
        raise HTTPException(status_code=404, detail="Document version not found")

    # Retrieve the private object from storage.
    try:
        payload = await run_in_threadpool(get_object, version.object_key)
    except Exception:
        logger.exception("Failed to retrieve document content")
        raise HTTPException(
            status_code=502,
            detail="Unable to retrieve document from storage",
        )

    # Record the access event.
    db.add(
        AuditEvent(
            tenant_id=p.tenant_id,
            actor_id=p.user_id,
            action="document.viewed",
            resource_type="document",
            resource_id=str(document.id),
            request_id=str(uuid.uuid4()),
            metadata_json={
                "version_id": str(version.id),
                "version_no": version.version_no,
            },
        )
    )
    await db.commit()

    from urllib.parse import quote

    # RFC 5987 filename encoding prevents CR/LF and quote injection in headers.
    safe_name = document.title.replace("\r", "").replace("\n", "").replace('"', "'")
    disposition = "attachment" if download else "inline"
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(safe_name)}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
