import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "experiments" / "results"


def inspect_file(filename):
    path = RESULTS / filename

    print(f"\n{'=' * 75}")
    print(filename)
    print("=" * 75)

    if not path.exists():
        print("File not found.")
        return

    data = json.loads(path.read_text(encoding="utf-8"))

    queries = data.get("queries", [])

    if not queries:
        print("No query records found.")
        return

    first = queries[0]

    print("\nQuery record fields:")
    print(list(first.keys()))

    print("\nFirst query record:")
    print(json.dumps(first, indent=2, ensure_ascii=False)[:7000])

    results = first.get("results", [])

    if results:
        print("\nFirst retrieved result fields:")
        if isinstance(results[0], dict):
            print(list(results[0].keys()))
            print("\nFirst retrieved result:")
            print(json.dumps(results[0], indent=2, ensure_ascii=False))
        else:
            print("Result type:", type(results[0]).__name__)
            print("Result:", results[0])


for filename in (
    "phase3_baseline.json",
    "phase3_advanced.json",
):
    inspect_file(filename)