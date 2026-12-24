import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError

from app import batching
from app.banco import criar_sessao
from app.batching import Batcher
from app.compras import ChaveReutilizada, Esgotado, EventoNaoEncontrado
from app.modelos import Evento, Pedido
from tests.apoio import available, executar, novo_evento


async def orders(event):
    async with criar_sessao() as sessao:
        return await sessao.scalar(
            select(func.count()).select_from(Pedido).where(Pedido.evento_id == event)
        )


def buy_all(batcher, event, purchases):
    return asyncio.gather(
        *(batcher.buy(event, buyer, key) for buyer, key in purchases), return_exceptions=True
    )


def different(count):
    return [(f"buyer-{i}", str(uuid4())) for i in range(count)]


def test_sells_exactly_the_stock_with_several_processes():
    async def scenario():
        event = await novo_evento(10, shards=0)
        # One batcher per API copy: they only meet in the database.
        answers = await asyncio.gather(
            *(buy_all(Batcher(), event, different(30)) for _ in range(4))
        )
        answers = [a for group in answers for a in group]
        assert sum(isinstance(a, tuple) for a in answers) == 10
        assert sum(isinstance(a, Esgotado) for a in answers) == 110
        assert (await orders(event), await available(event)) == (10, 0)

    executar(scenario)


def test_groups_purchases_that_arrive_together(monkeypatch):
    sizes = []
    original = batching.write_batch

    async def spy(target, batch):
        sizes.append(len(batch))
        return await original(target, batch)

    monkeypatch.setattr(batching, "write_batch", spy)
    monkeypatch.setattr(batching, "MAX_BATCH", 20)

    async def scenario():
        event = await novo_evento(50, shards=0)
        batcher = Batcher()
        answers = await buy_all(batcher, event, different(50))
        assert all(new for _, new in answers)
        assert sizes == [20, 20, 10]
        assert batcher.waiting == {}

    executar(scenario)


@pytest.mark.parametrize("capacity", [1, 5])
def test_simultaneous_clicks_create_one_order(capacity):
    async def scenario():
        event = await novo_evento(capacity, shards=0)
        clicks = [("ana", str(uuid4()))] * 10
        answers = await asyncio.gather(*(buy_all(Batcher(), event, clicks) for _ in range(2)))
        answers = [a for group in answers for a in group]
        assert len({order.id for order, _ in answers}) == 1
        assert sum(new for _, new in answers) == 1
        assert (await orders(event), await available(event)) == (1, capacity - 1)

    executar(scenario)


def test_one_bad_purchase_does_not_take_down_the_group():
    async def scenario():
        event = await novo_evento(10, shards=0)
        bad = ("null \x00 character", str(uuid4()))
        answers = await buy_all(Batcher(), event, [*different(3), bad, *different(3)])
        assert isinstance(answers[3], DBAPIError)
        assert all(isinstance(a, tuple) for i, a in enumerate(answers) if i != 3)
        assert (await orders(event), await available(event)) == (6, 4)

    executar(scenario)


def test_database_failure_reaches_everyone_at_once(monkeypatch):
    calls = []

    async def fail(target, batch):
        calls.append(len(batch))
        raise OSError("database down")

    monkeypatch.setattr(batching, "write_batch", fail)

    async def scenario():
        batcher = Batcher()
        answers = await buy_all(batcher, 1, different(30))
        assert all(isinstance(a, OSError) for a in answers)
        assert calls == [30]
        assert batcher.waiting == {}

    executar(scenario)


def test_key_used_elsewhere_is_refused_without_spending_a_ticket():
    async def scenario():
        event, other = await novo_evento(5, shards=0), await novo_evento(5, shards=0)
        batcher, key = Batcher(), str(uuid4())
        await batcher.buy(event, "ana", key)
        for target, buyer in ((event, "bruno"), (other, "ana")):
            with pytest.raises(ChaveReutilizada):
                await batcher.buy(target, buyer, key)
        assert (await available(event), await available(other)) == (4, 5)
        with pytest.raises(EventoNaoEncontrado):
            await batcher.buy(2**31 - 1, "ana", str(uuid4()))

    executar(scenario)


def test_waits_for_whoever_is_returning_a_ticket():
    """Same lock as the waitlist, so a sale cannot cut in on a returned ticket."""

    async def scenario():
        event = await novo_evento(1, shards=0)
        async with criar_sessao() as other:
            await other.execute(select(Evento.id).where(Evento.id == event).with_for_update())
            purchase = asyncio.create_task(Batcher().buy(event, "ana", str(uuid4())))
            await asyncio.sleep(0.3)
            assert not purchase.done()
            await other.rollback()
            assert (await asyncio.wait_for(purchase, 2))[1]

    executar(scenario)
