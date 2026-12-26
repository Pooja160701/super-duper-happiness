import uuid

import pytest

from regulasense.citation_verification import verify_citation_provenance


class FakeResult:
    def __init__(self, row):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class FakeDB:
    def __init__(self, row):
        self.row = row
        self.calls = []

    async def execute(self, statement, params):
        self.calls.append(params)
        return FakeResult(self.row)


@pytest.mark.asyncio
async def test_provenance_accepts_matching_tenant_owned_source():
    tenant_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    document_id = uuid.uuid4()
    version_id = uuid.uuid4()

    row = {
        "chunk_id": chunk_id,
        "document_id": document_id,
        "version_id": version_id,
        "content": "Evidence text",
        "page_start": 4,
        "page_end": 5,
        "title": "Test document",
        "version_no": 2,
    }

    evidence = [{
        "label": "S1",
        "chunk_id": str(chunk_id),
        "document_id": str(document_id),
        "version_id": str(version_id),
        "page": 4,
        "page_end": 5,
        "title": "Test document",
        "version": 2,
        "content": "Evidence text",
    }]

    db = FakeDB(row)
    valid, verified = await verify_citation_provenance(
        db, tenant_id, evidence
    )

    assert valid is True
    assert verified[0]["provenance_status"] == "verified"
    assert db.calls[0]["tenant_id"] == tenant_id


@pytest.mark.asyncio
async def test_provenance_rejects_missing_or_cross_tenant_source():
    evidence = [{
        "label": "S1",
        "chunk_id": str(uuid.uuid4()),
        "document_id": str(uuid.uuid4()),
        "version_id": str(uuid.uuid4()),
        "page": 1,
        "page_end": 1,
        "title": "Unknown document",
        "version": 1,
        "content": "Evidence text",
    }]

    db = FakeDB(None)
    valid, verified = await verify_citation_provenance(
        db, uuid.uuid4(), evidence
    )

    assert valid is False
    assert verified == []


@pytest.mark.asyncio
async def test_provenance_rejects_modified_page_metadata():
    tenant_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    document_id = uuid.uuid4()
    version_id = uuid.uuid4()

    row = {
        "chunk_id": chunk_id,
        "document_id": document_id,
        "version_id": version_id,
        "page_start": 4,
        "page_end": 5,
        "title": "Test document",
        "version_no": 2,
    }

    evidence = [{
        "label": "S1",
        "chunk_id": str(chunk_id),
        "document_id": str(document_id),
        "version_id": str(version_id),
        "page": 99,
        "page_end": 100,
        "title": "Test document",
        "version": 2,
        "content": "Evidence text",
    }]

    valid, verified = await verify_citation_provenance(
        FakeDB(row), tenant_id, evidence
    )

    assert valid is False
    assert verified == []


@pytest.mark.asyncio
async def test_provenance_rejects_invalid_identifiers():
    evidence = [{
        "label": "S1",
        "chunk_id": "not-a-uuid",
        "document_id": "not-a-uuid",
        "version_id": "not-a-uuid",
        "page": 1,
        "page_end": 1,
        "title": "Test document",
        "version": 1,
    }]

    valid, verified = await verify_citation_provenance(
        FakeDB(None), uuid.uuid4(), evidence
    )

    assert valid is False
    assert verified == []

@pytest.mark.asyncio
async def test_provenance_rejects_modified_passage_content():
    tenant_id = uuid.uuid4()
    chunk_id = uuid.uuid4()
    document_id = uuid.uuid4()
    version_id = uuid.uuid4()

    row = {
        "chunk_id": chunk_id,
        "document_id": document_id,
        "version_id": version_id,
        "content": "Original database evidence",
        "page_start": 4,
        "page_end": 5,
        "title": "Test document",
        "version_no": 2,
    }

    evidence = [{
        "label": "S1",
        "chunk_id": str(chunk_id),
        "document_id": str(document_id),
        "version_id": str(version_id),
        "page": 4,
        "page_end": 5,
        "title": "Test document",
        "version": 2,
        "content": "Modified evidence text",
    }]

    db = FakeDB(row)

    valid, verified = await verify_citation_provenance(
        db,
        tenant_id,
        evidence,
    )

    assert valid is False
    assert verified == []