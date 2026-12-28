import json
from pathlib import Path

path = Path("experiments/datasets/phase2_golden_questions.jsonl")

records = [
    json.loads(line)
    for line in path.read_text(encoding="utf-8").splitlines()
    if line.strip()
]

for record in records:
    if record.get("id") == "epa_ocr_01":
        record["must_retrieve"] = ["Safe Drinking Water Act"]
        record["expected_pages"] = [1, 2, 3]

path.write_text(
    "\n".join(json.dumps(record, ensure_ascii=False) for record in records) + "\n",
    encoding="utf-8",
)

print("Updated epa_ocr_01")