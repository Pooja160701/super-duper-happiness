-- Phase 2: hybrid retrieval indexes. Safe to run repeatedly.
CREATE EXTENSION IF NOT EXISTS vector;
ALTER TABLE document_chunks
  ADD COLUMN IF NOT EXISTS embedding vector(1536);
CREATE INDEX IF NOT EXISTS ix_document_chunks_tenant_document_version
  ON document_chunks (tenant_id, document_id, version_id);
CREATE INDEX IF NOT EXISTS ix_document_chunks_content_fts
  ON document_chunks USING GIN (to_tsvector('english', content));
CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw
  ON document_chunks USING hnsw (embedding vector_cosine_ops)
  WHERE embedding IS NOT NULL;
