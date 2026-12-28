BEGIN;

CREATE EXTENSION IF NOT EXISTS vector;

DROP INDEX IF EXISTS ix_document_chunks_embedding_hnsw;

CREATE INDEX ix_document_chunks_embedding_hnsw
ON public.document_chunks
USING hnsw (
    embedding vector_cosine_ops
)
WITH (
    m = 16,
    ef_construction = 128
)
WHERE embedding IS NOT NULL
  AND embedding_status = 'ready';

ANALYZE public.document_chunks;

COMMIT;