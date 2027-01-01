import importlib.util
from pathlib import Path

import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "scripts"
    / "run_phase3_benchmark.py"
)

SPEC = importlib.util.spec_from_file_location(
    "phase3_benchmark",
    SCRIPT,
)
benchmark = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(benchmark)


RECORD = {
    "id": "epa_ocr_01",
    "document": (
        "epa_sample_letter_sent_to_commissioners_"
        "dated_february_29_2015.pdf"
    ),
    "question": (
        "Summarize the letter's purpose, recipient "
        "and requested action."
    ),
    "must_retrieve": ["Safe Drinking Water Act"],
    "expected_pages": [1, 2, 3],
    "expected_evidence": {
        "purpose": [
            "protecting public health",
            "safety of our nation's drinking water",
        ],
        "recipient": [
            "Dear Commissioner",
            "state drinking water",
        ],
        "requested_action": [
            "strengthen our safe drinking water programs",
            "Lead and Copper Rule",
            "respond in writing",
        ],
    },
}


def make_result(content, page=1, title=None):
    return {
        "title": title or RECORD["document"],
        "page": page,
        "page_end": page,
        "content": content,
    }


def test_multi_chunk_evidence_coverage_all_facets():
    results = [
        make_result(
            "The priority is protecting public health and "
            "safety of our nation's drinking water.",
            page=1,
        ),
        make_result(
            "Dear Commissioner, strengthen our safe drinking "
            "water programs under the Lead and Copper Rule.",
            page=1,
        ),
        make_result(
            "Please respond in writing within 30 days.",
            page=2,
        ),
    ]

    assert benchmark.multi_chunk_evidence_coverage(
        results, RECORD, 3
    ) == 1.0


def test_multi_chunk_evidence_coverage_partial_facets():
    results = [
        make_result(
            "The priority is protecting public health.",
            page=1,
        ),
    ]

    assert benchmark.multi_chunk_evidence_coverage(
        results, RECORD, 3
    ) == pytest.approx(1 / 3, abs=0.0001)


def test_multi_chunk_evidence_coverage_ignores_wrong_document():
    results = [
        make_result(
            "Dear Commissioner, protecting public health, "
            "Lead and Copper Rule, respond in writing.",
            title="unrelated_document.pdf",
        ),
    ]

    assert benchmark.multi_chunk_evidence_coverage(
        results, RECORD, 3
    ) == 0.0


def test_multi_chunk_evidence_coverage_without_facets():
    results = [
        make_result("Some regulatory document content.")
    ]
    record = {**RECORD, "expected_evidence": {}}

    assert benchmark.multi_chunk_evidence_coverage(
        results, record, 3
    ) == 0.0


def test_facet_coverage_reports_individual_facets():
    results = [
        make_result("Protecting public health.", page=1),
        make_result("Dear Commissioner.", page=1),
        make_result("Respond in writing.", page=2),
    ]

    assert benchmark.facet_coverage(
        results, RECORD, 3
    ) == {
        "purpose": 0.5,
        "recipient": 0.5,
        "requested_action": 0.3333,
    }


def test_summarize_run_aggregates_facet_coverage():
    queries = []

    query_facets = [
        {
            "purpose": 1.0,
            "recipient": 0.5,
        },
        {
            "purpose": 0.5,
            "requested_action": 1.0,
        },
    ]

    for index, facets in enumerate(query_facets):
        metrics_at_k = {}

        for k in benchmark.K_VALUES:
            metrics_at_k[str(k)] = {
                "evidence_coverage": 0.5,
                "multi_chunk_evidence_coverage": (
                    0.25 if index == 0 else 0.75
                ),
                "facet_coverage": facets,
                "precision_proxy": 0.5,
                "ndcg_proxy": 0.5,
                "page_hit": True,
            }

        queries.append({
            "latency_ms": 100.0,
            "mrr": 0.5,
            "semantic_vector_search": True,
            "reranking": {
                "cross_encoder_used": False,
                "cross_encoder_result_count": 0,
            },
            "metrics_at_k": metrics_at_k,
        })

    summary = benchmark.summarize_run({
        "mode": "advanced",
        "queries": queries,
    })

    assert summary["multi_chunk_evidence_coverage_at_5"] == 0.5

    assert summary["facet_coverage_at_5"] == {
        "purpose": 0.75,
        "recipient": 0.5,
        "requested_action": 1.0,
    }


def test_facet_first_relevant_rank_across_multiple_chunks():
    results = [
        make_result(
            "The letter asks the recipient to respond in writing.",
            page=2,
            title="epa_sample_letter_sent_to_commissioners_dated_february_29_2015.pdf",
        ),
        make_result(
            "Dear Commissioner. The state drinking water programs.",
            page=1,
            title="epa_sample_letter_sent_to_commissioners_dated_february_29_2015.pdf",
        ),
        make_result(
            "Protecting public health and the safety of our nation's "
            "drinking water. Strengthen our safe drinking water programs.",
            page=1,
            title="epa_sample_letter_sent_to_commissioners_dated_february_29_2015.pdf",
        ),
    ]

    ranks = benchmark.facet_first_relevant_rank(
        results, RECORD, 5
    )

    assert ranks == {
        "purpose": 3,
        "recipient": 2,
        "requested_action": 1,
    }


