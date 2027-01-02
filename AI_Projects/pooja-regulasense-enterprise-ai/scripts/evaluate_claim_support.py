"""Evaluate claim-support verification against independently reviewed labels."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]

ALLOWED = {"supported", "unsupported", "inconclusive"}



def load_jsonl(path: Path) -> list[dict[str, Any]]:
    raw = path.read_text(encoding="utf-8").strip()

    if not raw:
        return []

    # First, support regular JSON files, including pretty-printed JSON.
    try:
        data = json.loads(raw)

        if isinstance(data, list):
            records = data
        elif isinstance(data, dict) and isinstance(data.get("records"), list):
            records = data["records"]
        elif isinstance(data, dict):
            records = [data]
        else:
            raise ValueError("Expected a JSON object or array")

        if not all(isinstance(record, dict) for record in records):
            raise ValueError("Every evaluation record must be a JSON object")

        return records

    except json.JSONDecodeError:
        pass

    # Otherwise, parse standard JSONL.
    records = []

    for line_number, line in enumerate(raw.splitlines(), 1):
        if not line.strip():
            continue

        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Invalid JSON/JSONL at line {line_number}: {exc}"
            ) from exc

        if not isinstance(record, dict):
            raise ValueError(
                f"Expected an object at line {line_number}"
            )

        records.append(record)

    return records


def validate_records(records: list[dict[str, Any]]) -> None:
    seen = set()

    for index, record in enumerate(records, 1):
        required = (
            "query_id",
            "claim_id",
            "expected_status",
            "actual_status",
        )

        missing = [key for key in required if key not in record]

        if missing:
            raise ValueError(
                f"Record {index} missing fields: {missing}"
            )

        if record["expected_status"] not in ALLOWED:
            raise ValueError(
                f"Invalid expected_status at record {index}"
            )

        if record["actual_status"] not in ALLOWED:
            raise ValueError(
                f"Invalid actual_status at record {index}"
            )

        key = (record["query_id"], record["claim_id"])

        if key in seen:
            raise ValueError(f"Duplicate claim record: {key}")

        seen.add(key)


def calculate_metrics(
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    confusion = Counter()
    correct = 0

    supported_tp = 0
    supported_fp = 0
    supported_fn = 0

    for record in records:
        expected = record["expected_status"]
        actual = record["actual_status"]

        confusion[(expected, actual)] += 1
        correct += expected == actual

        if actual == "supported" and expected == "supported":
            supported_tp += 1
        elif actual == "supported" and expected != "supported":
            supported_fp += 1
        elif actual != "supported" and expected == "supported":
            supported_fn += 1

    precision = (
        supported_tp / (supported_tp + supported_fp)
        if supported_tp + supported_fp else 0.0
    )

    recall = (
        supported_tp / (supported_tp + supported_fn)
        if supported_tp + supported_fn else 0.0
    )

    f1 = (
        2 * precision * recall / (precision + recall)
        if precision + recall else 0.0
    )

    return {
        "claim_count": len(records),
        "accuracy": correct / len(records) if records else 0.0,
        "supported_precision": precision,
        "supported_recall": recall,
        "supported_f1": f1,
        "confusion_matrix": {
            expected: {
                actual: confusion[(expected, actual)]
                for actual in sorted(ALLOWED)
            }
            for expected in sorted(ALLOWED)
        },
        "unsupported_claims_marked_supported": supported_fp,
        "supported_claims_not_marked_supported": supported_fn,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--input",
        default="experiments/datasets/claim_support_gold.jsonl",
    )
    parser.add_argument(
        "--output",
        default="experiments/results/claim_support_evaluation.json",
    )
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output)

    if not input_path.is_absolute():
        input_path = ROOT / input_path

    if not output_path.is_absolute():
        output_path = ROOT / output_path

    records = load_jsonl(input_path)
    validate_records(records)

    report = {
        "evaluation": "independent_claim_support_evaluation",
        "source": str(input_path),
        "metrics": calculate_metrics(records),
        "limitations": [
            "Ground-truth statuses must be assigned by human reviewers.",
            "Evaluation is valid only for the included reviewed claims.",
            "Model-verifier outcomes are not legal determinations.",
        ],
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()