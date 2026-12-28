
from __future__ import annotations

import argparse
import asyncio
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from regulasense.db import SessionLocal
from regulasense.embeddings import embed_query


DATASET = Path("/tmp/phase2_golden_questions.jsonl")
OUTPUT = Path("/tmp/phase3_threshold_judgments.jsonl")
RESULTS = Path("/tmp")

THRESHOLDS = (
    0.30, 0.325, 0.35, 0.375, 0.40, 0.425, 0.45,
    0.475, 0.50, 0.525, 0.55, 0.575, 0.60,
    0.625, 0.65, 0.675, 0.70,
)

TOP_K_VALUES = (10, 50, 100)


def load_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def vector_literal(values: list[float]) -> str:
    return "[" + ",".join(str(float(x)) for x in values) + "]"


async def fetch_exact_candidates(db, tenant_id: str, query: str):
    embedding = await embed_query(query)

    if not embedding:
        raise RuntimeError("No query embedding returned.")

    await db.execute(text("SET LOCAL enable_indexscan = off"))
    await db.execute(text("SET LOCAL enable_bitmapscan = off"))

    result = await db.execute(
        text("""
            SELECT
                c.id AS chunk_id,
                c.content,
                c.page_start,
                c.page_end,
                c.chunk_no,
                c.metadata AS chunk_metadata,
                d.title AS document,
                c.embedding <=> CAST(:embedding AS vector) AS distance
            FROM document_chunks c
            JOIN documents d ON d.id = c.document_id
            JOIN document_versions v ON v.id = c.version_id
            WHERE c.tenant_id = CAST(:tenant_id AS uuid)
              AND d.tenant_id = CAST(:tenant_id AS uuid)
              AND v.tenant_id = CAST(:tenant_id AS uuid)
              AND c.embedding IS NOT NULL
              AND c.embedding_status = 'ready'
            ORDER BY distance, c.id
        """),
        {
            "embedding": vector_literal(embedding),
            "tenant_id": tenant_id,
        },
    )

    return [
        {
            "chunk_id": str(r.chunk_id),
            "document": r.document,
            "page": r.page_start,
            "page_end": r.page_end,
            "chunk_no": r.chunk_no,
            "content": r.content or "",
            "distance": float(r.distance),
            "human_relevance": None,
            "human_notes": "",
        }
        for r in result.fetchall()
    ]


async def export_candidates(tenant_id: str):
    questions = load_jsonl(DATASET)
    previous = {}

    if OUTPUT.exists():
        for record in load_jsonl(OUTPUT):
            for candidate in record["candidates"]:
                previous[
                    (record["query_id"], candidate["chunk_id"])
                ] = {
                    "human_relevance": candidate.get("human_relevance"),
                    "human_notes": candidate.get("human_notes", ""),
                }

    exported = []

    async with SessionLocal() as db:
        for i, question in enumerate(questions, 1):
            print(f"[{i}/{len(questions)}] {question['id']}", flush=True)

            async with db.begin_nested():
                candidates = await fetch_exact_candidates(
                    db, tenant_id, question["question"]
                )

            for candidate in candidates:
                candidate.update(
                    previous.get(
                        (question["id"], candidate["chunk_id"]),
                        {},
                    )
                )

            exported.append({
                "query_id": question["id"],
                "question": question["question"],
                "candidate_count": len(candidates),
                "distance_method": "exact_cosine_distance",
                "candidates": candidates,
            })

    OUTPUT.write_text(
        "\n".join(json.dumps(x, ensure_ascii=False) for x in exported) + "\n",
        encoding="utf-8",
    )

    print("Exported queries:", len(exported))
    print("Candidates:", sum(len(x["candidates"]) for x in exported))
    print("Output:", OUTPUT)


def dcg(values: list[int]) -> float:
    import math

    return sum(
        (2 ** value - 1) / math.log2(rank + 2)
        for rank, value in enumerate(values)
    )


