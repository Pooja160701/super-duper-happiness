"""Inspect query embedding generation and retrieval-method reporting."""

from pathlib import Path
import inspect

from regulasense.config import settings
from regulasense.embeddings import embed_query
import regulasense.main as main


def print_section(name: str, content: str) -> None:
    print("\n" + "=" * 75)
    print(name)
    print("=" * 75)
    print(content)


async def check_embedding() -> None:
    print_section("EMBEDDING CONFIGURATION", "")
    print("Embedding enabled:", settings.embedding_enabled)
    print("Embedding model:", settings.openai_embedding_model)
    print("OpenAI API key configured:", bool(settings.openai_api_key))

    query = "What are the Fundamental Duties under Article 51A?"

    print_section("QUERY EMBEDDING TEST", "Generating one query embedding...")
    try:
        vector = await embed_query(query)
        if vector:
            print("Embedding generated: YES")
            print("Vector length:", len(vector))
            print("First five values:", vector[:5])
        else:
            print("Embedding generated: NO")
            print("embed_query returned an empty or None result.")
    except Exception as exc:
        print("Embedding failed:", type(exc).__name__)
        print("Error:", str(exc))


def inspect_reporting() -> None:
    source_path = Path(main.__file__)
    lines = source_path.read_text(encoding="utf-8").splitlines()

    print_section("RETRIEVAL METHOD REPORTING", "")
    for start, end in ((570, 605), (650, 680)):
        print(f"\n--- main.py lines {start}-{end} ---")
        for number in range(start, min(end, len(lines)) + 1):
            print(f"{number}: {lines[number - 1]}")

    print_section("EMBEDDINGS MODULE LOCATION", inspect.getfile(embed_query))
    print_section("EMBED_QUERY IMPLEMENTATION", inspect.getsource(embed_query))


async def main_check() -> None:
    inspect_reporting()
    await check_embedding()


if __name__ == "__main__":
    import asyncio
    asyncio.run(main_check())
