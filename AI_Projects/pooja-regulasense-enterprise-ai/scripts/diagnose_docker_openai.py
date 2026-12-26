"""Diagnose OpenAI connectivity from inside the API container."""

import os
import socket
import ssl

from regulasense.config import settings


def main():
    print("DOCKER OPENAI CONNECTIVITY DIAGNOSTIC")
    print("=" * 60)

    print("API key configured:", bool(settings.openai_api_key))
    print("Embedding enabled:", settings.embedding_enabled)
    print("Embedding model:", settings.openai_embedding_model)

    print("\nProxy configuration:")
    for name in ("HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "NO_PROXY"):
        value = os.environ.get(name)
        print(f"{name}:", "configured" if value else "not configured")

    print("\nDNS test:")
    try:
        addresses = socket.getaddrinfo(
            "api.openai.com", 443, type=socket.SOCK_STREAM
        )
        print("DNS resolution successful")
        for address in addresses[:3]:
            print("Address:", address[4][0])
    except Exception as exc:
        print("DNS FAILED:", type(exc).__name__, str(exc))

    print("\nTLS test:")
    try:
        context = ssl.create_default_context()
        with socket.create_connection(
            ("api.openai.com", 443), timeout=15
        ) as connection:
            with context.wrap_socket(
                connection, server_hostname="api.openai.com"
            ) as secure:
                print("TLS successful:", secure.version())
    except Exception as exc:
        print("TLS FAILED:", type(exc).__name__, str(exc))

    print("\nOpenAI API test:")
    try:
        from openai import OpenAI

        client = OpenAI(
            api_key=settings.openai_api_key,
            timeout=20,
            max_retries=0,
        )
        response = client.embeddings.create(
            model=settings.openai_embedding_model,
            input=["Docker connectivity diagnostic"],
        )
        print("API SUCCESS")
        print("Embedding dimensions:", len(response.data[0].embedding))
    except Exception as exc:
        print("API FAILED:", type(exc).__name__)
        print("Details:", str(exc)[:1000])


if __name__ == "__main__":
    main()
