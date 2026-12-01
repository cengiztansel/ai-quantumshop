import os

os.environ.setdefault("NVIDIA_API_KEY", "test-key-not-real")

import fakeredis  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture
async def redis():
    client = fakeredis.FakeAsyncRedis(decode_responses=True)
    yield client
    await client.aclose()
