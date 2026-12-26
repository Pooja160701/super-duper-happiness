import json
import os
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
ENV = dotenv_values(ROOT / ".env")

token = ENV.get("DEV_AUTH_TOKEN") or os.getenv("DEV_AUTH_TOKEN")

if not token:
    raise SystemExit("DEV_AUTH_TOKEN is missing from .env or environment.")

payload = {
    "question": "What does the Preamble say about the nature of India and its objectives?",
    "limit": 6,
}

request = Request(
    "http://localhost:8000/v1/answers",
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    },
    method="POST",
)

try:
    with urlopen(request, timeout=180) as response:
        result = json.loads(response.read().decode("utf-8"))
        print(json.dumps(result, indent=2, ensure_ascii=False))
except HTTPError as exc:
    print("HTTP error:", exc.code)
    print(exc.read().decode("utf-8", errors="replace"))
except (URLError, TimeoutError) as exc:
    print("Request failed:", exc)
