#!/usr/bin/env bash
set -euo pipefail
python -m compileall -q src tests
python - <<'PY'
import json, tomllib
from pathlib import Path
with Path("pyproject.toml").open("rb") as f: tomllib.load(f)
json.loads(Path("apps/web/package.json").read_text())
print("Static syntax and manifest checks passed")
PY
