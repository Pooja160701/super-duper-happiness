"""Adversarial tenant-isolation tests for citation provenance."""

import uuid

import pytest

from regulasense.citation_verification import (
    PROVENANCE_SQL,
    verify_citation_provenance,
)


TENANT_A = uuid.uuid4()
TENANT_B = uuid.uuid4()

DOCUMENT_A = uuid.uuid4()
DOCUMENT_B = uuid.uuid4()

VERSION_A = uuid.uuid4()
VERSION_B = uuid.uuid4()

CHUNK_A = uuid.uuid4()
CHUNK_B = uuid.uuid4()


class FakeResult:
    def __init__(self, rows=None):
        self.rows = rows or []

    def mappings(self):
        return self

    def first(self):
        return self.rows[0] if self.rows else None


class AdversarialDB:
    """Simulates a database containing records belonging to both tenants."""

    def __init__(self):
        self.calls = []
        self.records = [
            {
                "tenant_id": TENANT_A,
                "chunk_id": CHUNK_A,
                "document_id": DOCUMENT_A,
                "version_id": VERSION_A,
                "content": "Tenant A confidential Article 21 evidence",
                "page_start": 1,
                "page_end": 1,
                "title": "tenant-a.pdf",
                "version_no": 1,
            },
            {
                "tenant_id": TENANT_B,
                "chunk_id": CHUNK_B,
                "document_id": DOCUMENT_B,
                "version_id": VERSION_B,
                "content": "Tenant B confidential financial evidence",
                "page_start": 2,
                "page_end": 2,
                "title": "tenant-b.pdf",
                "version_no": 1,
            },
        ]

    async def execute(self, statement, params=None):
        params = params or {}
        sql = str(statement).lower()
        self.calls.append((sql, params.copy()))

        assert "document_chunks" in sql

        for record in self.records:
            if (
                record["tenant_id"] == params["tenant_id"]
                and record["chunk_id"] == params["chunk_id"]
                and record["document_id"] == params["document_id"]
                and record["version_id"] == params["version_id"]
            ):
                return FakeResult([record])

        return FakeResult()


def evidence_for(
    chunk_id,
    document_id,
    version_id,
    content,
    title,
    page,
):
    return {
        "label": "S1",
        "chunk_id": str(chunk_id),
        "document_id": str(document_id),
        "version_id": str(version_id),
        "version": 1,
        "page": page,
        "page_end": page,
        "title": title,
        "content": content,
    }


@pytest.mark.asyncio
async def test_tenant_a_cannot_verify_tenant_b_citation():
    db = AdversarialDB()

    evidence = [evidence_for(
        CHUNK_B,
        DOCUMENT_B,
        VERSION_B,
        "Tenant B confidential financial evidence",
        "tenant-b.pdf",
        2,
    )]

    valid, verified = await verify_citation_provenance(
        db, TENANT_A, evidence
    )

    assert len(db.calls) == 1
    assert valid is False
    assert verified == []


@pytest.mark.asyncio
async def test_tenant_b_cannot_verify_tenant_a_citation():
    db = AdversarialDB()

    evidence = [evidence_for(
        CHUNK_A,
        DOCUMENT_A,
        VERSION_A,
        "Tenant A confidential Article 21 evidence",
        "tenant-a.pdf",
        1,
    )]

    valid, verified = await verify_citation_provenance(
        db, TENANT_B, evidence
    )

    assert len(db.calls) == 1
    assert valid is False
    assert verified == []


@pytest.mark.asyncio
async def test_tenant_can_verify_own_citation():
    db = AdversarialDB()

    evidence = [evidence_for(
        CHUNK_A,
        DOCUMENT_A,
        VERSION_A,
        "Tenant A confidential Article 21 evidence",
        "tenant-a.pdf",
        1,
    )]

    valid, verified = await verify_citation_provenance(
        db, TENANT_A, evidence
    )

    assert len(db.calls) == 1
    assert valid is True
    assert len(verified) == 1
    assert verified[0]["provenance_status"] == "verified"


@pytest.mark.asyncio
async def test_provenance_query_passes_tenant_and_source_identifiers():
    db = AdversarialDB()

    evidence = [evidence_for(
        CHUNK_B,
        DOCUMENT_B,
        VERSION_B,
        "Tenant B confidential financial evidence",
        "tenant-b.pdf",
        2,
    )]

    await verify_citation_provenance(db, TENANT_A, evidence)

    assert len(db.calls) == 1

    sql, params = db.calls[0]

    assert params["tenant_id"] == TENANT_A
    assert params["chunk_id"] == CHUNK_B
    assert params["document_id"] == DOCUMENT_B
    assert params["version_id"] == VERSION_B

    # Verify the actual production SQL, not a copied test query.
    production_sql = str(PROVENANCE_SQL).lower()

    for condition in (
        "c.tenant_id = :tenant_id",
        "d.tenant_id = :tenant_id",
        "v.tenant_id = :tenant_id",
        "c.document_id = :document_id",
        "c.version_id = :version_id",
    ):
        assert condition in production_sql

    assert "document_chunks" in sql
