"""Distribution and latency summaries for reranker diagnostics."""

from __future__ import annotations

import math
from statistics import mean, median
from typing import Any


def percentile(values: list[float], quantile: float) -> float | None:
    if not values:
        return None

    if not 0 <= quantile <= 1:
        raise ValueError("quantile must be between 0 and 1")

    ordered = sorted(values)

    if len(ordered) == 1:
        return ordered[0]

    position = (len(ordered) - 1) * quantile
    lower = math.floor(position)
    upper = math.ceil(position)

    if lower == upper:
        return ordered[lower]

    fraction = position - lower

    return (
        ordered[lower] * (1 - fraction)
        + ordered[upper] * fraction
    )


def score_distribution(
    results: list[dict[str, Any]],
) -> dict[str, Any]:
    scores = []

    for item in results:
        value = item.get("cross_encoder_score")

        if value is None:
            continue

        try:
            value = float(value)
        except (TypeError, ValueError):
            continue

        if math.isfinite(value):
            scores.append(value)

    if not scores:
        return {
            "count": 0,
            "min": None,
            "max": None,
            "mean": None,
            "median": None,
            "p25": None,
            "p75": None,
            "p90": None,
        }

    return {
        "count": len(scores),
        "min": min(scores),
        "max": max(scores),
        "mean": mean(scores),
        "median": median(scores),
        "p25": percentile(scores, 0.25),
        "p75": percentile(scores, 0.75),
        "p90": percentile(scores, 0.90),
    }


def latency_distribution(values: list[float]) -> dict[str, Any]:
    valid = [
        float(value)
        for value in values
        if isinstance(value, (int, float))
        and math.isfinite(float(value))
        and float(value) >= 0
    ]

    if not valid:
        return {
            "count": 0,
            "mean_ms": None,
            "median_ms": None,
            "p50_ms": None,
            "p90_ms": None,
            "p95_ms": None,
            "p99_ms": None,
            "max_ms": None,
        }

    return {
        "count": len(valid),
        "mean_ms": mean(valid),
        "median_ms": median(valid),
        "p50_ms": percentile(valid, 0.50),
        "p90_ms": percentile(valid, 0.90),
        "p95_ms": percentile(valid, 0.95),
        "p99_ms": percentile(valid, 0.99),
        "max_ms": max(valid),
    }