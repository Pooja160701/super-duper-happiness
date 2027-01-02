import json
from pathlib import Path

DATASET = Path("experiments/datasets/claim_support_gold.jsonl")
ALLOWED = {"supported", "unsupported", "inconclusive"}
REQUIRED = {
    "query_id",
    "claim_id",
    "expected_status",
    "actual_status",
}


def main():
    if not DATASET.exists():
        raise FileNotFoundError(DATASET)

    seen = set()
    errors = []
    count = 0

    with DATASET.open("r", encoding="utf-8") as file:
        for line_no, line in enumerate(file, 1):
            if not line.strip():
                continue

            count += 1

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                errors.append(f"Line {line_no}: invalid JSON: {exc}")
                continue

            if not isinstance(record, dict):
                errors.append(f"Line {line_no}: expected JSON object")
                continue

            missing = REQUIRED - record.keys()
            if missing:
                errors.append(
                    f"Line {line_no}: missing {sorted(missing)}"
                )
                continue

            for field in ("expected_status", "actual_status"):
                if record[field] not in ALLOWED:
                    errors.append(
                        f"Line {line_no}: invalid {field}: "
                        f"{record[field]!r}"
                    )

            key = (record["query_id"], record["claim_id"])
            if key in seen:
                errors.append(f"Line {line_no}: duplicate claim {key}")
            seen.add(key)

    if errors:
        print("DATASET VALIDATION FAILED")
        for error in errors:
            print("-", error)
        raise SystemExit(1)

    print(f"Dataset valid: {count} claim records")


if __name__ == "__main__":
    main()
