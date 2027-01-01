"""Phase 3 retrieval benchmark for RegulaSense.

Run:
    python scripts/run_phase3_benchmark.py --mode baseline
    python scripts/run_phase3_benchmark.py --mode advanced
    python scripts/run_phase3_benchmark.py --mode compare
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys
import time
import unicodedata
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
DATASET_PATH = ROOT / "experiments" / "datasets" / "phase2_golden_questions.jsonl"
RESULTS_DIR = ROOT / "experiments" / "results"

K_VALUES = (3, 5, 8, 10)
DEFAULT_LIMIT = 10
DEFAULT_API_URL = "http://localhost:8000"


def load_env_file() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


def normalize(value: str) -> str:
    """Normalize Unicode text, punctuation and whitespace for matching."""
    value = unicodedata.normalize("NFKC", value)

    value = value.translate(
        str.maketrans({
            "\u2018": "'",  # Left single quotation mark
            "\u2019": "'",  # Right single quotation mark
            "\u201b": "'",  # Single high-reversed-9 quotation mark
            "\u02bc": "'",  # Modifier letter apostrophe
            "\u201c": '"',  # Left double quotation mark
            "\u201d": '"',  # Right double quotation mark
        })
    )

    return re.sub(r"\s+", " ", value.casefold()).strip()


def normalize_filename(value: str) -> str:
    return normalize(Path(value.replace("\\", "/")).name)


def document_matches(actual: str, expected: str) -> bool:
    actual_name = normalize_filename(actual)
    expected_name = normalize_filename(expected)
    return (
        actual_name == expected_name
        or actual_name in expected_name
        or expected_name in actual_name
    )


def load_dataset() -> list[dict]:
    if not DATASET_PATH.exists():
        raise FileNotFoundError(f"Golden dataset not found: {DATASET_PATH}")

    records = []

    with DATASET_PATH.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON on dataset line {line_number}: {exc}"
                ) from exc

            required = ("question", "document", "must_retrieve", "expected_pages")
            missing = [key for key in required if key not in record]

            if missing:
                raise ValueError(
                    f"Dataset line {line_number} is missing fields: {missing}"
                )

            records.append(record)

    if not records:
        raise ValueError("The golden-question dataset is empty.")

    return records


def get_auth_token() -> str:
    load_env_file()
    token = os.getenv("DEV_AUTH_TOKEN")

    if not token:
        raise RuntimeError(
            "DEV_AUTH_TOKEN was not found in .env or the environment."
        )

    return token


def call_search_api(
    question: str,
    limit: int,
    api_url: str,
    token: str,
    timeout: int,
) -> tuple[dict, float]:
    url = f"{api_url.rstrip('/')}/v1/search"

    payload = json.dumps(
        {"query": question, "limit": limit}
    ).encode("utf-8")

    request = Request(
        url,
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
            response_body = response.read().decode("utf-8")
            status_code = response.status
    except HTTPError as exc:
        error_body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(
            f"Search API returned HTTP {exc.code}: {error_body[:1000]}"
        ) from exc
    except URLError as exc:
        raise RuntimeError(
            f"Could not reach API at {url}: {exc.reason}"
        ) from exc

    elapsed_ms = (time.perf_counter() - started) * 1000

    if status_code != 200:
        raise RuntimeError(f"Unexpected search API status: {status_code}")

    try:
        result = json.loads(response_body)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Search API returned invalid JSON.") from exc

    if not isinstance(result, dict) or not isinstance(result.get("results"), list):
        raise RuntimeError("Search API response does not contain a results list.")

    return result, round(elapsed_ms, 3)


def result_matches_document(result: dict, record: dict) -> bool:
    return document_matches(
        str(result.get("title", "")),
        str(record["document"]),
    )


def result_matches_page(result: dict, expected_pages: list[int]) -> bool:
    try:
        start = int(result.get("page", 0))
        end = int(result.get("page_end", start))
    except (TypeError, ValueError):
        return False

    return any(start <= int(page) <= end for page in expected_pages)


def result_contains_required_evidence(
    result: dict,
    required_phrases: list[str],
) -> bool:
    content = normalize(str(result.get("content", "")))
    return any(
        normalize(str(phrase)) in content
        for phrase in required_phrases
        if str(phrase).strip()
    )


def is_proxy_relevant(result: dict, record: dict) -> bool:
    return (
        result_matches_document(result, record)
        and result_matches_page(result, record["expected_pages"])
        and result_contains_required_evidence(
            result, record["must_retrieve"]
        )
    )


def evidence_coverage(results: list[dict], record: dict, k: int) -> float:
    top_results = results[:k]

    matching_content = " ".join(
        normalize(str(result.get("content", "")))
        for result in top_results
        if result_matches_document(result, record)
    )

    required = [
        normalize(str(phrase))
        for phrase in record["must_retrieve"]
        if str(phrase).strip()
    ]

    if not required:
        return 0.0

    found = sum(1 for phrase in required if phrase in matching_content)
    return found / len(required)


def facet_coverage(
    results: list[dict],
    record: dict,
    k: int,
) -> dict[str, float]:
    """Measure evidence coverage independently for each answer facet."""
    expected_evidence = record.get("expected_evidence", {})

    if not isinstance(expected_evidence, dict):
        return {}

    top_results = results[:k]

    matching_content = " ".join(
        normalize(str(result.get("content", "")))
        for result in top_results
        if result_matches_document(result, record)
        and result_matches_page(result, record["expected_pages"])
    )

    coverage = {}

    for facet, phrases in expected_evidence.items():
        valid_phrases = [
            normalize(str(phrase))
            for phrase in phrases
            if str(phrase).strip()
        ]

        if not valid_phrases:
            coverage[facet] = 0.0
            continue

        found = sum(
            1 for phrase in valid_phrases
            if phrase in matching_content
        )

        coverage[facet] = round(found / len(valid_phrases), 4)

    return coverage


def multi_chunk_evidence_coverage(
    results: list[dict],
    record: dict,
    k: int,
) -> float:
    """Measure the proportion of answer facets with supporting evidence."""
    coverage = facet_coverage(results, record, k)

    if not coverage:
        return 0.0

    covered_facets = sum(
        1 for score in coverage.values()
        if score > 0
    )

    return round(covered_facets / len(coverage), 4)


def facet_first_relevant_rank(
    results: list[dict],
    record: dict,
    k: int,
) -> dict[str, int | None]:
    """Return the first supporting result rank for each expected facet."""
    expected_evidence = record.get("expected_evidence", {})

    if not isinstance(expected_evidence, dict):
        return {}

    ranks = {}

    for facet, phrases in expected_evidence.items():
        valid_phrases = [
            normalize(str(phrase))
            for phrase in phrases
            if str(phrase).strip()
        ]

        first_rank = None

        for rank, result in enumerate(results[:k], start=1):
            if not result_matches_document(result, record):
                continue

            if not result_matches_page(result, record["expected_pages"]):
                continue

            content = normalize(str(result.get("content", "")))

            if any(phrase in content for phrase in valid_phrases):
                first_rank = rank
                break

        ranks[facet] = first_rank

    return ranks


def facet_mrr_at_k(
    results: list[dict],
    record: dict,
    k: int,
) -> float:
    """Calculate mean reciprocal rank across expected answer facets."""
    ranks = facet_first_relevant_rank(results, record, k)

    if not ranks:
        return 0.0

    reciprocal_ranks = [
        1.0 / rank if rank is not None else 0.0
        for rank in ranks.values()
    ]

    return round(
        sum(reciprocal_ranks) / len(reciprocal_ranks),
        4,
    )


def precision_at_k(results: list[dict], record: dict, k: int) -> float:
    top_results = results[:k]
    if not top_results:
        return 0.0

    relevant = sum(
        1 for result in top_results
        if is_proxy_relevant(result, record)
    )
    return relevant / k


def reciprocal_rank(results: list[dict], record: dict) -> float:
    for rank, result in enumerate(results, start=1):
        if is_proxy_relevant(result, record):
            return 1.0 / rank
    return 0.0


def ndcg_at_k(results: list[dict], record: dict, k: int) -> float:
    gains = [
        1.0 if is_proxy_relevant(result, record) else 0.0
        for result in results[:k]
    ]

    dcg = sum(
        gain / math.log2(rank + 1)
        for rank, gain in enumerate(gains, start=1)
    )

    ideal_relevant = sum(1 for gain in gains if gain > 0)
    ideal_gains = [1.0] * min(ideal_relevant, k)

    idcg = sum(
        gain / math.log2(rank + 1)
        for rank, gain in enumerate(ideal_gains, start=1)
    )

    return dcg / idcg if idcg else 0.0


def page_hit_at_k(results: list[dict], record: dict, k: int) -> bool:
    return any(
        result_matches_document(result, record)
        and result_matches_page(result, record["expected_pages"])
        for result in results[:k]
    )


def reranking_diagnostics(results: list[dict]) -> dict:
    methods = {}
    cross_encoder_scores = []
    heuristic_scores = []

    for result in results:
        method = str(result.get("reranking_method", "not_exposed"))
        methods[method] = methods.get(method, 0) + 1

        score = result.get("cross_encoder_score")
        if score is not None:
            try:
                cross_encoder_scores.append(float(score))
            except (TypeError, ValueError):
                pass

        heuristic = result.get("rerank_score")
        if heuristic is not None:
            try:
                heuristic_scores.append(float(heuristic))
            except (TypeError, ValueError):
                pass

    cross_encoder_count = methods.get("flashrank_cross_encoder", 0)

    return {
        "methods": methods,
        "cross_encoder_result_count": cross_encoder_count,
        "cross_encoder_score_count": len(cross_encoder_scores),
        "cross_encoder_score_min": (
            round(min(cross_encoder_scores), 6)
            if cross_encoder_scores else None
        ),
        "cross_encoder_score_max": (
            round(max(cross_encoder_scores), 6)
            if cross_encoder_scores else None
        ),
        "heuristic_score_count": len(heuristic_scores),
        "reranker_metadata_exposed": any(
            key in result
            for result in results
            for key in (
                "reranking_method",
                "cross_encoder_score",
                "rerank_score",
            )
        ),
        "cross_encoder_used": cross_encoder_count > 0,
    }


def calculate_query_metrics(
    api_response: dict,
    record: dict,
    latency_ms: float,
) -> dict:
    results = api_response.get("results", [])

    metrics = {
        "question_id": record.get("id", "unknown"),
        "question": record["question"],
        "document": record["document"],
        "result_count": len(results),
        "latency_ms": latency_ms,
        "retrieval_method": api_response.get("retrieval_method"),
        "semantic_vector_search": api_response.get(
            "semantic_vector_search", False
        ),
        "reranking": reranking_diagnostics(results),
        "metrics_at_k": {},
    }

    for k in K_VALUES:
        metrics["metrics_at_k"][str(k)] = {
            "evidence_coverage": round(
                evidence_coverage(results, record, k), 4
            ),
            "multi_chunk_evidence_coverage": (
                multi_chunk_evidence_coverage(results, record, k)
            ),
            "facet_coverage": facet_coverage(results, record, k),
            "facet_first_relevant_rank": facet_first_relevant_rank(
                results, record, k
            ),
            "facet_mrr": facet_mrr_at_k(results, record, k),
            "precision_proxy": round(
                precision_at_k(results, record, k), 4
            ),
            "ndcg_proxy": round(
                ndcg_at_k(results, record, k), 4
            ),
            "page_hit": page_hit_at_k(results, record, k),
        }

    metrics["mrr"] = round(reciprocal_rank(results, record), 4)
    return metrics


def save_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )


def run_benchmark(
    mode: str,
    api_url: str,
    limit: int,
    timeout: int,
    output_name: str | None = None,
) -> Path:
    token = get_auth_token()
    dataset = load_dataset()
    query_results = []

    print(f"\nPhase 3 benchmark: {mode}")
    print(f"Dataset questions: {len(dataset)}")
    print(f"API: {api_url}")
    print(f"Result limit: {limit}")
    print("Authentication token: loaded (hidden)\n")

    for index, record in enumerate(dataset, start=1):
        question = record["question"]

        print(
            f"[{index}/{len(dataset)}] "
            f"{record.get('id', 'unknown')}: {question}"
        )

        response, latency_ms = call_search_api(
            question, limit, api_url, token, timeout
        )

        metrics = calculate_query_metrics(
            response, record, latency_ms
        )

        query_results.append({
            **metrics,
            # Preserve the full API result objects, including reranker fields.
            "results": response["results"],
            "api_reranking_metadata": {
                "reranker_enabled_field_present": all(
                    "reranking_method" in result
                    for result in response["results"]
                ),
                "methods": metrics["reranking"]["methods"],
            },
        })

        reranking = metrics["reranking"]

        print(
            f"    Results: {metrics['result_count']} | "
            f"Latency: {latency_ms:.2f} ms | "
            f"MRR: {metrics['mrr']:.3f} | "
            f"Method: {metrics['retrieval_method']}"
        )

        print(
            f"    Reranking: {reranking['methods']} | "
            f"Cross-encoder scores: "
            f"{reranking['cross_encoder_score_count']}"
        )

    output = {
        "benchmark": "RegulaSense Phase 3 Retrieval Benchmark",
        "mode": mode,
        "api_url": api_url,
        "dataset": str(DATASET_PATH.relative_to(ROOT)),
        "question_count": len(query_results),
        "result_limit": limit,
        "k_values": list(K_VALUES),
        "relevance_definition": (
            "Proxy relevant means expected document, expected page overlap, "
            "and at least one required evidence phrase in the chunk. "
            "This is not human-judged ground truth."
        ),
        "queries": query_results,
    }

    if output_name:
        if Path(output_name).name != output_name:
            raise ValueError("Output name must be a filename, not a path.")
        if not output_name.endswith(".json"):
            raise ValueError("Output name must end with .json.")

    output_path = RESULTS_DIR / (
        output_name or f"phase3_{mode}.json"
    )
    save_json(output_path, output)

    total_cross_encoder = sum(
        q["reranking"]["cross_encoder_result_count"]
        for q in query_results
    )
    total_scores = sum(
        q["reranking"]["cross_encoder_score_count"]
        for q in query_results
    )

    print("\nRERANKER SUMMARY")
    print(f"Cross-encoder results: {total_cross_encoder}")
    print(f"Cross-encoder scores: {total_scores}")

    if total_cross_encoder == 0:
        print(
            "WARNING: No FlashRank results were exposed by the API. "
            "Check API restart, configuration and server logs."
        )

    print(f"\nSaved benchmark results: {output_path}")
    return output_path


def average(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def summarize_run(data: dict) -> dict:
    queries = data["queries"]

    summary = {
        "mode": data["mode"],
        "question_count": len(queries),
        "average_latency_ms": round(
            average([float(q["latency_ms"]) for q in queries]), 3
        ),
        "average_mrr": round(
            average([float(q["mrr"]) for q in queries]), 4
        ),
        "vector_search_queries": sum(
            1 for q in queries if q["semantic_vector_search"]
        ),
        "cross_encoder_queries": sum(
            1 for q in queries
            if q.get("reranking", {}).get("cross_encoder_used", False)
        ),
        "cross_encoder_results": sum(
            q.get("reranking", {}).get("cross_encoder_result_count", 0)
            for q in queries
        ),
    }


    for k in K_VALUES:
        key = str(k)

        for metric in (
            "evidence_coverage",
            "precision_proxy",
            "ndcg_proxy",
            "page_hit",
            "multi_chunk_evidence_coverage",
            "facet_mrr",
        ):
            summary[f"{metric}_at_{k}"] = round(
                average([
                    float(q["metrics_at_k"][key][metric])
                    for q in queries
                    if metric in q["metrics_at_k"][key]
                ]),
                4,
            )

        facets = {}

        for query in queries:
            query_facets = query["metrics_at_k"][key].get(
                "facet_coverage", {}
            )

            for facet, score in query_facets.items():
                facets.setdefault(facet, []).append(float(score))

        summary[f"facet_coverage_at_{k}"] = {
            facet: round(average(scores), 4)
            for facet, scores in facets.items()
        }

    return summary


def compare_runs() -> None:
    baseline_path = RESULTS_DIR / "phase3_baseline.json"
    advanced_path = RESULTS_DIR / "phase3_advanced.json"

    if not baseline_path.exists() or not advanced_path.exists():
        raise FileNotFoundError(
            "Both benchmark files are required. Run baseline and advanced first."
        )

    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    advanced = json.loads(advanced_path.read_text(encoding="utf-8"))

    baseline_summary = summarize_run(baseline)
    advanced_summary = summarize_run(advanced)

    if baseline_summary["question_count"] != advanced_summary["question_count"]:
        raise ValueError(
            "Baseline and advanced runs have different question counts."
        )

    comparison = {
        "benchmark": "RegulaSense Phase 3 Retrieval Comparison",
        "baseline": baseline_summary,
        "advanced": advanced_summary,
        "delta_advanced_minus_baseline": {},
    }

    for key, baseline_value in baseline_summary.items():
        if key in ("mode", "question_count"):
            continue

        advanced_value = advanced_summary[key]
        if isinstance(baseline_value, (int, float)):
            comparison["delta_advanced_minus_baseline"][key] = round(
                advanced_value - baseline_value, 4
            )

    output_path = RESULTS_DIR / "phase3_comparison.json"
    save_json(output_path, comparison)

    print("\nPHASE 3 BENCHMARK COMPARISON")
    print("=" * 78)
    print(f"{'Metric':<34} {'Baseline':>12} {'Advanced':>12} {'Change':>12}")
    print("-" * 78)

    metric_keys = [
        "average_latency_ms",
        "average_mrr",
        "evidence_coverage_at_3",
        "evidence_coverage_at_5",
        "evidence_coverage_at_8",
        "evidence_coverage_at_10",
        "precision_proxy_at_5",
        "ndcg_proxy_at_5",
        "page_hit_at_5",
        "cross_encoder_queries",
        "cross_encoder_results",
        "multi_chunk_evidence_coverage_at_3",
        "multi_chunk_evidence_coverage_at_5",
        "multi_chunk_evidence_coverage_at_8",
        "multi_chunk_evidence_coverage_at_10",
        "facet_mrr_at_3",
        "facet_mrr_at_5",
        "facet_mrr_at_8",
        "facet_mrr_at_10",
    ]

    for key in metric_keys:
        before = baseline_summary.get(key, 0)
        after = advanced_summary.get(key, 0)
        delta = after - before

        print(
            f"{key:<34} "
            f"{before:>12.4f} "
            f"{after:>12.4f} "
            f"{delta:>+12.4f}"
        )

    print("-" * 78)
    print(f"\nComparison saved: {output_path}")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run and compare Phase 3 retrieval benchmarks."
    )

    parser.add_argument(
        "--mode",
        choices=("baseline", "advanced", "compare"),
        required=True,
    )
    parser.add_argument(
        "--api-url",
        default=os.getenv("REGULASENSE_API_URL", DEFAULT_API_URL),
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        choices=range(1, 21),
    )
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument(
        "--output-name",
        default=None,
        help="Optional custom JSON output filename.",
    )
    args = parser.parse_args()

    try:
        if args.mode == "compare":
            compare_runs()
        else:
            run_benchmark(
                args.mode,
                args.api_url,
                args.limit,
                args.timeout,
                args.output_name,
            )
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        print(f"\nERROR: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
