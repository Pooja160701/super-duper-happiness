"""Export and score human-judged Phase 3 retrieval results.

Commands:
    python scripts/phase3_human_evaluation.py export
    python scripts/phase3_human_evaluation.py score

Edit the exported JSONL file and assign relevance:
    0 = irrelevant
    1 = marginally relevant
    2 = relevant
    3 = highly relevant

Do not change candidate ranks or remove candidates when judging.
"""

from __future__ import annotations

import json
import math
import os
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "experiments/datasets/phase2_golden_questions.jsonl"
OUTPUT_DIR = ROOT / "experiments/results"
JUDGMENTS = ROOT / "experiments/datasets/phase3_human_judgments.jsonl"
API_URL = "http://localhost:8000"
K_VALUES = (3, 5, 8, 10)


def load_token():
    env_file = ROOT / ".env"

    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(
                    key.strip(), value.strip().strip('"').strip("'")
                )

    token = os.getenv("DEV_AUTH_TOKEN")
    if not token:
        raise RuntimeError("DEV_AUTH_TOKEN not found.")
    return token


def load_dataset():
    records = [
        json.loads(line)
        for line in DATASET.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if not records:
        raise RuntimeError("Golden dataset is empty.")
    return records


def search(question, token, timeout=180):
    body = json.dumps({"query": question, "limit": 10}).encode()
    request = Request(
        f"{API_URL}/v1/search",
        data=body,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    started = time.perf_counter()
    try:
        with urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode())
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Search API request failed: {exc}") from exc

    elapsed_ms = (time.perf_counter() - started) * 1000
    if not isinstance(payload.get("results"), list):
        raise RuntimeError("Search API did not return a results list.")

    return payload["results"], round(elapsed_ms, 2)


def export_candidates():
    token = load_token()
    dataset = load_dataset()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    exported = []

    for index, record in enumerate(dataset, 1):
        print(f"[{index}/{len(dataset)}] Exporting {record.get('id')}")

        results, latency = search(record["question"], token)
        candidates = []

        for rank, item in enumerate(results, 1):
            candidates.append({
                "rank": rank,
                "chunk_id": item.get("chunk_id"),
                "document": item.get("title"),
                "page": item.get("page"),
                "page_end": item.get("page_end"),
                "content": item.get("content") or item.get("text") or "",
                "relevance": None,
            })

        exported.append({
            "query_id": record.get("id"),
            "question": record["question"],
            "latency_ms": latency,
            "candidates": candidates,
        })

    JUDGMENTS.parent.mkdir(parents=True, exist_ok=True)
    JUDGMENTS.write_text(
        "\n".join(json.dumps(item, ensure_ascii=False) for item in exported)
        + "\n",
        encoding="utf-8",
    )

    print(f"\nExported {len(exported)} queries to:")
    print(JUDGMENTS)
    print("\nAssign candidate relevance scores from 0 to 3.")
    print("Do not alter candidate ranks or remove candidates.")


def dcg(relevances):
    return sum(
        (2 ** relevance - 1) / math.log2(rank + 1)
        for rank, relevance in enumerate(relevances, 1)
    )


def evaluate_query(record):
    candidates = sorted(
        record["candidates"],
        key=lambda item: int(item["rank"]),
    )

    if any(
        not isinstance(item.get("relevance"), int)
        or item["relevance"] not in (0, 1, 2, 3)
        for item in candidates
    ):
        raise ValueError(
            f"Query {record.get('query_id')} has missing or invalid "
            "relevance scores. Every candidate needs an integer 0–3."
        )

    judged = [item["relevance"] for item in candidates]
    relevant_total = sum(score > 0 for score in judged)

    metrics = {}

    for k in K_VALUES:
        top = judged[:k]
        relevant_found = sum(score > 0 for score in top)

        precision = relevant_found / k
        recall = (
            relevant_found / relevant_total
            if relevant_total else 0.0
        )

        ideal = sorted(judged, reverse=True)[:k]
        actual_dcg = dcg(top)
        ideal_dcg = dcg(ideal)
        ndcg = actual_dcg / ideal_dcg if ideal_dcg else 0.0

        metrics[f"precision@{k}"] = round(precision, 4)
        metrics[f"candidate_pool_recall@{k}"] = round(recall, 4)
        metrics[f"ndcg@{k}"] = round(ndcg, 4)

    reciprocal_rank = 0.0
    for rank, relevance in enumerate(judged, 1):
        if relevance > 0:
            reciprocal_rank = 1 / rank
            break

    metrics["mrr"] = round(reciprocal_rank, 4)
    return metrics


def score_judgments():
    review_file = (
        ROOT / "experiments/datasets/phase3_manual_review.jsonl"
    )

    if not review_file.exists():
        raise RuntimeError(
            f"Manual review file not found: {review_file}"
        )

    records = [
        json.loads(line)
        for line in review_file.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]

    if not records:
        raise RuntimeError("Manual review file is empty.")

    grouped = {}

    for item in records:
        query_id = item.get("query_id")
        if not query_id:
            raise ValueError("Candidate missing query_id.")

        grouped.setdefault(query_id, []).append(item)

    evaluated = []

    for query_id, candidates in grouped.items():
        candidates.sort(key=lambda item: int(item["rank"]))

        normalized = []

        for candidate in candidates:
            relevance = candidate.get("human_relevance")

            if (
                isinstance(relevance, bool)
                or not isinstance(relevance, int)
                or relevance not in (0, 1, 2, 3)
            ):
                raise ValueError(
                    f"Query {query_id}, rank {candidate.get('rank')}: "
                    "human_relevance must be an integer from 0 to 3."
                )

            normalized.append({
                "rank": candidate["rank"],
                "relevance": relevance,
            })

        evaluated.append({
            "query_id": query_id,
            "metrics": evaluate_query({
                "query_id": query_id,
                "candidates": normalized,
            }),
        })

    metric_names = list(evaluated[0]["metrics"])

    aggregate = {
        name: round(
            statistics.mean(
                item["metrics"][name] for item in evaluated
            ),
            4,
        )
        for name in metric_names
    }

    output = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "evaluation": "human_judged",
        "query_count": len(evaluated),
        "relevance_scale": {
            "0": "irrelevant",
            "1": "marginally relevant",
            "2": "relevant",
            "3": "highly relevant",
        },
        "recall_definition": (
            "Candidate-pool recall: relevant items among exported candidates. "
            "It does not estimate relevant documents absent from the candidate pool."
        ),
        "aggregate_metrics": aggregate,
        "per_query": evaluated,
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = (
        OUTPUT_DIR / f"phase3_human_evaluation_{timestamp}.json"
    )

    output_path.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print(json.dumps(aggregate, indent=2))
    print(f"\nSaved evaluation: {output_path}")


def main():
    if len(sys.argv) != 2 or sys.argv[1] not in ("export", "score"):
        raise SystemExit(
            "Usage: python scripts/phase3_human_evaluation.py export|score"
        )

    if sys.argv[1] == "export":
        export_candidates()
    else:
        score_judgments()


if __name__ == "__main__":
    main()
