from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MAIN_FILE = ROOT / "src" / "regulasense" / "main.py"


def show_context(lines, index, before=12, after=65):
    start = max(0, index - before)
    end = min(len(lines), index + after)

    print(f"\n{'=' * 75}")
    print(f"Lines {start + 1}–{end}")
    print("=" * 75)

    for number in range(start, end):
        print(f"{number + 1:4}: {lines[number]}")


def main():
    if not MAIN_FILE.exists():
        print("main.py not found:", MAIN_FILE)
        return

    lines = MAIN_FILE.read_text(encoding="utf-8").splitlines()

    terms = (
        '@app.get("/v1/search")',
        '@app.post("/v1/search")',
        "def search",
        "async def search",
        "retrieve_chunks(",
        "facet_term_coverage",
        "cross_encoder_score",
        "reranking_method",
    )

    found = set()

    for index, line in enumerate(lines):
        for term in terms:
            if term in line and term not in found:
                found.add(term)
                print(f"\n\nMATCH: {term}")
                show_context(lines, index)

    print("\nInspection complete.")


if __name__ == "__main__":
    main()