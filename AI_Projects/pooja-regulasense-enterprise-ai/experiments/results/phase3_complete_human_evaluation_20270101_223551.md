# Phase 3 — Human-Judged Retrieval Evaluation

- Generated: 2027-01-01T17:05:51.399199+00:00
- Source: `experiments\datasets\phase3_threshold_judgments.jsonl`
- Queries: 6
- Judged candidates: 1644
- Binary relevance cutoff: 2 (scores 2–3)
- Ranking: Ascending exact cosine distance where available; lower distance ranks first.

## Aggregate metrics

| Metric | Score |
|---|---:|
| mrr | 1.0000 |
| precision@3 | 0.7222 |
| precision@5 | 0.6000 |
| precision@8 | 0.4792 |
| precision@10 | 0.4500 |
| candidate_pool_recall@3 | 0.4209 |
| candidate_pool_recall@5 | 0.5061 |
| candidate_pool_recall@8 | 0.5456 |
| candidate_pool_recall@10 | 0.5741 |
| ndcg@3 | 0.7486 |
| ndcg@5 | 0.7577 |
| ndcg@8 | 0.7398 |
| ndcg@10 | 0.7451 |

## Relevance distribution

| Score | Meaning | Candidates |
|---:|---|---:|
| 0 | Irrelevant | 1422 |
| 1 | Marginally relevant | 136 |
| 2 | Relevant | 60 |
| 3 | Highly relevant | 26 |

## Per-query metrics

| Query ID | Candidates | MRR | P@5 | Recall@5 | nDCG@5 |
|---|---:|---:|---:|---:|---:|
| constitution_preamble_01 | 274 | 1.0000 | 0.4000 | 0.0769 | 0.7637 |
| constitution_rights_01 | 274 | 1.0000 | 0.4000 | 0.1538 | 0.4894 |
| constitution_duties_01 | 274 | 1.0000 | 0.2000 | 1.0000 | 1.0000 |
| constitution_citizenship_01 | 274 | 1.0000 | 0.8000 | 0.6667 | 0.9395 |
| epa_ocr_01 | 274 | 1.0000 | 0.8000 | 1.0000 | 0.8500 |
| tables_01 | 274 | 1.0000 | 1.0000 | 0.1389 | 0.5035 |

## Evaluation limitations

- Evaluation covers only the included human-judged queries.
- Candidate-pool recall is not corpus-wide recall.
- Unlabelled candidates are excluded.
- Ranking metrics use exact cosine distance where available.
- Page-hit rate, citation precision, and claim-support accuracy require separate evidence-level evaluation.
