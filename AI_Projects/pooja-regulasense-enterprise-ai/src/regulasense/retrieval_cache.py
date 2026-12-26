"""Tenant-scoped, bounded TTL cache for query embeddings."""

import asyncio
import time
from collections import OrderedDict
from typing import Awaitable, Callable


class QueryEmbeddingCache:
    def __init__(self, max_entries: int = 256, ttl_seconds: int = 300):
        if max_entries < 1 or ttl_seconds < 1:
            raise ValueError("Cache size and TTL must be positive")

        self.max_entries = max_entries
        self.ttl_seconds = ttl_seconds
        self._entries: OrderedDict[tuple, tuple[float, list[float]]] = OrderedDict()
        self._lock = asyncio.Lock()

    async def get_or_create(
        self,
        tenant_id: str,
        model: str,
        query: str,
        factory: Callable[[], Awaitable[list[float] | None]],
    ) -> tuple[list[float] | None, bool]:
        normalized = " ".join(query.casefold().split())
        key = (str(tenant_id), model, normalized)
        now = time.monotonic()

        async with self._lock:
            cached = self._entries.get(key)
            if cached is not None:
                expires_at, vector = cached
                if expires_at > now:
                    self._entries.move_to_end(key)
                    return list(vector), True
                del self._entries[key]

        vector = await factory()
        if vector is None:
            return None, False

        stored = [float(value) for value in vector]

        async with self._lock:
            # Remove expired entries before inserting.
            now = time.monotonic()
            expired = [
                item_key
                for item_key, (expires_at, _) in self._entries.items()
                if expires_at <= now
            ]
            for item_key in expired:
                self._entries.pop(item_key, None)

            self._entries[key] = (now + self.ttl_seconds, stored)
            self._entries.move_to_end(key)

            while len(self._entries) > self.max_entries:
                self._entries.popitem(last=False)

        return list(stored), False

    async def clear(self) -> None:
        async with self._lock:
            self._entries.clear()

    async def size(self) -> int:
        async with self._lock:
            return len(self._entries)


query_embedding_cache = QueryEmbeddingCache(
    max_entries=256,
    ttl_seconds=300,
)
