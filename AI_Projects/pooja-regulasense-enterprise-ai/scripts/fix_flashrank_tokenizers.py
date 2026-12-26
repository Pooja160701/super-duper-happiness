"""Pin tokenizers to the compatible 0.x API for FlashRank."""

import subprocess
import sys


def main():
    print("Installing a FlashRank-compatible tokenizers version...")

    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--force-reinstall",
            "tokenizers>=0.13.3,<1",
        ],
        check=True,
    )

    print("\nVerifying tokenizer compatibility...")

    verification = """
import tokenizers
from tokenizers import Tokenizer

print("Tokenizers version:", tokenizers.__version__)
print("Tokenizer class:", Tokenizer)
print("Has enable_truncation:", hasattr(Tokenizer, "enable_truncation"))
print("Has encode:", hasattr(Tokenizer, "encode"))

assert hasattr(Tokenizer, "enable_truncation"), (
    "enable_truncation is still unavailable"
)
assert hasattr(Tokenizer, "encode"), "encode is still unavailable"

print("\\nSUCCESS: Tokenizer API is compatible.")
"""

    subprocess.run(
        [sys.executable, "-c", verification],
        check=True,
    )


if __name__ == "__main__":
    main()
