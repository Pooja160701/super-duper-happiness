-- Step 1: HNSW index validation

-- Inspect vector indexes
SELECT
    indexname,
    indexdef
FROM pg_indexes
WHERE tablename = 'document_chunks'
ORDER BY indexname;

-- Inspect HNSW configuration
SELECT
    name,
    setting,
    unit,
    source
FROM pg_settings
WHERE name IN (
    'hnsw.ef_search',
    'hnsw.iterative_scan',
    'hnsw.max_scan_tuples',
    'hnsw.scan_mem_multiplier'
)
ORDER BY name;

-- Inspect table and index sizes
SELECT
    pg_size_pretty(pg_total_relation_size('document_chunks')) AS table_total_size,
    pg_size_pretty(pg_relation_size('document_chunks')) AS table_size;

SELECT
    indexrelname,
    pg_size_pretty(pg_relation_size(indexrelid)) AS index_size
FROM pg_stat_user_indexes
WHERE relname = 'document_chunks';

-- Verify vector column
SELECT
    column_name,
    data_type,
    udt_name
FROM information_schema.columns
WHERE table_name = 'document_chunks'
  AND (column_name ILIKE '%embedding%' OR column_name ILIKE '%vector%');

-- Step 2: Inspect HNSW index parameters

-- HNSW index definition
SELECT indexdef
FROM pg_indexes
WHERE indexname = 'ix_document_chunks_embedding_hnsw';

-- HNSW index options
SELECT
    i.relname AS index_name,
    am.amname AS index_type,
    pg_get_indexdef(i.oid) AS definition
FROM pg_class i
JOIN pg_am am ON i.relam = am.oid
WHERE i.relname = 'ix_document_chunks_embedding_hnsw';

-- Embedding distribution
SELECT
    COUNT(*) AS total_chunks,
    COUNT(embedding) AS embedded_chunks,
    COUNT(DISTINCT tenant_id) AS tenant_count
FROM document_chunks;

-- Current database version
SELECT version();

-- pgvector version
SELECT extversion
FROM pg_extension
WHERE extname = 'vector';

\q

-- Step 3: Extract exact HNSW configuration

SELECT indexname, indexdef FROM pg_indexes WHERE tablename='document_chunks' AND indexname='ix_document_chunks_embedding_hnsw';"