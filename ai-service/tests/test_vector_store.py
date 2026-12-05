import pytest

from app.core.config import settings
from app.services import vector_store
from app.services.vector_store import Hit, VectorStoreError


class FakeConn:
    def __init__(self):
        self.rows = []
        self.error = None
        self.execute_result = "DELETE 2"
        self.calls = []

    async def fetch(self, query, *args):
        self.calls.append(("fetch", query, args))
        if self.error:
            raise self.error
        return self.rows

    async def execute(self, query, *args):
        self.calls.append(("execute", query, args))
        if self.error:
            raise self.error
        return self.execute_result

    async def executemany(self, query, rows):
        self.calls.append(("executemany", query, rows))
        if self.error:
            raise self.error


class _Acquire:
    def __init__(self, conn):
        self.conn = conn

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, *exc):
        return False


class FakePool:
    def __init__(self, conn):
        self.conn = conn

    def acquire(self):
        return _Acquire(self.conn)


@pytest.fixture
def conn(monkeypatch):
    fake = FakeConn()
    monkeypatch.setattr(vector_store, "_pool", FakePool(fake))
    return fake


def test_vector_literal_format():
    assert vector_store.to_vector_literal([1, 2.5]) == "[1.0,2.5]"


async def test_nearest_maps_rows_and_passes_parameters(conn):
    conn.rows = [{"product_id": 4, "score": 0.58}, {"product_id": 2, "score": 0.2}]

    hits = await vector_store.nearest([0.1, 0.2], 3)

    assert hits == [Hit(4, 0.58), Hit(2, 0.2)]
    _, _, args = conn.calls[0]
    assert args == ("[0.1,0.2]", 3, settings.EMBEDDING_MODEL)


async def test_upsert_sends_literals_and_model(conn):
    await vector_store.upsert([(7, "hash", [1, 2])])

    _, _, rows = conn.calls[0]
    assert rows == [(7, "hash", settings.EMBEDDING_MODEL, "[1.0,2.0]")]


async def test_upsert_with_no_items_does_nothing(conn):
    await vector_store.upsert([])
    assert conn.calls == []


async def test_delete_except_returns_deleted_count(conn):
    deleted = await vector_store.delete_except({3, 1})

    assert deleted == 2
    assert conn.calls[0][2] == ([1, 3],)


@pytest.mark.parametrize("error", [OSError("down"), TimeoutError()])
async def test_connection_problems_become_vector_store_errors(conn, error):
    conn.error = error
    with pytest.raises(VectorStoreError):
        await vector_store.nearest([0.1], 3)
