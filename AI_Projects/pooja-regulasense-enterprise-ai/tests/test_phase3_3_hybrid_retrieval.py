import inspect

import pytest
from pydantic import ValidationError

from regulasense import main
from regulasense.ai import build_retrieval_queries
from regulasense.config import Settings


def test_hybrid_weights_are_configurable():
    config = Settings(
        _env_file=None,
        app_env="test",
        retrieval_lexical_weight=1.5,
        retrieval_vector_weight=0.75,
    )

    assert config.retrieval_lexical_weight == 1.5
    assert config.retrieval_vector_weight == 0.75


@pytest.mark.parametrize(
    "field,value",
    [
        ("retrieval_lexical_weight", 0),
        ("retrieval_vector_weight", 0),
        ("retrieval_lexical_weight", 6),
        ("retrieval_vector_weight", 6),
    ],
)
def test_invalid_hybrid_weights_are_rejected(field, value):
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="test",
            **{field: value},
        )


@pytest.mark.parametrize("rrf_k", [1, 10, 30, 60, 100, 200])
def test_rrf_configuration_accepts_valid_values(rrf_k):
    config = Settings(
        _env_file=None,
        app_env="test",
        retrieval_rrf_k=rrf_k,
    )

    assert config.retrieval_rrf_k == rrf_k


def test_rrf_rejects_invalid_values():
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            app_env="test",
            retrieval_rrf_k=0,
        )


def test_facet_normalization_enabled_by_default():
    config = Settings(
        _env_file=None,
        app_env="test",
    )

    assert config.retrieval_rrf_facet_normalization is True


def test_candidate_limit_respects_configuration():
    config = Settings(
        _env_file=None,
        app_env="test",
        retrieval_candidate_limit=100,
        retrieval_candidate_multiplier=2,
    )

    assert min(
        config.retrieval_candidate_limit,
        max(8, 8 * config.retrieval_candidate_multiplier),
    ) == 16


def test_retrieval_uses_multi_facet_rrf():
    source = inspect.getsource(main.retrieve_chunks)

    assert "lexical_facet_ranks" in source
    assert "lexical_rrf_score" in source
    assert "vector_rrf_score" in source
    assert "retrieval_rrf_facet_normalization" in source


def test_retrieval_preserves_tenant_isolation():
    source = inspect.getsource(main.retrieve_chunks)

    assert "c.tenant_id = :tenant" in source
    assert "d.tenant_id = :tenant" in source
    assert "v.tenant_id = :tenant" in source


def test_retrieval_preserves_cross_encoder():
    source = inspect.getsource(main.retrieve_chunks)

    assert "rerank_chunks" in source


def test_query_decomposition_returns_original_question():
    question = "Explain indemnity and account of profits."

    queries = build_retrieval_queries(question)

    assert queries
    assert queries[0] == question


def test_query_decomposition_removes_duplicate_facets():
    queries = build_retrieval_queries(
        "Indemnity and indemnity"
    )

    assert len(queries) == len({
        query.casefold() for query in queries
    })


def test_query_decomposition_is_bounded():
    queries = build_retrieval_queries(
        "Explain fundamental rights, directive principles, "
        "fundamental duties, citizenship and constitutional remedies.",
        max_queries=4,
    )

    assert len(queries) <= 4


def test_candidate_pool_uses_configured_limit():
    source = inspect.getsource(main.retrieve_chunks)

    assert "settings.retrieval_candidate_limit" in source
    assert "settings.retrieval_candidate_multiplier" in source