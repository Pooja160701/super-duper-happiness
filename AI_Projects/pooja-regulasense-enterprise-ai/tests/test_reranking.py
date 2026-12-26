from regulasense import reranking


class FakeRanker:
    def __init__(self):
        self.request = None

    def rerank(self, request):
        self.request = request

        return [
            {"id": 1, "score": 0.95},
            {"id": 0, "score": 0.20},
        ]


def test_cross_encoder_reranks_without_losing_metadata(monkeypatch):
    fake_ranker = FakeRanker()

    monkeypatch.setattr(
        reranking,
        "_get_ranker",
        lambda: fake_ranker,
    )
    monkeypatch.setattr(
        reranking.settings,
        "reranker_enabled",
        True,
    )

    chunks = [
        {
            "content": "Article 14 provides equality before the law.",
            "title": "Constitution of India",
            "chunk_metadata": {"heading": "Fundamental Rights"},
            "page_start": 2,
            "tenant_id": "tenant-a",
        },
        {
            "content": "Article 21 protects life and personal liberty.",
            "title": "Constitution of India",
            "chunk_metadata": {"heading": "Right to Life"},
            "page_start": 5,
            "tenant_id": "tenant-a",
        },
    ]

    results = reranking.rerank_chunks(
        "What does Article 21 protect?",
        chunks,
    )

    assert results[0]["content"] == chunks[1]["content"]
    assert results[0]["cross_encoder_score"] == 0.95
    assert results[0]["page_start"] == 5
    assert results[0]["tenant_id"] == "tenant-a"
    assert results[0]["reranking_method"] == "flashrank_cross_encoder"

    assert "Constitution of India" in fake_ranker.request.passages[1]["text"]
    assert "Right to Life" in fake_ranker.request.passages[1]["text"]
    assert "Article 21 protects" in fake_ranker.request.passages[1]["text"]

    # Context is temporary; original evidence remains unchanged.
    assert "Document: Constitution of India" not in results[0]["content"]


def test_empty_chunks_do_not_load_ranker(monkeypatch):
    def unexpected_load():
        raise AssertionError("Ranker should not load for empty input")

    monkeypatch.setattr(reranking, "_get_ranker", unexpected_load)

    assert reranking.rerank_chunks("test query", []) == []


def test_disabled_reranker_preserves_original_order(monkeypatch):
    monkeypatch.setattr(
        reranking.settings,
        "reranker_enabled",
        False,
    )

    chunks = [
        {"content": "First passage"},
        {"content": "Second passage"},
    ]

    result = reranking.rerank_chunks("test query", chunks)

    assert result == chunks


def test_empty_content_does_not_break_original_index_mapping(monkeypatch):
    fake_ranker = FakeRanker()

    monkeypatch.setattr(
        reranking,
        "_get_ranker",
        lambda: fake_ranker,
    )
    monkeypatch.setattr(
        reranking.settings,
        "reranker_enabled",
        True,
    )

    chunks = [
        {"content": ""},
        {"content": "Article 14 protects equality."},
        {"content": "Article 21 protects life."},
    ]

    results = reranking.rerank_chunks(
        "What does Article 21 protect?",
        chunks,
    )

    # FakeRanker returns ID 1 first, then ID 0.
    # These must map to original chunks 2 and 1.
    assert results[0]["content"] == chunks[2]["content"]
    assert results[1]["content"] == chunks[1]["content"]

    # Empty-content chunk is preserved.
    assert results[2]["content"] == ""


def test_incomplete_reranker_results_preserve_original_chunks(monkeypatch):
    class IncompleteRanker:
        def rerank(self, request):
            return [{"id": 0, "score": 0.9}]

    monkeypatch.setattr(
        reranking,
        "_get_ranker",
        lambda: IncompleteRanker(),
    )
    monkeypatch.setattr(
        reranking.settings,
        "reranker_enabled",
        True,
    )

    chunks = [
        {"content": "First passage"},
        {"content": "Second passage"},
    ]

    results = reranking.rerank_chunks("test query", chunks)

    assert results == chunks
