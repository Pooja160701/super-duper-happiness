# Phase 2 — Core RAG and Retrieval

**Objective**: 

Convert regulatory documents into searchable evidence and generate answers grounded in that evidence.

## Step 1. Document ingestion

Implementation:

`src/regulasense/documents.py`

Responsibilities:
1. Accept PDF uploads.
2. Calculate SHA-256.
3. Detect duplicate versions.
4. Extract document content.
5. Preserve document metadata.
6. Store the original PDF in object storage.
7. Generate chunks.
8. Store document and version records.

API:

```http
POST /v1/documents
```

Test the API using Swagger:

```
http://localhost:8000/docs
```

## Step 2. Document extraction and OCR

Implementation:

`src/regulasense/document_intelligence.py`

The project uses document extraction and OCR capabilities, including Docling and RapidOCR.

The extraction pipeline should preserve:
- Page numbers.
- Text blocks.
- Headings.
- Tables.
- OCR pages.
- Extraction warnings.

OCR is not a guarantee that every scanned page will be accurately understood. Extraction results need review for poor-quality scans and complex tables.

## Step 3. Structured chunking

Chunking preserves document structure instead of simply splitting text at arbitrary character boundaries.

The current ingestion implementation uses structure-aware chunks, including heading and block metadata.

Verify the ingestion response for:
- `chunks_created`
- `extractor`
- `ocr_pages`
- `table_count`
- `embedded_chunks`
- `warnings`

## Step 4. Generate embeddings

Implementation:

`src/regulasense/embeddings.py`

Model:

```
text-embedding-3-small
```

Vector dimensions:

```
1536
```

The embedding helper:
- Processes text in bounded batches.
- Preserves input order.
- Handles provider failures.
- Allows ingestion to continue without embeddings when the provider is unavailable.

To backfill missing embeddings:

```bash
docker compose exec api python scripts/backfill_embeddings.py --batch-size 32
```

Verified result:

`274 / 274 embedded`

That was the measured result from the earlier database inspection, not a guarantee about future changes.

## Step 5. Vector database storage

Implementation:
- `src/regulasense/models.py`
- `database/init.sql`

PostgreSQL stores document chunks and their embeddings using pgvector.

The vector search implementation uses an HNSW index.

## Step 6. Lexical retrieval

Lexical search uses PostgreSQL full-text search.

It helps retrieve exact regulatory terminology, names, sections and phrases that may not rank highly through vector similarity alone.

## Step 7. Hybrid retrieval

The system combines:
1. Lexical retrieval.
2. Dense vector retrieval.
3. Reciprocal Rank Fusion.

The original question and retrieval facets are used to improve candidate discovery.

## Step 8. Answer generation

Implementation:

`src/regulasense/ai.py`

The answer generator:
- Receives retrieved evidence.
- Produces structured claims.
- Associates claims with evidence labels.
- Rejects invalid citation labels.
- Supports abstention.
- Reports limitations.

API:

```
POST /v1/answers
```

## Step 9. Verify the answer

Command:

```bash
python scripts/test_phase3_answer.py
```

The live answer test established that the Constitution of India Preamble question returned a page-one citation and supported claims.

## Phase 2 completion checklist
- [x] PDF ingestion.
- [x] Document extraction.
- [x] OCR integration.
- [x] Structured chunking.
- [x] Embedding generation.
- [x] pgvector storage.
- [x] Lexical search.
- [x] Vector search.
- [x] Hybrid retrieval.
- [x] RRF.
- [x] Answer generation.
- [x] Citation labels.
- [x] Abstention.

---
