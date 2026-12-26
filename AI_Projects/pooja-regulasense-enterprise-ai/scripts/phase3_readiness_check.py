"""Check Phase 3 dependencies and benchmark readiness."""

import importlib.metadata
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PACKAGES = [
    "flashrank",
    "tokenizers",
    "packaging",
    "langchain-core",
]


def main():
    print("\n========== DEPENDENCY CHECK ==========")

    for package in PACKAGES:
        try:
            print(f"{package}: {importlib.metadata.version(package)}")
        except importlib.metadata.PackageNotFoundError:
            print(f"{package}: NOT INSTALLED")

    print("\n========== PROJECT CONFIGURATION ==========")

    pyproject = ROOT / "pyproject.toml"
    gitignore = ROOT / ".gitignore"

    if pyproject.exists():
        content = pyproject.read_text(encoding="utf-8")
        for dependency in (
            "flashrank",
            "tokenizers",
            "packaging",
        ):
            print(
                f"{dependency} declared:",
                dependency.lower() in content.lower(),
            )
    else:
        print("pyproject.toml not found")

    if gitignore.exists():
        content = gitignore.read_text(encoding="utf-8")
        print(
            "FlashRank cache ignored:",
            ".cache" in content,
        )
    else:
        print(".gitignore not found")

    print("\n========== GOLDEN DATASET ==========")

    candidates = [
        ROOT / "experiments/datasets/phase2_golden_questions.jsonl",
        ROOT / "experiments/datasets/queries.jsonl",
    ]

    for path in candidates:
        if not path.exists():
            print(f"Missing: {path.relative_to(ROOT)}")
            continue

        print(f"\nDataset: {path.relative_to(ROOT)}")

        with path.open(encoding="utf-8") as file:
            records = [
                json.loads(line)
                for line in file
                if line.strip()
            ]

        print("Records:", len(records))

        if records:
            print("First record fields:", list(records[0].keys()))
            print(
                "First record preview:",
                json.dumps(records[0], indent=2)[:1500],
            )

    print("\n========== READINESS CHECK COMPLETE ==========")


if __name__ == "__main__":
    main()
