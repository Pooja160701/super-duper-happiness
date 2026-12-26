"""Database-backed citation provenance and passage integrity verification."""

import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


PROVENANCE_SQL = text("""
    SELECT
        c.id AS chunk_id,
        c.document_id,
        c.version_id,
        c.content,
        c.page_start,
        c.page_end,
        d.title,
        v.version_no
    FROM document_chunks c
    JOIN documents d
      ON d.id = c.document_id
    JOIN document_versions v
      ON v.id = c.version_id
    WHERE c.id = :chunk_id
      AND c.tenant_id = :tenant_id
      AND d.tenant_id = :tenant_id
      AND v.tenant_id = :tenant_id
      AND c.document_id = :document_id
      AND c.version_id = :version_id
""")


async def verify_citation_provenance(
    db: AsyncSession,
    tenant_id: uuid.UUID,
    evidence: list[dict],
) -> tuple[bool, list[dict]]:
    """Verify tenant ownership, source identity, page metadata and exact text."""

    verified = []

    for item in evidence:
        try:
            chunk_id = uuid.UUID(str(item["chunk_id"]))
            document_id = uuid.UUID(str(item["document_id"]))
            version_id = uuid.UUID(str(item["version_id"]))
            supplied_page = int(item["page"])
            supplied_page_end = int(item["page_end"])
            supplied_version = int(item["version"])
            supplied_content = item["content"]
            supplied_title = item["title"]
        except (KeyError, TypeError, ValueError, AttributeError):
            return False, []

        if not isinstance(supplied_content, str) or not supplied_content:
            return False, []

        row = (
            await db.execute(
                PROVENANCE_SQL,
                {
                    "chunk_id": chunk_id,
                    "document_id": document_id,
                    "version_id": version_id,
                    "tenant_id": tenant_id,
                },
            )
        ).mappings().first()

        if row is None:
            return False, []

        if (
            int(row["page_start"]) != supplied_page
            or int(row["page_end"]) != supplied_page_end
            or int(row["version_no"]) != supplied_version
            or str(row["title"]) != str(supplied_title)
            or str(row["content"]) != supplied_content
        ):
            return False, []

        verified.append({
            **item,
            "provenance_status": "verified",
            "chunk_id": str(row["chunk_id"]),
            "document_id": str(row["document_id"]),
            "version_id": str(row["version_id"]),
        })

    return True, verified
