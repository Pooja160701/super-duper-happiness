import csv
import json
from pathlib import Path

BASE = Path("experiments/datasets")

SOURCE = BASE / "phase3_threshold_judgments.jsonl"
REVIEW = BASE / "phase3_threshold_review.csv"
OUTPUT = BASE / "phase3_threshold_judgments.jsonl"

# Load reviewed scores
judgments = {}

with REVIEW.open(newline="", encoding="utf-8-sig") as f:
    for row in csv.DictReader(f):
        query_id = row["query_id"]
        chunk_id = row["chunk_id"]
        score = row.get("human_relevance", "").strip()

        if score not in {"0", "1", "2", "3"}:
            raise ValueError(
                f"Missing/invalid score: query={query_id}, chunk={chunk_id}"
            )

        key = (query_id, chunk_id)

        if key in judgments:
            raise ValueError(f"Duplicate judgment: {key}")

        judgments[key] = int(score)

# Preserve original nested JSONL structure
records = []
matched = set()

with SOURCE.open(encoding="utf-8") as f:
    for line in f:
        if not line.strip():
            continue

        record = json.loads(line)
        query_id = record["query_id"]

        for candidate in record["candidates"]:
            key = (query_id, candidate["chunk_id"])

            if key not in judgments:
                raise ValueError(f"Missing judgment: {key}")

            candidate["human_relevance"] = judgments[key]
            matched.add(key)

        records.append(record)

if matched != set(judgments):
    raise ValueError(
        f"Mismatch: {len(judgments)} CSV judgments, "
        f"{len(matched)} matched candidates"
    )

with OUTPUT.open("w", encoding="utf-8") as f:
    for record in records:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

print(f"SUCCESS: {len(matched)} human judgments applied.")
print(f"Output: {OUTPUT}")