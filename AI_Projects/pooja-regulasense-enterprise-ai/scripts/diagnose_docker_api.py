"""Inspect the running API container without changing anything."""

import subprocess

CONTAINER = "pooja-regulasense-enterprise-ai-api-1"


def run(command):
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    print(result.stdout)
    if result.stderr:
        print("STDERR:", result.stderr)
    return result.returncode


print("\n1. DOCKER MOUNTS")
print("=" * 60)

run([
    "docker", "inspect", CONTAINER,
    "--format", "{{json .Mounts}}",
])

print("\n2. MAIN.PY INSIDE API CONTAINER")
print("=" * 60)

inspection_code = r'''
from pathlib import Path

matches = list(Path("/app").rglob("main.py"))

if not matches:
    print("No main.py found under /app")
else:
    for path in matches:
        if "regulasense" not in str(path):
            continue

        print("FILE:", path)
        source = path.read_text(encoding="utf-8")

        for term in (
            "cross_encoder_score",
            "reranking_method",
            "rerank_chunks",
        ):
            print(f"{term}: {term in source}")
'''

run([
    "docker-compose", "exec", "-T", "api",
    "python", "-c", inspection_code,
])

print("\n3. FLASHRANK INSIDE API CONTAINER")
print("=" * 60)

flashrank_code = r'''
try:
    import flashrank
    import tokenizers
    import packaging

    print("FlashRank:", getattr(flashrank, "__version__", "installed"))
    print("Tokenizers:", tokenizers.__version__)
    print("Packaging:", packaging.__version__)
except Exception as exc:
    print(type(exc).__name__, str(exc))
'''

run([
    "docker-compose", "exec", "-T", "api",
    "python", "-c", flashrank_code,
])

print("\n4. RERANKER SETTINGS")
print("=" * 60)

settings_code = r'''
try:
    from regulasense.config import settings

    print("reranker_enabled:", settings.reranker_enabled)
    print("reranker_model:", settings.reranker_model)
    print("reranker_cache_dir:", settings.reranker_cache_dir)
except Exception as exc:
    print(type(exc).__name__, str(exc))
'''

run([
    "docker-compose", "exec", "-T", "api",
    "python", "-c", settings_code,
])
