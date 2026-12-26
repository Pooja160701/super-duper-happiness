"""Compare baseline and advanced retrieval rankings."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "results"

baseline_path = RESULTS / "phase3_baseline.json"
advanced_path = RESULTS / "phase3_advanced.json"


def load(path):
    with path.open("r", encoding="utf-8") as file:
        return json.load(file)


baseline = load(baseline_path)
advanced = load(advanced_path)

baseline_queries = {
    item["question_id"]: item
    for item in baseline["queries"]
}

advanced_queries = {
    item["question_id"]: item
    for item in advanced["queries"]
}

print("\nPHASE 3 RERANKING COMPARISON")
print("=" * 75)

for question_id, new in advanced_queries.items():
    old = baseline_queries.get(question_id)

    if old is None:
        continue

    print(f"\nQUESTION: {question_id}")
    print("-" * 75)
    print("Question:", new["question"])
    print(f"Baseline MRR: {old['mrr']:.3f}")
    print(f"Advanced MRR: {new['mrr']:.3f}")

    old_results = old.get("results", [])
    new_results = new.get("results", [])

    old_ids = [r.get("chunk_id") for r in old_results]
    new_ids = [r.get("chunk_id") for r in new_results]

    print("\nTop 5 baseline results:")

    for index, result in enumerate(old_results[:5], 1):
        print(
            f"{index}. Chunk={result.get('chunk_id')} "
            f"Page={result.get('page')} "
            f"Score={result.get('score')}"
        )

    print("\nTop 5 advanced results:")

    for index, result in enumerate(new_results[:5], 1):
        print(
            f"{index}. Chunk={result.get('chunk_id')} "
            f"Page={result.get('page')} "
            f"CrossEncoder={result.get('cross_encoder_score')} "
            f"Method={result.get('reranking_method')}"
        )

    print("\nRanking changed:", old_ids != new_ids)

    if question_id in ("epa_ocr_01", "tables_01"):
        print("\nCONTENT INSPECTION:")

        for index, result in enumerate(new_results[:3], 1):
            content = str(result.get("content", ""))
            print(f"\nResult {index}:")
            print(content[:700].replace("\n", " "))


print("\nComparison complete.")
