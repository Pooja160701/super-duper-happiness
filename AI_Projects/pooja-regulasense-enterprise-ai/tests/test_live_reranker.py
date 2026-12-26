from regulasense.config import settings
from regulasense.reranking import rerank_chunks


def main():
    print("\n========== LIVE FLASHRANK TEST ==========\n")

    if not settings.reranker_enabled:
        raise RuntimeError(
            "Reranker is disabled. Enable reranker_enabled in config."
        )

    query = "What are the regulatory requirements for reporting adverse events?"

    chunks = [
        {
            "content": (
                "The organisation must maintain documented procedures "
                "for handling product complaints and customer feedback."
            ),
            "page_start": 2,
            "page_end": 2,
            "tenant_id": "test-tenant",
            "document_id": "test-document",
        },
        {
            "content": (
                "Serious adverse events must be reported to the competent "
                "regulatory authority within the applicable reporting "
                "timeframes. The report must include relevant event details."
            ),
            "page_start": 8,
            "page_end": 9,
            "tenant_id": "test-tenant",
            "document_id": "test-document",
        },
        {
            "content": (
                "The company should maintain employee training records "
                "and periodically review internal training programmes."
            ),
            "page_start": 15,
            "page_end": 15,
            "tenant_id": "test-tenant",
            "document_id": "test-document",
        },
    ]

    print(f"Model: {settings.reranker_model}")
    print(f"Query: {query}")
    print(f"Input chunks: {len(chunks)}")

    results = rerank_chunks(query, chunks)

    print("\n========== RERANKED RESULTS ==========\n")

    for position, item in enumerate(results, start=1):
        print(f"Rank: {position}")
        print(f"Score: {item.get('cross_encoder_score')}")
        print(f"Method: {item.get('reranking_method')}")
        print(f"Page: {item.get('page_start')}-{item.get('page_end')}")
        print(f"Content: {item.get('content')}")
        print("-" * 60)

    assert len(results) == len(chunks), "Some chunks were lost."

    assert all(
        item.get("reranking_method") == "flashrank_cross_encoder"
        for item in results
    ), "Cross-encoder did not process every chunk."

    assert all(
        "cross_encoder_score" in item
        for item in results
    ), "Cross-encoder scores are missing."

    assert all(
        "tenant_id" in item and "document_id" in item
        for item in results
    ), "Original metadata was lost."

    print("\nPASS: Live FlashRank reranking completed.")
    print("PASS: Cross-encoder scores generated.")
    print("PASS: Original metadata preserved.")


if __name__ == "__main__":
    main()
