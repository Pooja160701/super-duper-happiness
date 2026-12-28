from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import text

from regulasense.db import SessionLocal
from regulasense.embeddings import embed_query


EF_SEARCH_VALUES = (40, 64, 100, 150, 200)
TOP_K = 10

DATASET = Path("/tmp/phase2_golden_questions.jsonl")
OUTPUT = Path("/tmp/phase3_hnsw_benchmark.json")


def load_dataset():
    return [
        json.loads(line)
        for line in DATASET.read_text(
            encoding="utf-8"
        ).splitlines()
        if line.strip()
    ]


def vector_literal(values):
    return (
        "["
        + ",".join(str(float(value)) for value in values)
        + "]"
    )


async def retrieve(db, tenant_id, embedding, ef_search, exact):
    await db.execute(
        text("SELECT set_config('hnsw.ef_search', :value, true)"),
        {"value": str(ef_search)},
    )

    if exact:
        await db.execute(
            text("SELECT set_config('enable_indexscan', 'off', true)")
        )
        await db.execute(
            text("SELECT set_config('enable_bitmapscan', 'off', true)")
        )
    else:
        await db.execute(
            text("SELECT set_config('enable_indexscan', 'on', true)")
        )
        await db.execute(
            text("SELECT set_config('enable_bitmapscan', 'on', true)")
        )

    started = time.perf_counter()

    result = await db.execute(
        text("""
            SELECT
                c.id,
                c.embedding <=> CAST(:embedding AS vector) AS distance
            FROM document_chunks c
            JOIN documents d
                ON d.id = c.document_id
            JOIN document_versions v
                ON v.id = c.version_id
            WHERE c.tenant_id = :tenant
              AND d.tenant_id = :tenant
              AND v.tenant_id = :tenant
              AND c.embedding IS NOT NULL
              AND c.embedding_status = 'ready'
            ORDER BY c.embedding <=> CAST(:embedding AS vector)
            LIMIT :top_k
        """),
        {
            "embedding": vector_literal(embedding),
            "tenant": tenant_id,
            "top_k": TOP_K,
        },
    )

    rows = result.fetchall()
    elapsed_ms = (time.perf_counter() - started) * 1000

    return {
        "ids": [str(row.id) for row in rows],
        "latency_ms": round(elapsed_ms, 3),
    }


def recall_at_k(exact_ids, approximate_ids):
    if not exact_ids:
        return 0.0

    exact_set = set(exact_ids)

    return len(
        exact_set.intersection(approximate_ids)
    ) / len(exact_set)


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant-id", required=True)
    args = parser.parse_args()

    records = load_dataset()
    results = []

    async with SessionLocal() as db:
        for index, record in enumerate(records, 1):
            print(
                f"[{index}/{len(records)}] {record['id']}",
                flush=True,
            )

            embedding = await embed_query(
                record["question"]
            )

            if not embedding:
                continue

            exact = await retrieve(
                db,
                args.tenant_id,
                embedding,
                200,
                exact=True,
            )

            for ef_search in EF_SEARCH_VALUES:
                approximate = await retrieve(
                    db,
                    args.tenant_id,
                    embedding,
                    ef_search,
                    exact=False,
                )

                results.append({
                    "query_id": record["id"],
                    "ef_search": ef_search,
                    "exact_latency_ms": exact["latency_ms"],
                    "ann_latency_ms": approximate["latency_ms"],
                    "recall_at_10": round(
                        recall_at_k(
                            exact["ids"],
                            approximate["ids"],
                        ),
                        4,
                    ),
                })

    summary = []

    for ef_search in EF_SEARCH_VALUES:
        selected = [
            item
            for item in results
            if item["ef_search"] == ef_search
        ]

        summary.append({
            "ef_search": ef_search,
            "mean_recall_at_10": round(
                statistics.mean(
                    item["recall_at_10"]
                    for item in selected
                ),
                4,
            ) if selected else 0.0,
            "mean_ann_latency_ms": round(
                statistics.mean(
                    item["ann_latency_ms"]
                    for item in selected
                ),
                3,
            ) if selected else 0.0,
            "mean_exact_latency_ms": round(
                statistics.mean(
                    item["exact_latency_ms"]
                    for item in selected
                ),
                3,
            ) if selected else 0.0,
        })

    output = {
        "created_at": datetime.now(
            timezone.utc
        ).isoformat(),
        "tenant_id": args.tenant_id,
        "query_count": len(records),
        "top_k": TOP_K,
        "comparison": "exact_vs_hnsw",
        "results": results,
        "summary": summary,
    }

    OUTPUT.write_text(
        json.dumps(output, indent=2),
        encoding="utf-8",
    )

    print(json.dumps(summary, indent=2))
    print(f"Saved: {OUTPUT}")


if __name__ == "__main__":
    asyncio.run(main())