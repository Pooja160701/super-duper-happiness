import json
from pathlib import Path

path = Path("experiments/results/phase3_advanced.json")

if not path.exists():
    raise SystemExit(f"Benchmark file not found: {path}")

data = json.loads(path.read_text(encoding="utf-8"))

print("\nPHASE 3 ADVANCED RERANKING DIAGNOSTIC")
print("=" * 55)

for query in data.get("queries", []):
    results = query.get("results", [])

    methods = sorted({
        str(item.get("reranking_method", "NOT_EXPOSED"))
        for item in results
    })

    scores = [
        item.get("cross_encoder_score")
        for item in results
        if item.get("cross_encoder_score") is not None
    ]

    print(f"\nQuestion: {query.get('question_id')}")
    print(f"Reranking methods: {methods}")
    print(f"Cross-encoder scores available: {len(scores)}")

    if scores:
        print(f"Top cross-encoder score: {max(scores):.6f}")

    if results:
        print("First result fields:")
        print(", ".join(results[0].keys()))

print("\nDiagnostic complete.")