"""Compare reranker candidate limits without changing application source.

The API is restarted between configurations. Existing database volumes are
never removed. The original .env is restored even if an experiment fails.

Run:
    python scripts/run_reranker_experiment.py --repeats 3 --timeout 180
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
DATASET = ROOT / "experiments/datasets/phase2_golden_questions.jsonl"
OUTPUT_DIR = ROOT / "experiments/results"
API_URL = "http://localhost:8000"
CANDIDATE_LIMITS = (12, 8, 6)


def run_command(args, timeout=900):
    result = subprocess.run(
        args,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"Command failed: {' '.join(args)}\n"
            f"{result.stdout}\n{result.stderr}"
        )
    return result.stdout


def read_env():
    if not ENV_FILE.exists():
        raise RuntimeError(".env file not found.")
    return ENV_FILE.read_text(encoding="utf-8")


def env_token():
    for line in read_env().splitlines():
        if line.strip().startswith("DEV_AUTH_TOKEN="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("DEV_AUTH_TOKEN not found in .env.")


def set_candidate_limit(original, limit):
    lines = original.splitlines()
    output = []
    found = False

    for line in lines:
        if line.strip().startswith("RERANKER_CANDIDATE_LIMIT="):
            output.append(f"RERANKER_CANDIDATE_LIMIT={limit}")
            found = True
        else:
            output.append(line)

    if not found:
        output.append(f"RERANKER_CANDIDATE_LIMIT={limit}")

    ENV_FILE.write_text("\n".join(output) + "\n", encoding="utf-8")


def load_dataset():
    records = []
    for line in DATASET.read_text(encoding="utf-8").splitlines():
        if line.strip():
            records.append(json.loads(line))
    if not records:
        raise RuntimeError("Golden dataset is empty.")
    return records


def request_search(question, token, timeout):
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
            result = json.loads(response.read().decode())
    except (HTTPError, URLError, TimeoutError, OSError) as exc:
        raise RuntimeError(f"Search request failed: {exc}") from exc

    elapsed = (time.perf_counter() - started) * 1000
    if not isinstance(result.get("results"), list):
        raise RuntimeError("Unexpected /v1/search response.")
    return result, elapsed


def normalize(value):
    return " ".join(str(value).lower().split())


def is_relevant(item, record):
    title = normalize(item.get("title", ""))
    expected = normalize(record["document"].replace(".pdf", ""))
    if expected not in title and title not in expected:
        return False

    try:
        start = int(item.get("page", 0))
        end = int(item.get("page_end", start))
        page_hit = any(start <= int(p) <= end for p in record["expected_pages"])
    except (ValueError, TypeError):
        return False

    content = normalize(item.get("content", ""))
    phrase_hit = any(normalize(p) in content for p in record["must_retrieve"])
    return page_hit and phrase_hit


def metrics(results, record):
    ranks = [
        index for index, item in enumerate(results, 1)
        if is_relevant(item, record)
    ]
    mrr = 1 / ranks[0] if ranks else 0.0

    output = {"mrr": round(mrr, 4)}
    for k in (3, 5, 8, 10):
        top = results[:k]
        hits = sum(is_relevant(item, record) for item in top)
        output[f"precision_proxy@{k}"] = round(hits / k, 4)

        combined = " ".join(
            normalize(item.get("content", ""))
            for item in top
        )
        output[f"evidence_coverage@{k}"] = round(
            sum(normalize(p) in combined for p in record["must_retrieve"])
            / max(1, len(record["must_retrieve"])),
            4,
        )

        output[f"page_hit@{k}"] = any(
            is_relevant(item, record) for item in top
        )

    return output


def percentile(values, p):
    values = sorted(values)
    return round(values[max(0, math.ceil(p * len(values)) - 1)], 3)


def summarize(samples):
    return {
        "count": len(samples),
        "mean_ms": round(statistics.mean(samples), 3),
        "p50_ms": percentile(samples, 0.50),
        "p95_ms": percentile(samples, 0.95),
        "p99_ms": percentile(samples, 0.99),
        "max_ms": round(max(samples), 3),
    }


def wait_ready(timeout=180):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urlopen(f"{API_URL}/health/ready", timeout=5) as response:
                if response.status == 200:
                    return
        except Exception:
            time.sleep(3)
    raise RuntimeError("API did not become ready after restart.")


def run_configuration(limit, dataset, token, repeats, timeout):
    print(f"\nTesting reranker_candidate_limit={limit}")

    set_candidate_limit(original_env, limit)
    run_command(["docker", "compose", "up", "-d", "--force-recreate", "api"])
    wait_ready()

    # Warm up model and request path.
    request_search(dataset[0]["question"], token, timeout)

    latencies = []
    query_results = []

    for record in dataset:
        query_latencies = []
        latest_response = None

        for _ in range(repeats):
            latest_response, elapsed = request_search(
                record["question"], token, timeout
            )
            query_latencies.append(round(elapsed, 3))
            latencies.append(elapsed)

        results = latest_response["results"]
        query_metrics = metrics(results, record)

        query_results.append({
            "id": record.get("id"),
            "latency_ms": query_latencies,
            "metrics": query_metrics,
            "result_count": len(results),
            "reranking_methods": sorted({
                item.get("reranking_method", "unknown")
                for item in results
            }),
        })

    aggregate = {}
    metric_names = (
        "mrr",
        "precision_proxy@5",
        "evidence_coverage@5",
        "page_hit@5",
    )

    for name in metric_names:
        aggregate[name] = round(
            statistics.mean(item["metrics"][name] for item in query_results),
            4,
        )

    return {
        "candidate_limit": limit,
        "latency": summarize(latencies),
        "aggregate_metrics": aggregate,
        "queries": query_results,
    }


def main():
    global original_env

    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()

    if not 1 <= args.repeats <= 10:
        raise ValueError("--repeats must be between 1 and 10.")

    original_env = read_env()
    token = env_token()
    dataset = load_dataset()
    experiments = []

    try:
        for limit in CANDIDATE_LIMITS:
            experiments.append(
                run_configuration(
                    limit,
                    dataset,
                    token,
                    args.repeats,
                    args.timeout,
                )
            )
            print(json.dumps(experiments[-1]["aggregate_metrics"], indent=2))
            print(json.dumps(experiments[-1]["latency"], indent=2))
    finally:
        ENV_FILE.write_text(original_env, encoding="utf-8")
        print("\nRestored original .env configuration.")
        try:
            run_command([
                "docker", "compose", "up", "-d", "--force-recreate", "api"
            ])
            wait_ready()
            print("API restored to original configuration.")
        except Exception as exc:
            print(f"WARNING: API restore needs attention: {exc}")
            print("Original .env has been restored.")

    output = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "dataset": str(DATASET.relative_to(ROOT)),
        "repeats_per_question": args.repeats,
        "relevance_note": (
            "Proxy relevance only; not human-judged ground truth."
        ),
        "experiments": experiments,
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    path = OUTPUT_DIR / f"reranker_candidate_experiment_{timestamp}.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")

    print(f"\nSaved experiment results: {path}")


if __name__ == "__main__":
    main()
