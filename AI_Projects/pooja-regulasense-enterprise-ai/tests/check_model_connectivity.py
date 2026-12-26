import socket
import requests

hosts = [
    "huggingface.co",
    "cdn-lfs.huggingface.co",
    "us.aws.cdn.hf.co",
]

print("\n========== MODEL CONNECTIVITY ==========\n")

for host in hosts:
    try:
        result = socket.gethostbyname(host)
        print(f"DNS PASS: {host} -> {result}")
    except OSError as error:
        print(f"DNS FAIL: {host} -> {error}")

try:
    response = requests.get(
        "https://huggingface.co",
        timeout=15,
    )
    print(f"\nHugging Face HTTP status: {response.status_code}")
except requests.RequestException as error:
    print(f"\nHugging Face connection failed: {error}")
