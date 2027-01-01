from __future__ import annotations

import argparse
import json
import math
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DATASET_DIR = ROOT / "experiments" / "datasets"
RESULTS_DIR = ROOT / "experiments" / "results"

# Prefer the complete independently human-labelled threshold dataset.
HUMAN_DATASETS = [
    "phase3_threshold_judgments.jsonl",
    "phase3_manual_review.jsonl",
]

K_VALUES = (3, 5, 8, 10)
VALID_RELEVANCE = {0, 1, 2, 3}
BINARY_RELEVANCE_CUTOFF = 2


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []

    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, 1):
            if not line.strip():
                continue

            try:
                value = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON in {path}, line {line_number}: {exc}"
                ) from exc

            if not isinstance(value, dict):
                raise ValueError(
                    f"Expected JSON object in {path}, line {line_number}"
                )

            records.append(value)

    return records


def has_human_labels(records: list[dict[str, Any]]) -> bool:
    for record in records:
        candidates = record.get("candidates", [])

        if isinstance(candidates, list):
            if any(
                isinstance(candidate, dict)
                and candidate.get("human_relevance") is not None
                for candidate in candidates
            ):
                return True

        elif record.get("human_relevance") is not None:
            return True

    return False


def choose_human_dataset(requested: str | None = None) -> Path:
    if requested:
        path = Path(requested)

        if not path.is_absolute():
            path = ROOT / path

        if not path.exists():
            raise FileNotFoundError(f"Dataset not found: {path}")

        records = load_jsonl(path)

        if not has_human_labels(records):
            raise RuntimeError(
                f"No human_relevance labels found in {path}"
            )

        print(f"Selected judgment source: {path}")
        return path

    for filename in HUMAN_DATASETS:
        path = DATASET_DIR / filename

        if not path.exists():
            continue

        records = load_jsonl(path)

        if has_human_labels(records):
            print(f"Selected judgment source: {path}")
            return path

        print(f"Skipping dataset without human labels: {filename}")

    raise FileNotFoundError(
        "No independently human-labelled dataset found."
    )


