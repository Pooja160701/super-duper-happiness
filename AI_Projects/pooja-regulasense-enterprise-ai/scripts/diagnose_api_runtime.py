"""Inspect the live RegulaSense API without modifying project data."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Load .env without printing secrets.
try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

token = os.getenv("DEV_AUTH_TOKEN")

print("\nREGULASENSE API RUNTIME DIAGNOSTIC")
print("=" * 55)
print("Project:", ROOT)
print("API URL: http://localhost:8000")
print("Authentication token:", "loaded" if token else "MISSING")

payload = json.dumps({
    "query": "What are the Fundamental Duties under Article 51A?",
    "limit": 3,
}).encode("utf-8")

headers = {"Content-Type": "application/json"}

if token:
    headers["Authorization"] = f"Bearer {token}"

request = urllib.request.Request(
    "http://localhost:8000/v1/search",
    data=payload,
    headers=headers,
    method="POST",
)

try:
    with urllib.request.urlopen(request, timeout=60) as response:
        body = json.loads(response.read().decode("utf-8"))

    print("\nHTTP STATUS: SUCCESS")
    print("Top-level response fields:", list(body.keys()))

    results = body.get("results", [])

    print("Result count:", len(results))

    if results:
        print("\nFIRST RESULT FIELDS:")
        print(sorted(results[0].keys()))

        print("\nRERANKER DIAGNOSTICS:")

        for index, result in enumerate(results, start=1):
            print(f"\nResult {index}")
            print("Method:", result.get("reranking_method", "NOT EXPOSED"))
            print("Cross-encoder score:", result.get("cross_encoder_score"))
            print("Heuristic score:", result.get("rerank_score"))

except urllib.error.HTTPError as exc:
    print("\nHTTP ERROR:", exc.code)
    print(exc.read().decode("utf-8", errors="replace")[:2000])

except Exception as exc:
    print("\nCONNECTION ERROR:", type(exc).__name__)
    print(str(exc))
