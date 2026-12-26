"""Pin packaging without allowing pip to upgrade other dependencies."""

import subprocess
import sys
from importlib.metadata import version
from packaging.version import Version


def main():
    print("Current packaging:", version("packaging"))

    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--force-reinstall",
            "packaging==24.2",
        ],
        check=True,
    )

    installed = version("packaging")
    print("Installed packaging:", installed)

    assert Version(installed) == Version("24.2"), (
        f"Expected packaging 24.2, got {installed}"
    )

    print("PASS: packaging is now pinned to 24.2.")

    print("\nChecking all installed dependency requirements...")
    subprocess.run(
        [sys.executable, "-m", "pip", "check"],
        check=True,
    )


if __name__ == "__main__":
    main()
