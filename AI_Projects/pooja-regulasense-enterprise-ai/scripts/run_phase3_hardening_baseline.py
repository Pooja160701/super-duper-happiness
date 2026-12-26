"""Read-only Phase 3 retrieval quality and latency baseline.

Does not modify application code or database state.
Writes a new timestamped JSON result for every run.

Run:
    python scripts/run_phase3_hardening_baseline.py --repeats 3 --timeout 180
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "experiments/datasets/phase2_golden_questions.jsonl"
OUTPUT_DIR = ROOT / "experiments/results"
API_URL = "http://localhost:8000"
K = (3, 5, 8, 10)


def load_env():
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))

    token = os.getenv("DEV_AUTH_TOKEN")
    if not token:
        raise RuntimeError("DEV_AUTH_TOKEN is missing.")
    return token


def load_dataset():
    records = []
    with DATASET.open(encoding="utf-8") as file:
        for number, line in enumerate(file, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid dataset line {number}: {exc}") from exc

            for field in ("question", "document", "must_retrieve", "expected_pages"):
                if field not in record:
                    raise ValueError(f"Dataset line {number} lacks {field}")

            records.append(record)

    if not records:
        raise ValueError("Golden dataset is empty.")
    return records


def normalize(value):
    return re.sub(r"\s+", " ", str(value).lower()).strip()


def document_match(result, record):
    actual = normalize(Path(str(result.get("title", "")).replace("\\", "/")).name)
    expected = normalize(Path(str(record["document"]).replace("\\", "/")).name)
    return actual == expected or actual in expected or expected in actual


def page_match(result, record):
    try:
        start = int(result.get("page", 0))
        end = int(result.get("page_end", start))
        return any(start <= int(p) <= end for p in record["expected_pages"])
    except (TypeError, ValueError):
        return False


def relevant(result, record):
    content = normalize(result.get("content", ""))
    return (
        document_match(result, record)
        and page_match(result, record)
        and any(normalize(p) in content for p in record["must_retrieve"])
    )


def query_metrics(results, record):
    metrics = {}
    for k in K:
        top = results[:k]
        hits = sum(relevant(item, record) for item in top)
        metrics[str(k)] = {
            "precision_proxy": round(hits / k, 4),
            "page_hit": any(
                document_match(item, record) and page_match(item, record)
                for item in top
            ),
        }

        combined = " ".join(
            normalize(item.get("content", ""))
            for item in top
            if document_match(item, record)
        )
        phrases = [normalize(p) for p in record["must_retrieve"]]
        metrics[str(k)]["evidence_coverage"] = round(
            sum(p in combined for p in phrases) / max(1, len(phrases)), 4
        )

    reciprocal_rank = 0.0
    for rank, item in enumerate(results, 1):
        if relevant(item, record):
            reciprocal_rank = 1.0 / rank
            break

    metrics["mrr"] = round(reciprocal_rank, 4)
    return metrics


def call_api(question, token, timeout):
    payload = json.dumps({"query": question, "limit": 10}).encode()
    request = Request(
        f"{API_URL}/v1/search",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    started = time.perf_counter()
    try:
        with urlopen(request, timeout=timeout) as response:
            status = response.status
            body = response.read().decode("utf-8")
    except HTTPError as exc:
        raise RuntimeError(
            f"API HTTP {exc.code}: {exc.read().decode(errors='replace')[:500]}"
        ) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"API request failed: {exc}") from exc

    elapsed = (time.perf_counter() - started) * 1000
    if status != 200:
        raise RuntimeError(f"Unexpected API status: {status}")

    result = json.loads(body)
    if not isinstance(result.get("results"), list):
        raise RuntimeError("API response has no results list.")

    return result, round(elapsed, 3)


def percentile(values, percent):
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, math.ceil(percent / 100 * len(ordered)) - 1)
    return round(ordered[index], 3)


def latency_summary(values):
    return {
        "count": len(values),
        "min_ms": round(min(values), 3),
        "mean_ms": round(statistics.mean(values), 3),
        "median_ms": round(statistics.median(values), 3),
        "p50_ms": percentile(values, 50),
        "p95_ms": percentile(values, 95),
        "p99_ms": percentile(values, 99),
        "max_ms": round(max(values), 3),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()

    if not 1 <= args.repeats <= 20:
        raise ValueError("--repeats must be between 1 and 20.")

    token = load_env()
    dataset = load_dataset()

    cold_latencies = []
    repeated_latencies = []
    query_records = []
    total_cross_encoder = 0
    total_results = 0

    print("\nPHASE 3 READ-ONLY HARDENING BASELINE")
    print(f"Questions: {len(dataset)}")
    print(f"Repeated requests per question: {args.repeats}")
    print("Token: loaded (hidden)\n")

    for number, record in enumerate(dataset, 1):
        question = record["question"]
        print(f"[{number}/{len(dataset)}] {record.get('id', 'unknown')}")

        # First request: cold relative to this benchmark run.
        first, elapsed = call_api(question, token, args.timeout)
        cold_latencies.append(elapsed)

        results = first["results"]
        metrics = query_metrics(results, record)

        methods = {}
        for item in results:
            method = item.get("reranking_method", "unknown")
            methods[method] = methods.get(method, 0) + 1

        total_cross_encoder += methods.get("flashrank_cross_encoder", 0)
        total_results += len(results)

        repeated = []
        for _ in range(args.repeats):
            response, repeat_ms = call_api(question, token, args.timeout)
            repeated.append(repeat_ms)
            repeated_latencies.append(repeat_ms)

        query_records.append({
            "id": record.get("id", "unknown"),
            "question": question,
            "first_request_ms": elapsed,
            "repeated_request_ms": repeated,
            "retrieval_method": first.get("retrieval_method"),
            "semantic_vector_search": first.get("semantic_vector_search"),
            "reranking_methods": methods,
            "result_count": len(results),
            "metrics": metrics,
        })

        print(
            f"    First: {elapsed:.1f} ms | "
            f"Repeated mean: {statistics.mean(repeated):.1f} ms | "
            f"MRR: {metrics['mrr']:.3f} | "
            f"Reranker: {methods}"
        )

    output = {
        "benchmark": "RegulaSense Phase 3 Read-only Hardening Baseline",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "api_url": API_URL,
        "dataset": str(DATASET.relative_to(ROOT)),
        "question_count": len(dataset),
        "repeats_per_question": args.repeats,
        "relevance_definition": (
            "Proxy relevance: expected document, expected page overlap, "
            "and at least one required phrase. Not human-judged ground truth."
        ),
        "latency": {
            "first_request": latency_summary(cold_latencies),
            "repeated_request": latency_summary(repeated_latencies),
        },
        "reranker": {
            "cross_encoder_results": total_cross_encoder,
            "total_results": total_results,
        },
        "queries": query_records,
    }

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"phase3_hardening_baseline_{timestamp}.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("\nLATENCY SUMMARY")
    print(json.dumps(output["latency"], indent=2))
    print("\nRERANKER SUMMARY")
    print(json.dumps(output["reranker"], indent=2))
    print(f"\nSaved without overwriting existing results:\n{output_path}")


if __name__ == "__main__":
    main()
