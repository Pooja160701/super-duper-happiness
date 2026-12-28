import pytest
from pydantic import ValidationError

from regulasense.config import Settings


def test_retrieval_candidate_limit_default():
    settings = Settings(_env_file=None)

    assert settings.retrieval_candidate_limit == 100
    assert settings.retrieval_candidate_multiplier == 2


def test_retrieval_similarity_threshold_remains_disabled():
    settings = Settings(_env_file=None)

    assert settings.retrieval_similarity_threshold is None


def test_retrieval_weights_are_positive():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            retrieval_lexical_weight=0,
        )


def test_retrieval_candidate_limit_cannot_be_below_reranker_limit():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            retrieval_candidate_limit=10,
        )


def test_retrieval_duplicate_similarity_range():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            retrieval_duplicate_similarity=1.5,
        )


def test_retrieval_hnsw_ef_search_range():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            retrieval_hnsw_ef_search=0,
        )