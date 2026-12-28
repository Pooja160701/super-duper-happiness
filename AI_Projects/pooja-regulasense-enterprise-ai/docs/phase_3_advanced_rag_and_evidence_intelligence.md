# Phase 3 — Advanced RAG and Evidence Intelligence

**Objective**: 

Improve the quality of retrieved evidence, the reliability of citations and the traceability of generated claims.

## 3.1 Advanced embedding pipeline

Implementation:

`src/regulasense/embeddings.py`

Completed:
- Configurable embedding model.
- 1536-dimensional vectors.
- Bounded embedding batches.
- Failure handling.
- Embedding backfill.
- Embedding cache in the local Phase 3 implementation.

Still required:
- Persist embedding model and version per indexed chunk or index generation.
- Detect chunks with incompatible embedding versions.
- Make re-embedding selective and resumable.
- Test partial batch failures and recovery.

## 3.2 Advanced pgvector retrieval

Completed:
- HNSW indexing.
- Tenant-scoped vector SQL.
- Document and version joins.
- Candidate pool controls.
- Tenant filtering.

Still required:
- Benchmark HNSW ef_search and index parameters.
- Calibrate similarity thresholds against judged queries.
- Evaluate metadata filters across more realistic datasets.
- Record query plans and database performance.

## 3.3 Advanced hybrid retrieval

Completed:
- Lexical retrieval.
- Vector retrieval.
- RRF.
- Query facets.
- Deterministic synonym expansion.

Still required:
- Compare lexical/vector weighting configurations.
- Evaluate whether query expansion improves recall without reducing precision.
- Test multiple regulatory topics and complex multi-part questions.
- Validate the judgment labels independently.

## 3.4 Cross-encoder reranking

Implementation:
- FlashRank.
- Model: ms-marco-MiniLM-L-12-v2.

Current configured candidate limit:
8


Recorded experiment:

| Candidate Limit | Mean Latency | MRR | Precision@5 |
|---:|---:|---:|---:|
| 12 | 1592.53 ms | 0.7222 | 0.2667 |
| 8 | 961.35 ms | 0.7500 | 0.3000 |
| 6 | 776.59 ms | 0.8333 | 0.3333 |

The 8-candidate configuration was selected as a balance between latency and retrieval quality.

Still required:
- Repeat the benchmark on a larger independently judged dataset.
- Measure reranking score distributions.
- Verify context construction and truncation behavior.
- Set an explicit acceptable latency target.

## 3.5 Contextual retrieval

Completed:
- Heading-aware extraction.
- Page-aware chunks.
- Table metadata.
- OCR metadata.
- Extractor metadata.
- Original passage preservation.

Still required:
- Test complex multi-page tables.
- Test broken PDF layouts.
- Test OCR errors and unusual reading order.
- Measure retrieval quality with and without contextual metadata.

## 3.6 Citation verification

Implementation:

`src/regulasense/citation_verification.py`

Completed in your latest local implementation:
- Verify chunk existence.
- Verify tenant ownership.
- Verify document ownership.
- Verify document version.
- Verify page range.
- Verify stored document title and passage content.
- Semantic claim verification.
- Fail-closed handling for provenance failures.
- Human review signalling.

Live answer test reported:

```
semantic_verification = completed
supported claims = 2
unsupported claims = 0
inconclusive claims = 0
human_review_required = true
```

Live tenant isolation test passed:

```
tenant_a_cannot_verify_tenant_b = true
tenant_b_cannot_verify_tenant_a = true
tenant_a_can_verify_own_citation = true
tenant_b_can_verify_own_citation = true
```

**Important limitation**: a model-based semantic verifier is not mathematical proof that a claim is legally correct. Human review remains necessary.

## 3.7 RAG evaluation

Metrics already used:
- Precision@K.
- Recall@K.
- MRR.
- nDCG.
- Candidate pool recall.
- Latency and percentile latency.

Your human-evaluation export produced high scores, but the relevance labels need independent review before those results can be considered reliable.

Still required:
- Independently judge relevant and irrelevant passages.
- Include queries where the correct evidence is absent.
- Measure page-hit rate.
- Measure citation precision.
- Measure claim-support accuracy.
- Compare Phase 2 and Phase 3 under identical conditions.
- Record repeatable latency targets.

## Phase 3 completion checklist
- [x] FlashRank reranking.
- [x] Contextual extraction.
- [x] Tenant-scoped retrieval.
- [x] Citation provenance verification.
- [x] Semantic verification.
- [x] Human review signalling.
- [x] Adversarial tenant isolation.
- [x] Candidate-limit experiment.
- [ ] Complete embedding version lifecycle.
- [ ] Fully calibrated retrieval thresholds and RRF.
- [ ] Independently validated relevance judgments.
- [ ] Citation precision and claim-support benchmark.
- [ ] Documented retrieval and latency acceptance targets.

**Conclusion**: 

Phase 3 is not fully complete yet. The remaining work is mainly lifecycle management, evaluation quality and measurable acceptance criteria.

---