def evaluate(records: list[dict], threshold: float, top_k: int):
    per_query = []

    for record in records:
        candidates = sorted(
            record["candidates"],
            key=lambda x: (float(x["distance"]), x["chunk_id"]),
        )

        relevant_total = sum(
            x["human_relevance"] > 0 for x in candidates
        )

        eligible = [
            x for x in candidates
            if float(x["distance"]) <= threshold
        ]

        returned = eligible[:top_k]

        relevant_returned = sum(
            x["human_relevance"] > 0 for x in returned
        )

        precision = (
            relevant_returned / len(returned) if returned else 0.0
        )

        recall = (
            relevant_returned / relevant_total if relevant_total else 0.0
        )

        actual = dcg([x["human_relevance"] for x in returned])
        ideal = dcg(sorted(
            [x["human_relevance"] for x in candidates],
            reverse=True,
        )[:top_k])

        per_query.append({
            "query_id": record["query_id"],
            "relevant_in_corpus": relevant_total,
            "eligible_candidates": len(eligible),
            "returned_candidates": len(returned),
            "relevant_returned": relevant_returned,
            "precision": precision,
            "recall": recall,
            "ndcg": actual / ideal if ideal else 0.0,
            "empty_result": not returned,
        })

    mean_precision = statistics.mean(x["precision"] for x in per_query)
    mean_recall = statistics.mean(x["recall"] for x in per_query)
    mean_ndcg = statistics.mean(x["ndcg"] for x in per_query)

    f1 = (
        2 * mean_precision * mean_recall /
        (mean_precision + mean_recall)
        if mean_precision + mean_recall else 0.0
    )

    return {
        "threshold": threshold,
        "top_k": top_k,
        "mean_precision": round(mean_precision, 4),
        "mean_recall": round(mean_recall, 4),
        "mean_ndcg": round(mean_ndcg, 4),
        "macro_f1": round(f1, 4),
        "queries_with_zero_results": [
            x["query_id"] for x in per_query if x["empty_result"]
        ],
        "per_query": per_query,
    }


def evaluate_threshold(
    records: list[dict],
    threshold: float,
    top_k: int = 10,
) -> dict:
    result = evaluate(records, threshold, top_k)

    return {
        **result,
        "mean_precision_at_10": result["mean_precision"],
        "mean_recall_at_10": result["mean_recall"],
    }


def score(minimum_precision: float, minimum_recall: float):
    records = load_jsonl(OUTPUT)

    if not records:
        raise RuntimeError("No evaluation records found.")

    total = 0

    for record in records:
        for candidate in record["candidates"]:
            total += 1
            value = candidate.get("human_relevance")

            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or value not in (0, 1, 2, 3)
            ):
                raise RuntimeError(
                    f"need human_relevance: "
                    f"{record['query_id']} / {candidate['chunk_id']}"
                )

    evaluations = []

    for top_k in TOP_K_VALUES:
        for threshold in THRESHOLDS:
            evaluations.append(
                evaluate(records, threshold, top_k)
            )

    eligible = [
        x for x in evaluations
        if x["mean_precision"] >= minimum_precision
        and x["mean_recall"] >= minimum_recall
        and not x["queries_with_zero_results"]
    ]

    selected = max(
        eligible,
        key=lambda x: (x["macro_f1"], x["mean_ndcg"]),
    ) if eligible else None

    output = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "evaluation": "human_judged_exact_full_corpus",
        "query_count": len(records),
        "candidate_count": total,
        "top_k_values": list(TOP_K_VALUES),
        "minimum_precision": minimum_precision,
        "minimum_recall": minimum_recall,
        "selected_configuration": selected,
        "selection_status": (
            "candidate_selected" if selected
            else "no_threshold_met_acceptance_criteria"
        ),
        "evaluations": evaluations,
    }

    path = RESULTS / "phase3_similarity_threshold_human.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")

    print(json.dumps({
        "selection_status": output["selection_status"],
        "selected_threshold": (
            selected["threshold"] if selected else None
        ),
        "selected_top_k": selected["top_k"] if selected else None,
        "evaluation_configurations": len(evaluations),
        "results_file": str(path),
    }, indent=2))


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)

    export_parser = sub.add_parser("export")
    export_parser.add_argument("--tenant-id", required=True)

    score_parser = sub.add_parser("score")
    score_parser.add_argument("--minimum-precision", type=float, default=0.70)
    score_parser.add_argument("--minimum-recall", type=float, default=0.80)

    args = parser.parse_args()

    if args.command == "export":
        asyncio.run(export_candidates(args.tenant_id))
    else:
        score(args.minimum_precision, args.minimum_recall)


if __name__ == "__main__":
    main()
