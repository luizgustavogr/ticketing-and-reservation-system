import asyncio
import os
from contextlib import asynccontextmanager
from uuid import uuid4

import pytest
from redis import Redis
from redis.exceptions import RedisError

from app.banco import criar_sessao
from app.batching import Batcher
from app.compras import Esgotado
from app.espera import devolver_ingressos
from app.gate import REDIS_URL, REFRESH, Gate
from tests.apoio import available, executar, novo_evento

TEST_URL = REDIS_URL.rsplit("/", 1)[0] + "/15"  # a database of its own, cleaned below


@asynccontextmanager
async def gates(count=1, url=TEST_URL):
    created = [Gate(Batcher(), url) for _ in range(count)]
    try:
        yield created
    finally:
        for gate in created:
            await gate.redis.aclose()
            await gate.redis.connection_pool.disconnect()


@pytest.fixture
def redis():
    client = Redis.from_url(TEST_URL, socket_connect_timeout=1)
    try:
        client.flushdb()
    except RedisError:
        if os.environ.get("CI"):
            raise
        pytest.skip("Redis is off: docker compose --profile redis up -d redis")
    yield client
    client.close()


def test_sells_exactly_the_stock_and_shields_the_database(redis):
    async def scenario():
        event = await novo_evento(10, shards=0)
        async with gates(4) as copies:
            await copies[0].buy(event, "first", str(uuid4()))
            answers = await asyncio.gather(
                *(copies[i % 4].buy(event, f"b{i}", str(uuid4())) for i in range(100)),
                return_exceptions=True,
            )
        assert sum(isinstance(a, tuple) for a in answers) == 9
        assert sum(isinstance(a, Esgotado) for a in answers) == 91
        assert await available(event) == 0

    executar(scenario)


def test_retry_after_sold_out_finds_the_order_even_if_redis_was_emptied(redis):
    async def scenario():
        event, key = await novo_evento(1, shards=0), str(uuid4())
        async with gates() as (gate,):
            order, new = await gate.buy(event, "ana", key)
            assert new
            for _ in range(2):
                again, new = await gate.buy(event, "ana", key)
                assert (again.id, new) == (order.id, False)
                redis.flushdb()

    executar(scenario)


def test_buyer_served_while_the_count_loads_is_remembered(redis):
    async def scenario():
        event, key = await novo_evento(1, shards=0), str(uuid4())
        async with gates() as (gate,):
            redis.set(f"gate:{event}:left:loading", 1)  # another copy is reading it
            order, _ = await gate.buy(event, "ana", key)
            redis.delete(f"gate:{event}:left:loading")
            # That copy read the orders just before this one was saved.
            redis.sadd(f"gate:{event}:keys", "")
            redis.set(f"gate:{event}:left", 0)
            again, new = await gate.buy(event, "ana", key)
            assert (again.id, new) == (order.id, False)

    executar(scenario)


def test_returned_ticket_reopens_the_gate(redis):
    async def scenario():
        event = await novo_evento(1, shards=0)
        async with gates() as (gate,):
            await gate.buy(event, "ana", str(uuid4()))
            with pytest.raises(Esgotado):
                await gate.buy(event, "bruno", str(uuid4()))
            async with criar_sessao() as sessao:
                await devolver_ingressos(sessao, event, 1)
                await sessao.commit()
            await asyncio.sleep(REFRESH + 0.2)
            assert (await gate.buy(event, "bruno", str(uuid4())))[1]

    executar(scenario)


def test_sells_without_redis():
    async def scenario():
        event = await novo_evento(1, shards=0)
        async with gates(url="redis://127.0.0.1:1/0") as (gate,):
            assert (await gate.buy(event, "ana", str(uuid4())))[1]
            with pytest.raises(Esgotado):
                await gate.buy(event, "bruno", str(uuid4()))

    executar(scenario)
