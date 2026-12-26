import socket
import subprocess

hosts = [
    "github.com",
    "huggingface.co",
    "us.aws.cdn.hf.co",
]

print("\n========== WINDOWS VS PYTHON DNS ==========\n")

for host in hosts:
    print(f"\nHOST: {host}")

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"Resolve-DnsName '{host}' -Type A | "
             "Select-Object -ExpandProperty IPAddress"],
            capture_output=True,
            text=True,
            timeout=15,
        )

        print("Windows resolver:")
        print(result.stdout.strip() or result.stderr.strip())

    except Exception as error:
        print(f"Windows resolver error: {error}")

    try:
        result = socket.getaddrinfo(
            host,
            443,
            family=socket.AF_INET,
            type=socket.SOCK_STREAM,
        )

        addresses = sorted({item[4][0] for item in result})
        print(f"Python IPv4 resolver: {addresses}")

    except OSError as error:
        print(f"Python resolver failed: {error}")
