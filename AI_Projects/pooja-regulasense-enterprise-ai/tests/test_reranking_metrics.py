import pytest

from regulasense.reranking_metrics import (
    latency_distribution,
    percentile,
    score_distribution,
)


def test_percentile_interpolates():
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.5


def test_percentile_rejects_invalid_quantile():
    with pytest.raises(ValueError):
        percentile([1.0, 2.0], 1.5)


def test_score_distribution_excludes_missing_and_invalid_values():
    result = score_distribution([
        {"cross_encoder_score": 0.1},
        {"cross_encoder_score": 0.5},
        {"cross_encoder_score": None},
        {"cross_encoder_score": "invalid"},
    ])

    assert result["count"] == 2
    assert result["min"] == 0.1
    assert result["max"] == 0.5
    assert result["median"] == 0.3


def test_empty_score_distribution():
    assert score_distribution([])["count"] == 0


def test_latency_distribution():
    result = latency_distribution([100, 200, 300, 400])

    assert result["count"] == 4
    assert result["mean_ms"] == 250
    assert result["p50_ms"] == 250
    assert result["max_ms"] == 400


def test_latency_distribution_excludes_invalid_values():
    result = latency_distribution([
        10,
        20,
        -1,
        float("nan"),
        float("inf"),
    ])

    assert result["count"] == 2
    assert result["max_ms"] == 20