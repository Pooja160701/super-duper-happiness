"""Inspect Phase 3 retrieval configuration and source implementation."""

from pathlib import Path
import inspect

from regulasense.config import settings
import regulasense.main as main


def show_source(label: str, obj) -> None:
    print(f"\n{'=' * 75}")
    print(label)
    print("=" * 75)

    try:
        print(inspect.getsource(obj))
    except (OSError, TypeError) as exc:
        print(f"Could not inspect source: {exc}")


def main_check() -> None:
    print("PHASE 3 RETRIEVAL DIAGNOSTIC")
    print("=" * 75)

    print("\nCONFIGURATION")
    print("Reranker enabled:", settings.reranker_enabled)
    print("Reranker model:", settings.reranker_model)
    print("Candidate multiplier:", settings.retrieval_candidate_multiplier)
    print("Embedding enabled:", settings.embedding_enabled)
    print("Embedding model:", settings.openai_embedding_model)
    print("Embedding dimensions:", settings.openai_embedding_dimensions
          if hasattr(settings, "openai_embedding_dimensions") else "Not exposed")

    print("\nMAIN MODULE:", Path(main.__file__).resolve())

    for name in (
        "retrieve_chunks",
        "build_retrieval_queries",
    ):
        obj = getattr(main, name, None)
        if obj is not None:
            show_source(name, obj)

    print("\nVECTOR SEARCH REFERENCES")
    source = Path(main.__file__).read_text(encoding="utf-8")
    for number, line in enumerate(source.splitlines(), start=1):
        if any(term in line.lower() for term in (
            "semantic_vector_search",
            "vector_search",
            "embedding",
            "cosine",
            "retrieval_method",
        )):
            print(f"{number}: {line.strip()}")


if __name__ == "__main__":
    main_check()
