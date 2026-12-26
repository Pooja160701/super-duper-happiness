"""Restore packaging compatibility with the existing LangChain version."""

import subprocess
import sys


def main():
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--force-reinstall",
            "packaging>=23.2,<25",
        ],
        check=True,
    )

    check = """
import packaging
import langchain_core

from packaging.version import Version

version = Version(packaging.__version__)

print("Packaging:", packaging.__version__)
print("LangChain Core:", langchain_core.__version__)

assert Version("23.2") <= version < Version("25"), (
    "Packaging version is incompatible"
)

print("PASS: Packaging compatibility restored.")
"""

    subprocess.run(
        [sys.executable, "-c", check],
        check=True,
    )


if __name__ == "__main__":
    main()