def normalize_records(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """
    Supports nested candidate datasets and flattened manual-review files.

    Only human_relevance is accepted as ground truth.
    Automated relevance and provisional_relevance are never used.
    """

    grouped: dict[str, dict[str, Any]] = {}

    for record in records:
        query_id = record.get("query_id") or record.get("id")

        if not query_id:
            raise ValueError("A record has no query_id or id.")

        query_id = str(query_id)

        group = grouped.setdefault(
            query_id,
            {
                "query_id": query_id,
                "question": record.get("question", ""),
                "candidates": [],
                "distance_method": record.get("distance_method"),
            },
        )

        nested = record.get("candidates")

        if isinstance(nested, list):
            group["candidates"].extend(
                candidate
                for candidate in nested
                if isinstance(candidate, dict)
            )
        else:
            group["candidates"].append(record)

    output = []

    for query_id, group in grouped.items():
        candidates = []
        seen_chunks = set()

        for candidate in group["candidates"]:
            relevance = candidate.get("human_relevance")

            # Exclude unreviewed candidates.
            if relevance is None:
                continue

            if (
                isinstance(relevance, bool)
                or not isinstance(relevance, int)
                or relevance not in VALID_RELEVANCE
            ):
                raise ValueError(
                    f"Invalid human_relevance for {query_id}: "
                    f"{relevance!r}. Expected integer 0, 1, 2, or 3."
                )

            distance = candidate.get("distance")

            if distance is not None:
                try:
                    distance = float(distance)
                except (ValueError, TypeError):
                    raise ValueError(
                        f"Invalid distance for query {query_id}: "
                        f"{distance!r}"
                    )

                if not math.isfinite(distance):
                    raise ValueError(
                        f"Non-finite distance for query {query_id}."
                    )

            rank = candidate.get("rank")

            if rank is not None:
                try:
                    rank = int(rank)
                except (ValueError, TypeError):
                    raise ValueError(
                        f"Invalid rank for query {query_id}: {rank!r}"
                    )

                if rank < 1:
                    raise ValueError(
                        f"Rank must be positive for query {query_id}."
                    )

            chunk_id = candidate.get("chunk_id")

            # Avoid counting an identical chunk twice in one query.
            if chunk_id and chunk_id in seen_chunks:
                raise ValueError(
                    f"Duplicate chunk_id {chunk_id} in query {query_id}."
                )

            if chunk_id:
                seen_chunks.add(chunk_id)

            candidates.append(
                {
                    "rank": rank,
                    "distance": distance,
                    "relevance": relevance,
                    "chunk_id": chunk_id,
                    "document": candidate.get("document"),
                    "page": candidate.get("page"),
                    "page_end": candidate.get("page_end"),
                }
            )

        if not candidates:
            continue

        # Exact cosine distance: lower distance means a better match.
        if all(item["distance"] is not None for item in candidates):
            candidates.sort(
                key=lambda item: (
                    item["distance"],
                    item["chunk_id"] or "",
                )
            )
            ranking_method = "ascending_exact_cosine_distance"

        elif all(item["rank"] is not None for item in candidates):
            candidates.sort(key=lambda item: item["rank"])
            ranking_method = "provided_rank"

        else:
            raise ValueError(
                f"Query {query_id} has neither complete distance "
                "values nor complete explicit ranks."
            )

        for index, candidate in enumerate(candidates, 1):
            candidate["evaluation_rank"] = index

        output.append(
            {
                "query_id": query_id,
                "question": group["question"],
                "distance_method": group["distance_method"],
                "ranking_method": ranking_method,
                "candidates": candidates,
            }
        )

    return output


def dcg(values: list[int]) -> float:
    return sum(
        (2**value - 1) / math.log2(index + 2)
        for index, value in enumerate(values)
    )


def evaluate_query(record: dict[str, Any]) -> dict[str, Any]:
    candidates = record["candidates"]
    relevances = [item["relevance"] for item in candidates]

    relevant_total = sum(
        value >= BINARY_RELEVANCE_CUTOFF
        for value in relevances
    )

    metrics = {}

    for k in K_VALUES:
        top = relevances[:k]
        relevant_found = sum(
            value >= BINARY_RELEVANCE_CUTOFF
            for value in top
        )

        # Precision denominator is the number actually returned.
        precision = (
            relevant_found / len(top)
            if top else 0.0
        )

        recall = (
            relevant_found / relevant_total
            if relevant_total else 0.0
        )

        ideal = sorted(relevances, reverse=True)[:k]

        actual_dcg = dcg(top)
        ideal_dcg = dcg(ideal)

        ndcg = (
            actual_dcg / ideal_dcg
            if ideal_dcg else 0.0
        )

        metrics[f"precision@{k}"] = precision
        metrics[f"candidate_pool_recall@{k}"] = recall
        metrics[f"ndcg@{k}"] = ndcg

    first_relevant_rank = next(
        (
            rank
            for rank, relevance in enumerate(relevances, 1)
            if relevance >= BINARY_RELEVANCE_CUTOFF
        ),
        None,
    )

    metrics["mrr"] = (
        1.0 / first_relevant_rank
        if first_relevant_rank else 0.0
    )

    metrics["relevant_candidates"] = relevant_total
    metrics["candidate_count"] = len(candidates)
    metrics["first_relevant_rank"] = first_relevant_rank

    return metrics


def aggregate_metrics(
    evaluated: list[dict[str, Any]],
) -> dict[str, float]:
    names = [
        "mrr",
        *[f"precision@{k}" for k in K_VALUES],
        *[f"candidate_pool_recall@{k}" for k in K_VALUES],
        *[f"ndcg@{k}" for k in K_VALUES],
    ]

    return {
        name: round(
            statistics.mean(
                item["metrics"][name] for item in evaluated
            ),
            4,
        )
        for name in names
    }


def build_report(
    source: Path,
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    evaluated = []
    relevance_distribution = Counter()
    documents = Counter()
    total_candidates = 0

    for record in records:
        metrics = evaluate_query(record)

        evaluated.append(
            {
                "query_id": record["query_id"],
                "question": record["question"],
                "ranking_method": record["ranking_method"],
                "metrics": metrics,
            }
        )

        total_candidates += len(record["candidates"])

        for candidate in record["candidates"]:
            relevance_distribution[candidate["relevance"]] += 1

            if candidate.get("document"):
                documents[candidate["document"]] += 1

    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "evaluation": "independently_human_labelled_retrieval",
        "source_file": str(source.relative_to(ROOT)),
        "query_count": len(evaluated),
        "candidate_count": total_candidates,
        "binary_relevance_cutoff": BINARY_RELEVANCE_CUTOFF,
        "ranking_method": (
            "Ascending exact cosine distance where available; "
            "lower distance ranks first."
        ),
        "relevance_scale": {
            "0": "irrelevant",
            "1": "marginally relevant",
            "2": "relevant",
            "3": "highly relevant",
        },
        "recall_definition": (
            "Candidate-pool recall: relevant judged candidates retrieved "
            "in the top K divided by all relevant judged candidates "
            "in that query's labelled candidate pool. Not corpus recall."
        ),
        "aggregate_metrics": aggregate_metrics(evaluated),
        "relevance_distribution": {
            str(score): relevance_distribution[score]
            for score in range(4)
        },
        "document_distribution": dict(documents),
        "per_query": evaluated,
        "limitations": [
            "Evaluation covers only the included human-judged queries.",
            "Candidate-pool recall is not corpus-wide recall.",
            "Unlabelled candidates are excluded.",
            "Ranking metrics use exact cosine distance where available.",
            "Page-hit rate, citation precision, and claim-support accuracy "
            "require separate evidence-level evaluation.",
        ],
    }


def write_outputs(report: dict[str, Any]) -> None:
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    json_path = (
        RESULTS_DIR
        / f"phase3_complete_human_evaluation_{timestamp}.json"
    )

    markdown_path = (
        RESULTS_DIR
        / f"phase3_complete_human_evaluation_{timestamp}.md"
    )

    json_path.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    lines = [
        "# Phase 3 — Human-Judged Retrieval Evaluation",
        "",
        f"- Generated: {report['created_at']}",
        f"- Source: `{report['source_file']}`",
        f"- Queries: {report['query_count']}",
        f"- Judged candidates: {report['candidate_count']}",
        f"- Binary relevance cutoff: "
        f"{report['binary_relevance_cutoff']} (scores 2–3)",
        f"- Ranking: {report['ranking_method']}",
        "",
        "## Aggregate metrics",
        "",
        "| Metric | Score |",
        "|---|---:|",
    ]

    for name, value in report["aggregate_metrics"].items():
        lines.append(f"| {name} | {value:.4f} |")

    lines.extend(
        [
            "",
            "## Relevance distribution",
            "",
            "| Score | Meaning | Candidates |",
            "|---:|---|---:|",
            "| 0 | Irrelevant | "
            + str(report["relevance_distribution"]["0"]) + " |",
            "| 1 | Marginally relevant | "
            + str(report["relevance_distribution"]["1"]) + " |",
            "| 2 | Relevant | "
            + str(report["relevance_distribution"]["2"]) + " |",
            "| 3 | Highly relevant | "
            + str(report["relevance_distribution"]["3"]) + " |",
            "",
            "## Per-query metrics",
            "",
            "| Query ID | Candidates | MRR | P@5 | Recall@5 | nDCG@5 |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )

    for item in report["per_query"]:
        metrics = item["metrics"]

        lines.append(
            f"| {item['query_id']} "
            f"| {metrics['candidate_count']} "
            f"| {metrics['mrr']:.4f} "
            f"| {metrics['precision@5']:.4f} "
            f"| {metrics['candidate_pool_recall@5']:.4f} "
            f"| {metrics['ndcg@5']:.4f} |"
        )

    lines.extend(
        [
            "",
            "## Evaluation limitations",
            "",
            *[f"- {item}" for item in report["limitations"]],
            "",
        ]
    )

    markdown_path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    print("\nReports generated:")
    print(json_path)
    print(markdown_path)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate independently human-labelled Phase 3 retrieval."
    )
    parser.add_argument(
        "--dataset",
        default=None,
        help="Optional JSONL dataset path. Defaults to the first usable "
             "human-labelled dataset.",
    )
    args = parser.parse_args()

    print("=" * 65)
    print("REGULASENSE — PHASE 3 HUMAN-JUDGED RETRIEVAL EVALUATION")
    print("=" * 65)

    source = choose_human_dataset(args.dataset)
    raw_records = load_jsonl(source)

    print(f"Raw records: {len(raw_records)}")

    records = normalize_records(raw_records)

    if not records:
        raise RuntimeError(
            "No independently human-labelled candidates found."
        )

    total_candidates = sum(
        len(record["candidates"]) for record in records
    )

    print(f"Human-judged queries: {len(records)}")
    print(f"Human-judged candidates: {total_candidates}")

    report = build_report(source, records)

    print("\nAGGREGATE METRICS")
    print("-" * 40)

    for name, value in report["aggregate_metrics"].items():
        print(f"{name:30s} {value:.4f}")

    print("\nRELEVANCE DISTRIBUTION")

    for score, count in report["relevance_distribution"].items():
        print(f"{score}: {count}")

    write_outputs(report)

    print("\nEvaluation completed.")
    print("Recall reported here is candidate-pool recall, not corpus recall.")


if __name__ == "__main__":
    main()
