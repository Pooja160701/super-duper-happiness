
import pytest

from regulasense.retrieval_cache import QueryEmbeddingCache


@pytest.mark.asyncio
async def test_cache_returns_same_tenant_embedding():
    cache = QueryEmbeddingCache(max_entries=4, ttl_seconds=60)
    calls = 0

    async def factory():
        nonlocal calls
        calls += 1
        return [0.1, 0.2, 0.3]

    first, first_hit = await cache.get_or_create(
        "tenant-a", "model-a", "  What is Article 21? ", factory
    )
    second, second_hit = await cache.get_or_create(
        "tenant-a", "model-a", "what is article 21?", factory
    )

    assert first == second
    assert first_hit is False
    assert second_hit is True
    assert calls == 1


@pytest.mark.asyncio
async def test_cache_does_not_share_embeddings_between_tenants():
    cache = QueryEmbeddingCache(max_entries=4, ttl_seconds=60)
    calls = 0

    async def factory():
        nonlocal calls
        calls += 1
        return [0.1, 0.2]

    await cache.get_or_create("tenant-a", "model-a", "question", factory)
    await cache.get_or_create("tenant-b", "model-a", "question", factory)

    assert calls == 2


@pytest.mark.asyncio
async def test_cache_separates_embedding_models():
    cache = QueryEmbeddingCache(max_entries=4, ttl_seconds=60)
    calls = 0

    async def factory():
        nonlocal calls
        calls += 1
        return [0.1, 0.2]

    await cache.get_or_create("tenant-a", "model-a", "question", factory)
    await cache.get_or_create("tenant-a", "model-b", "question", factory)

    assert calls == 2


@pytest.mark.asyncio
async def test_cache_is_bounded():
    cache = QueryEmbeddingCache(max_entries=2, ttl_seconds=60)

    async def factory():
        return [0.1]

    for query in ("one", "two", "three"):
        await cache.get_or_create("tenant-a", "model-a", query, factory)

    assert await cache.size() == 2


@pytest.mark.asyncio
async def test_none_embedding_is_not_cached():
    cache = QueryEmbeddingCache(max_entries=4, ttl_seconds=60)
    calls = 0

    async def factory():
        nonlocal calls
        calls += 1
        return None

    await cache.get_or_create("tenant-a", "model-a", "question", factory)
    await cache.get_or_create("tenant-a", "model-a", "question", factory)

    assert calls == 2
    assert await cache.size() == 0


@pytest.mark.asyncio
async def test_cache_returns_copies():
    cache = QueryEmbeddingCache(max_entries=4, ttl_seconds=60)

    async def factory():
        return [0.1, 0.2]

    first, _ = await cache.get_or_create(
        "tenant-a", "model-a", "question", factory
    )
    first[0] = 99

    second, hit = await cache.get_or_create(
        "tenant-a", "model-a", "question", factory
    )

    assert hit is True
    assert second == [0.1, 0.2]
