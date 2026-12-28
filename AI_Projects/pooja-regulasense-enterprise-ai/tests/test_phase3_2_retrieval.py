import inspect
import re

from regulasense import main
from regulasense.config import Settings


def compact(source):
    return re.sub(r"\s+", "", source).lower()


def test_similarity_threshold_defaults_to_disabled():
    config = Settings(
        _env_file=None,
        app_env="test",
    )

    assert config.retrieval_similarity_threshold is None


def test_similarity_threshold_accepts_valid_value():
    config = Settings(
        _env_file=None,
        app_env="test",
        retrieval_similarity_threshold=0.45,
    )

    assert config.retrieval_similarity_threshold == 0.45


def test_similarity_threshold_rejects_invalid_value():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="test",
            retrieval_similarity_threshold=2.5,
        )


def test_hnsw_search_configuration_exists():
    config = Settings(
        _env_file=None,
        app_env="test",
    )

    assert config.retrieval_hnsw_ef_search >= 1


def test_vector_retrieval_preserves_tenant_filters():
    source = compact(
        inspect.getsource(main.retrieve_chunks)
    )

    assert "c.tenant_id=:tenant" in source
    assert "d.tenant_id=:tenant" in source
    assert "v.tenant_id=:tenant" in source


def test_vector_retrieval_uses_configured_threshold():
    source = inspect.getsource(main.retrieve_chunks)
    normalized = compact(source)

    assert "retrieval_similarity_threshold" in source
    assert "threshold" in source.lower()
    assert ":threshold" in source
    assert '"threshold":threshold' in normalized


def test_vector_retrieval_uses_configured_ef_search():
    source = inspect.getsource(main.retrieve_chunks)

    assert "retrieval_hnsw_ef_search" in source
    assert "hnsw.ef_search" in source


def test_candidate_pool_uses_configured_bounds():
    source = inspect.getsource(main.retrieve_chunks)

    assert "settings.retrieval_candidate_limit" in source
    assert "settings.retrieval_candidate_multiplier" in source


def test_retrieval_retains_lexical_and_vector_fusion():
    source = inspect.getsource(main.retrieve_chunks)

    assert "lexical_rank" in source
    assert "vector_rank" in source
    assert "retrieval_sources" in source
    assert "rerank_chunks" in source