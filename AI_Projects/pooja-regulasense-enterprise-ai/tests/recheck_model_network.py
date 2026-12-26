import socket
import requests

hosts = [
    "github.com",
    "huggingface.co",
    "us.aws.cdn.hf.co",
]

print("\n========== PYTHON DNS RECHECK ==========\n")

for host in hosts:
    try:
        addresses = socket.getaddrinfo(
            host,
            443,
            type=socket.SOCK_STREAM,
        )
        unique_ips = sorted({item[4][0] for item in addresses})
        print(f"PASS {host}: {unique_ips}")
    except OSError as error:
        print(f"FAIL {host}: {error}")

print("\n========== CDN HTTPS CHECK ==========\n")

try:
    response = requests.get(
        "https://us.aws.cdn.hf.co",
        timeout=20,
    )
    print(f"CDN reachable. HTTP status: {response.status_code}")
except requests.RequestException as error:
    print(f"CDN connection failed: {error}")
