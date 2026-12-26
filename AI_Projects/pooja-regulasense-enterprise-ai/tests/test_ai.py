from regulasense.ai import (
    build_retrieval_queries,
    render_claims,
    validate_claim_payload,
)


def test_claim_payload_accepts_known_citations():
    payload = {
        "claims": [{"text": "The clause requires confidentiality.", "evidence": ["S1"]}],
        "insufficient_evidence": False,
        "limitations": [],
    }
    valid, claims, limitations = validate_claim_payload(payload, {"S1", "S2"})
    assert valid
    assert claims[0]["evidence"] == ["S1"]
    assert limitations == ""


def test_claim_payload_rejects_unknown_citation():
    payload = {
        "claims": [{"text": "Unsupported statement.", "evidence": ["S9"]}],
        "insufficient_evidence": False,
        "limitations": [],
    }
    valid, _, _ = validate_claim_payload(payload, {"S1"})
    assert not valid


def test_claim_payload_requires_citation_for_every_claim():
    payload = {
        "claims": [{"text": "A claim without evidence.", "evidence": []}],
        "insufficient_evidence": False,
        "limitations": [],
    }
    valid, _, _ = validate_claim_payload(payload, {"S1"})
    assert not valid


def test_empty_answer_must_abstain():
    payload = {"claims": [], "insufficient_evidence": False, "limitations": []}
    valid, _, _ = validate_claim_payload(payload, {"S1"})
    assert not valid


def test_abstention_does_not_claim_document_wide_absence():
    answer = render_claims([], "No matching passage was retrieved.", True)
    assert "does not prove" in answer
    assert "applicable law" in answer


def test_partial_answer_requires_limitation():
    payload = {
        "claims": [{"text": "Injunctions are discussed.", "evidence": ["S1"]}],
        "insufficient_evidence": True,
        "limitations": [],
    }
    valid, _, _ = validate_claim_payload(payload, {"S1"})
    assert not valid


def test_partial_answer_can_include_supported_claims_and_limitation():
    payload = {
        "claims": [{"text": "Injunctions are discussed.", "evidence": ["S1"]}],
        "insufficient_evidence": True,
        "limitations": ["The document does not explain the filing deadline."],
    }
    valid, claims, limitations = validate_claim_payload(payload, {"S1"})
    assert valid
    assert len(claims) == 1
    assert "filing deadline" in limitations


def test_duplicate_evidence_labels_are_normalized():
    payload = {
        "claims": [{"text": "Supported claim.", "evidence": ["S1", "S1"]}],
        "insufficient_evidence": False,
        "limitations": [],
    }
    valid, claims, _ = validate_claim_payload(payload, {"S1"})
    assert valid
    assert claims[0]["evidence"] == ["S1"]


def test_retrieval_facets_keep_original_question_and_split_parts():
    question = (
        "Explain injunctions, damages, account of profits, indemnities, "
        "confidentiality clubs, in-camera proceedings and Anton Piller orders."
    )
    queries = build_retrieval_queries(question)
    assert queries[0] == question
    joined = " ".join(queries).lower()
    for term in (
        "injunctions",
        "damages",
        "account of profits",
        "indemnities",
        "confidentiality clubs",
        "in-camera",
        "anton piller",
    ):
        assert term in joined
    assert len(queries) <= 12


def test_retrieval_facets_deduplicate_and_handle_blank_input():
    assert build_retrieval_queries("   ") == []
    queries = build_retrieval_queries("Confidentiality duration and permitted disclosure")
    assert len(queries) == len({item.casefold() for item in queries})


def test_retrieval_facets_expand_rare_legal_terms():
    queries = build_retrieval_queries(
        "Explain Anton Piller orders and account of profits in confidentiality disputes."
    )
    joined = " ".join(queries).lower()
    assert "search order" in joined
    assert "disgorgement" in joined


def test_retrieval_facets_cover_comma_separated_topics():
    queries = build_retrieval_queries(
        "Explain duration, permitted disclosure, recipient responsibilities, remedies."
    )
    joined = " ".join(queries).lower()
    assert "permitted disclosure" in joined
    assert "recipient responsibilities" in joined
    assert "remedies" in joined


def test_constitution_facets_expand_fundamental_rights_categories():
    queries = build_retrieval_queries(
        "What are the Fundamental Rights under the Constitution of India?"
    )
    expanded = " ".join(queries).lower()
    for phrase in (
        "right to equality",
        "right to freedom",
        "right against exploitation",
        "freedom of religion",
        "cultural educational rights",
        "constitutional remedies",
    ):
        assert phrase in expanded


def test_constitution_facets_expand_fundamental_duties_and_directive_principles():
    duties = " ".join(
        build_retrieval_queries("Explain Fundamental Duties under Article 51A")
    ).lower()
    directives = " ".join(
        build_retrieval_queries("Explain Directive Principles of State Policy")
    ).lower()
    assert "article 51a" in duties
    assert "part iv" in directives

def test_claim_validation_still_rejects_unknown_evidence():
    payload = {
        "claims": [{"text": "Unsupported claim.", "evidence": ["S99"]}],
        "insufficient_evidence": False,
        "limitations": [],
    }
    valid, _, _ = validate_claim_payload(payload, {"S1"})
    assert not valid


def test_retrieval_query_expansion_is_unchanged():
    queries = build_retrieval_queries(
        "Explain Fundamental Duties under Article 51A"
    )
    assert queries[0] == "Explain Fundamental Duties under Article 51A"
    assert any("article 51a" in item.lower() for item in queries)