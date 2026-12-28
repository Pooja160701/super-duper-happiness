BEGIN;

ALTER TABLE document_chunks
    ADD COLUMN IF NOT EXISTS embedding_model VARCHAR(160),
    ADD COLUMN IF NOT EXISTS embedding_dimensions INTEGER,
    ADD COLUMN IF NOT EXISTS embedding_input_hash VARCHAR(64),
    ADD COLUMN IF NOT EXISTS embedding_status VARCHAR(20)
        NOT NULL DEFAULT 'pending',
    ADD COLUMN IF NOT EXISTS embedding_error TEXT,
    ADD COLUMN IF NOT EXISTS embedding_updated_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS ix_chunks_embedding_recovery
    ON document_chunks (tenant_id, embedding_status);

COMMIT;