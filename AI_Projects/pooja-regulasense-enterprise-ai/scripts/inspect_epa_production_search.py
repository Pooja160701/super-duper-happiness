"""Inspect production hybrid retrieval and reranking for the EPA query."""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]

QUERY = (
    "Summarize the letter's purpose, recipient and requested action."
)

API_URL = os.getenv(
    "REGULASENSE_API_URL",
    "http://localhost:8000",
)

LIMIT = 10
TIMEOUT = 180


def load_env_file() -> None:
    env_path = ROOT / ".env"

    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()

        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")

        if key and key not in os.environ:
            os.environ[key] = value


def main() -> None:
    load_env_file()

    token = os.getenv("DEV_AUTH_TOKEN")

    if not token:
        raise RuntimeError("DEV_AUTH_TOKEN not found.")

    url = f"{API_URL.rstrip('/')}/v1/search"

    payload = json.dumps({
        "query": QUERY,
        "limit": LIMIT,
    }).encode("utf-8")

    request = Request(
        url,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )

    print("PRODUCTION EPA SEARCH")
    print("=" * 85)
    print("Query:", QUERY)
    print("API:", url)
    print("Limit:", LIMIT)

    started = time.perf_counter()

    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            status = response.status
            body = response.read().decode("utf-8")

    except HTTPError as exc:
        print("HTTP error:", exc.code)
        print(exc.read().decode("utf-8", errors="replace")[:2000])
        return

    except URLError as exc:
        print("API connection error:", exc.reason)
        return

    elapsed = (time.perf_counter() - started) * 1000

    print(f"\nHTTP status: {status}")
    print(f"Latency: {elapsed:.2f} ms")

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        print("Invalid JSON response:")
        print(body[:3000])
        return

    print("\nAPI METADATA")
    print("-" * 85)

    for key, value in data.items():
        if key != "results":
            print(f"{key}: {value}")

    results = data.get("results", [])

    print("\nRANKED PRODUCTION RESULTS")
    print("=" * 85)
    print("Result count:", len(results))

    epa_positions = []

    for rank, item in enumerate(results, start=1):
        title = str(item.get("title", ""))
        is_epa = "epa_sample_letter" in title.lower()

        if is_epa:
            epa_positions.append(rank)

        print(f"\nRANK {rank} {'[EPA]' if is_epa else '[OTHER]'}")
        print("-" * 85)

        fields = (
            "title",
            "page",
            "page_end",
            "retrieval_score",
            "rerank_score",
            "facet_term_coverage",
            "cross_encoder_score",
            "reranking_method",
        )

        for field in fields:
            if field in item:
                print(f"{field}: {item[field]}")

        content = re.sub(
            r"\s+",
            " ",
            str(item.get("content", "")),
        ).strip()

        print("Content:", content[:700])

    print("\nEPA POSITION SUMMARY")
    print("-" * 85)
    print("EPA result positions:", epa_positions)

    if not epa_positions:
        print("No EPA chunks appeared in the final production results.")
    else:
        print("EPA chunks survived into the final production result list.")

    print("\nDiagnostic complete.")


if __name__ == "__main__":
    main()
