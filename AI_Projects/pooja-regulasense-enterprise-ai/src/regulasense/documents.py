import hashlib
import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from .models import Document, DocumentVersion, Chunk
from .storage import put_object
from .document_intelligence import extract_pdf, intelligent_chunks
from .embeddings import (
    embed_texts_detailed,
    embedding_input_hash,
)
from .config import settings

logger = logging.getLogger(__name__)


def chunk_text(text: str, size: int = 1100, overlap: int = 150):
    """Backward-compatible plain-text chunker retained for existing callers/tests."""
    from .document_intelligence import ExtractedBlock, intelligent_chunks

    if not text or not text.strip():
        return []
    blocks = intelligent_chunks(
        [ExtractedBlock(text, 1)],
        max_chars=size,
        overlap=overlap,
    )
    return [item["content"] for item in blocks]


async def ingest_pdf(
    db: AsyncSession,
    tenant_id,
    user_id,
    filename: str,
    data: bytes,
):
    """Persist an immutable source version and track each chunk's embedding state."""
    digest = hashlib.sha256(data).hexdigest()

    doc = await db.scalar(
        select(Document).where(
            Document.tenant_id == tenant_id,
            Document.title == filename,
        )
    )

    if not doc:
        doc = Document(
            tenant_id=tenant_id,
            title=filename,
            created_by=user_id,
        )
        db.add(doc)
        await db.flush()

    prior = await db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.document_id == doc.id,
            DocumentVersion.tenant_id == tenant_id,
            DocumentVersion.sha256 == digest,
        )
    )

    if prior:
        existing_count = await db.scalar(
            select(func.count(Chunk.id)).where(
                Chunk.version_id == prior.id,
                Chunk.tenant_id == tenant_id,
            )
        )
        return (
            doc,
            prior,
            int(existing_count or 0),
            True,
            {
                "extractor": "existing_version",
                "ocr_pages": [],
                "table_count": 0,
                "warnings": [],
            },
        )

    latest = await db.scalar(
        select(func.max(DocumentVersion.version_no)).where(
            DocumentVersion.document_id == doc.id,
            DocumentVersion.tenant_id == tenant_id,
        )
    )

    extraction = extract_pdf(data)
    prepared_chunks = intelligent_chunks(extraction.blocks)

    version = DocumentVersion(
        document_id=doc.id,
        tenant_id=tenant_id,
        version_no=(latest or 0) + 1,
        object_key=f"{tenant_id}/{doc.id}/{uuid.uuid4()}.pdf",
        sha256=digest,
        original_filename=filename,
        mime_type="application/pdf",
        page_count=extraction.page_count,
    )

    put_object(version.object_key, data, "application/pdf")
    db.add(version)
    await db.flush()

    contents = [item["content"] for item in prepared_chunks]
    vectors, embedding_error = await embed_texts_detailed(contents)

    now = datetime.now(timezone.utc)
    model_name = settings.openai_embedding_model
    dimensions = settings.openai_embedding_dimensions

    for index, item in enumerate(prepared_chunks):
        vector = vectors[index] if vectors is not None else None
        content_hash = embedding_input_hash(item["content"])

        metadata = {
            **item["metadata"],
            "extractor": extraction.extractor,
            "block_types": item["block_types"],
            "heading": item["heading"],
            "ocr_pages": [
                page
                for page in extraction.ocr_pages
                if item["page_start"] <= page <= item["page_end"]
            ],
            "table_count": sum(
                1
                for block_type in item["block_types"]
                if block_type == "table"
            ),
            "extraction_warnings": extraction.warnings,
            "embedding_model": model_name if vector is not None else None,
            "embedding_dimensions": dimensions if vector is not None else None,
            "embedding_input_hash": content_hash if vector is not None else None,
        }

        db.add(
            Chunk(
                tenant_id=tenant_id,
                document_id=doc.id,
                version_id=version.id,
                chunk_no=index,
                page_start=item["page_start"],
                page_end=item["page_end"],
                content=item["content"],
                embedding=vector,
                embedding_model=model_name if vector is not None else None,
                embedding_dimensions=dimensions if vector is not None else None,
                embedding_input_hash=content_hash if vector is not None else None,
                embedding_status="ready" if vector is not None else "failed",
                embedding_error=embedding_error,
                embedding_updated_at=now if vector is not None else None,
                metadata_json=metadata,
            )
        )

    summary = {
        "extractor": extraction.extractor,
        "ocr_pages": extraction.ocr_pages,
        "ocr_page_count": len(extraction.ocr_pages),
        "table_count": extraction.table_count,
        "chunk_strategy": "structure_aware_v2",
        "embedded_chunks": len(vectors) if vectors is not None else 0,
        "embedding_failed_chunks": (
            0 if vectors is not None else len(prepared_chunks)
        ),
        "embedding_model": model_name,
        "embedding_dimensions": dimensions,
        "embedding_error": embedding_error,
        "warnings": extraction.warnings,
    }

    if embedding_error:
        logger.warning(
            "Document ingestion completed with pending embedding recovery: "
            "document=%s version=%s error=%s",
            doc.id,
            version.id,
            embedding_error,
        )

    return doc, version, len(prepared_chunks), False, summary
