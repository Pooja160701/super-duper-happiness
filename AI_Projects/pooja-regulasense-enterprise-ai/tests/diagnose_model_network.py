import os
import socket
import requests

print("\n========== NETWORK DIAGNOSTICS ==========\n")

print("Proxy configuration:")
for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
    value = os.environ.get(key)
    print(f"{key}: {'configured' if value else 'not configured'}")

print("\nDNS resolution:")

for host in (
    "huggingface.co",
    "us.aws.cdn.hf.co",
    "github.com",
    "pypi.org",
):
    try:
        addresses = socket.getaddrinfo(host, 443)
        print(f"PASS {host}: {addresses[0][4][0]}")
    except OSError as error:
        print(f"FAIL {host}: {error}")

print("\nHTTPS connectivity:")

for url in (
    "https://huggingface.co",
    "https://pypi.org",
    "https://github.com",
):
    try:
        response = requests.get(url, timeout=15)
        print(f"PASS {url}: HTTP {response.status_code}")
    except requests.RequestException as error:
        print(f"FAIL {url}: {type(error).__name__}: {error}")
