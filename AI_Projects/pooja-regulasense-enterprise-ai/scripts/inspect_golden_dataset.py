"""Inspect every existing Phase 2 golden question."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "experiments/datasets/phase2_golden_questions.jsonl"


def main():
    records = []

    with DATASET.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON at line {line_number}: {exc}"
                ) from exc

    print(f"Total questions: {len(records)}")

    for record in records:
        print("\n" + "=" * 65)
        print("ID:", record.get("id"))
        print("Document:", record.get("document"))
        print("Question:", record.get("question"))
        print("Required evidence:", record.get("must_retrieve"))
        print("Expected pages:", record.get("expected_pages"))


if __name__ == "__main__":
    main()