def test_facet_mrr_calculation():
    results = [
        make_result(
            "The letter asks the recipient to respond in writing.",
            page=2,
            title="epa_sample_letter_sent_to_commissioners_dated_february_29_2015.pdf",
        ),
        make_result(
            "Dear Commissioner. The state drinking water programs.",
            page=1,
            title="epa_sample_letter_sent_to_commissioners_dated_february_29_2015.pdf",
        ),
        make_result(
            "Protecting public health and the safety of our nation's "
            "drinking water. Strengthen our safe drinking water programs.",
            page=1,
            title="epa_sample_letter_sent_to_commissioners_dated_february_29_2015.pdf",
        ),
    ]

    score = benchmark.facet_mrr_at_k(results, RECORD, 5)

    expected = (1 / 3 + 1 / 2 + 1) / 3

    assert score == round(expected, 4)


def test_missing_facet_evidence_gets_zero_reciprocal_rank():
    results = [
        make_result(
            "Dear Commissioner. The state drinking water programs.",
            page=1,
            title="epa_sample_letter_sent_to_commissioners_dated_february_29_2015.pdf",
        ),
    ]

    ranks = benchmark.facet_first_relevant_rank(
        results, RECORD, 5
    )

    assert ranks == {
        "purpose": None,
        "recipient": 1,
        "requested_action": None,
    }

    assert benchmark.facet_mrr_at_k(
        results, RECORD, 5
    ) == round(1 / 3, 4)


def test_facet_metrics_ignore_wrong_document_and_page():
    results = [
        make_result(
            "Protecting public health and the safety of our nation's "
            "drinking water.",
            page=1,
            title="constitutionofindiaacts.pdf",
        ),
        make_result(
            "Dear Commissioner. The state drinking water programs.",
            page=9,
            title="epa_sample_letter_sent_to_commissioners_dated_february_29_2015.pdf",
        ),
    ]

    ranks = benchmark.facet_first_relevant_rank(
        results, RECORD, 5
    )

    assert ranks == {
        "purpose": None,
        "recipient": None,
        "requested_action": None,
    }

    assert benchmark.facet_mrr_at_k(
        results, RECORD, 5
    ) == 0.0


def test_facet_metrics_return_empty_for_records_without_facets():
    record = {
        "document": "constitutionofindiaacts.pdf",
        "expected_pages": [1],
        "must_retrieve": ["We, the People of India"],
    }

    assert benchmark.facet_first_relevant_rank(
        [], record, 5
    ) == {}

    assert benchmark.facet_mrr_at_k([], record, 5) == 0.0


def test_summarize_run_aggregates_facet_mrr():
    queries = []

    for score in (0.5, 1.0):
        metrics_at_k = {}

        for k in benchmark.K_VALUES:
            metrics_at_k[str(k)] = {
                "evidence_coverage": 0.5,
                "multi_chunk_evidence_coverage": 0.5,
                "facet_coverage": {"purpose": 0.5},
                "facet_first_relevant_rank": {"purpose": 2},
                "facet_mrr": score,
                "precision_proxy": 0.5,
                "ndcg_proxy": 0.5,
                "page_hit": True,
            }

        queries.append({
            "latency_ms": 100.0,
            "mrr": 0.5,
            "semantic_vector_search": True,
            "reranking": {
                "cross_encoder_used": False,
                "cross_encoder_result_count": 0,
            },
            "metrics_at_k": metrics_at_k,
        })

    summary = benchmark.summarize_run({
        "mode": "advanced",
        "queries": queries,
    })

    for k in benchmark.K_VALUES:
        assert summary[f"facet_mrr_at_{k}"] == 0.75


def test_normalize_handles_curly_apostrophes():
    actual = benchmark.normalize(
        "our nation’s drinking water"
    )

    expected = benchmark.normalize(
        "our nation's drinking water"
    )

    assert actual == expected


def test_normalize_handles_line_breaks():
    actual = benchmark.normalize(
        "strengthen our safe\n"
        "drinking water programs"
    )

    expected = benchmark.normalize(
        "strengthen our safe drinking water programs"
    )

    assert actual == expected


def test_purpose_facet_matches_ocr_apostrophe_variation():
    results = [
        make_result(
            "protecting public health and ensuring the safety "
            "of our nation’s drinking water.",
            page=1,
            title=(
                "epa_sample_letter_sent_to_commissioners_"
                "dated_february_29_2015.pdf"
            ),
        )
    ]

    coverage = benchmark.facet_coverage(results, RECORD, 5)

    assert coverage["purpose"] == 1.0