import json
import pytest

from regulasense.config import Settings
from scripts.calibrate_similarity_threshold import (
    evaluate_threshold,
)


def test_similarity_threshold_defaults_to_disabled():
    config = Settings(
        _env_file=None,
        app_env="test",
    )
    assert config.retrieval_similarity_threshold is None


def test_similarity_threshold_accepts_valid_distance():
    config = Settings(
        _env_file=None,
        app_env="test",
        retrieval_similarity_threshold=0.45,
    )
    assert config.retrieval_similarity_threshold == 0.45


def test_similarity_threshold_rejects_invalid_distance():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="test",
            retrieval_similarity_threshold=2.5,
        )


def test_threshold_evaluation_uses_human_relevance():
    records = [{
        "query_id": "query_1",
        "candidates": [
            {
                "chunk_id": "a",
                "distance": 0.30,
                "human_relevance": 3,
            },
            {
                "chunk_id": "b",
                "distance": 0.40,
                "human_relevance": 0,
            },
            {
                "chunk_id": "c",
                "distance": 0.60,
                "human_relevance": 2,
            },
        ],
    }]

    result = evaluate_threshold(records, 0.40)

    assert result["mean_precision_at_10"] == 0.5
    assert result["mean_recall_at_10"] == 0.5
    assert result["queries_with_zero_results"] == []


def test_threshold_evaluation_detects_empty_results():
    records = [{
        "query_id": "query_1",
        "candidates": [{
            "chunk_id": "a",
            "distance": 0.60,
            "human_relevance": 3,
        }],
    }]

    result = evaluate_threshold(records, 0.40)

    assert result["queries_with_zero_results"] == ["query_1"]


def test_calibration_refuses_unjudged_candidates(
    tmp_path,
    monkeypatch,
):
    import scripts.calibrate_similarity_threshold as calibration

    judgment_file = tmp_path / "judgments.jsonl"

    judgment_file.write_text(
        json.dumps({
            "query_id": "q1",
            "candidates": [{
                "chunk_id": "a",
                "distance": 0.3,
                "human_relevance": None,
            }],
        }),
        encoding="utf-8",
    )

    monkeypatch.setattr(calibration, "OUTPUT", judgment_file)

    with pytest.raises(RuntimeError, match="need human_relevance"):
        calibration.score(0.70, 0.80)