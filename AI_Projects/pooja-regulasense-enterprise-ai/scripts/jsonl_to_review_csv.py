import csv
import json
from pathlib import Path

SOURCE = Path("experiments/datasets/phase3_threshold_judgments.jsonl")
OUTPUT = Path("experiments/datasets/phase3_threshold_review.csv")

flattened = []

with SOURCE.open("r", encoding="utf-8") as file:
    for line in file:
        if not line.strip():
            continue

        query = json.loads(line)
        candidates = query.get("candidates", [])

        for candidate in candidates:
            row = {
                key: value
                for key, value in query.items()
                if key != "candidates"
            }

            row.update(candidate)

            row["human_relevance"] = candidate.get("human_relevance", "")
            row["human_notes"] = candidate.get("human_notes", "")

            flattened.append(row)

if not flattened:
    raise ValueError("No candidates found in the JSONL file.")

columns = list(dict.fromkeys(
    key for row in flattened for key in row
))

with OUTPUT.open("w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, fieldnames=columns)
    writer.writeheader()

    for row in flattened:
        writer.writerow({
            key: json.dumps(value, ensure_ascii=False)
            if isinstance(value, (dict, list))
            else value
            for key, value in row.items()
        })

print(f"Exported {len(flattened)} candidate rows.")
print(f"Review file: {OUTPUT}")
print("Human relevance column created.")