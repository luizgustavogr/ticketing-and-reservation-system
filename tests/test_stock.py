import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from app.banco import criar_sessao
from app.compras import Esgotado, abrir_sessao, comprar
from app.espera import devolver_ingressos
from app.modelos import Evento, StockShard
from tests.apoio import available, executar, novo_evento


async def buy(evento_id):
    async with abrir_sessao("sharded") as sessao:
        return (await comprar("sharded", sessao, evento_id, "ana", str(uuid4())))[0].id


async def shards(evento_id):
    async with criar_sessao() as sessao:
        return (
            await sessao.scalars(
                select(StockShard.available)
                .where(StockShard.event_id == evento_id)
                .order_by(StockShard.shard)
            )
        ).all()


@pytest.mark.parametrize("capacity, expected", [(10, [3, 3, 2, 2]), (2, [1, 1, 0, 0])])
def test_stock_is_spread_over_the_shards(capacity, expected):
    async def scenario():
        event = await novo_evento(capacity, shards=4)
        assert await shards(event) == expected
        assert await available(event) == capacity

    executar(scenario)


def test_purchase_does_not_wait_for_a_busy_shard():
    async def scenario():
        event = await novo_evento(8, shards=4)
        async with criar_sessao() as other:
            await other.execute(
                select(StockShard)
                .where(StockShard.event_id == event, StockShard.shard < 3)
                .with_for_update()
            )
            for _ in range(2):  # only shard 3 is free, and it holds 2 tickets
                await asyncio.wait_for(buy(event), 2)
        assert await shards(event) == [2, 2, 2, 0]

    executar(scenario)


def test_purchase_waits_when_the_last_ticket_is_busy():
    """Busy is not sold out: if the other purchase falls through, the ticket is still there."""

    async def scenario():
        event = await novo_evento(1, shards=4)
        async with criar_sessao() as other:
            await other.execute(
                update(StockShard)
                .where(StockShard.event_id == event, StockShard.shard == 0)
                .values(available=0)
            )
            purchase = asyncio.create_task(buy(event))
            await asyncio.sleep(0.3)
            assert not purchase.done()
            await other.rollback()
            await asyncio.wait_for(purchase, 2)
        assert await available(event) == 0

    executar(scenario)


def test_returned_ticket_goes_to_the_event_row_and_can_be_bought():
    async def scenario():
        event = await novo_evento(4, shards=4)
        for _ in range(4):
            await buy(event)
        with pytest.raises(Esgotado):
            await buy(event)
        async with criar_sessao() as sessao:
            await devolver_ingressos(sessao, event, 1)
            await sessao.commit()
        assert await shards(event) == [0, 0, 0, 0]
        async with criar_sessao() as sessao:
            assert (await sessao.get(Evento, event)).disponiveis == 1
        await buy(event)
        assert await available(event) == 0

    executar(scenario)
