"""Stock split into shards, so purchases of the same event do not queue for one row.

An event's free tickets are the sum of two places:

- its shards (stock_shards), filled when the event is created. They only go down;
- eventos.disponiveis, which receives returned tickets when nobody is waiting.

That split is what keeps the waitlist rule safe. Someone joining the waitlist locks the
event row, and Postgres re-reads only that row after waiting for a lock. A returned
ticket lands exactly there, so it is always seen. The shards may be read slightly out of
date, but since they never go up, an empty shard is empty for good.
"""

import os
from datetime import datetime

from sqlalchemy import DateTime, func, insert, literal, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modelos import Evento, Pedido, Status, StockShard

SHARDS = int(os.environ.get("STOCK_SHARDS", "16"))

_in_shards = (
    select(func.coalesce(func.sum(StockShard.available), 0))
    .where(StockShard.event_id == Evento.id)
    .correlate(Evento)
    .scalar_subquery()
)
# Free tickets of an event, for any query that reads from eventos.
AVAILABLE = Evento.disponiveis + _in_shards


async def create_event(
    sessao: AsyncSession, nome: str, capacity: int, shards: int, seated: bool = False
) -> Evento:
    """With zero shards, the whole stock stays in the event row."""
    evento = Evento(
        nome=nome, capacidade=capacity, disponiveis=0 if shards else capacity, seated=seated
    )
    sessao.add(evento)
    await sessao.flush()
    if shards:
        each, extra = divmod(capacity, shards)
        sessao.add_all(
            StockShard(event_id=evento.id, shard=i, available=each + (i < extra))
            for i in range(shards)
        )
    await sessao.commit()
    return evento


async def _try_shard(
    sessao: AsyncSession,
    evento_id: int,
    comprador: str,
    chave: str,
    expira_em: datetime,
    skip_locked: bool,
) -> Pedido | None:
    has_tickets = (StockShard.event_id == evento_id, StockShard.available > 0)
    if skip_locked:
        chosen = select(StockShard.event_id, StockShard.shard).where(*has_tickets)
        chosen = chosen.order_by(func.random()).limit(1)
    else:
        # Picks the shard before locking, so that it locks only that one. Locking while
        # searching would keep a shard that ran out and then wait for another: two
        # purchases doing it in opposite orders would block each other forever.
        other = aliased(StockShard)
        picked = (
            select(other.shard)
            .where(other.event_id == evento_id, other.available > 0)
            .order_by(func.random())
            .limit(1)
            .scalar_subquery()
        )
        chosen = select(StockShard.event_id, StockShard.shard).where(
            *has_tickets, StockShard.shard == picked
        )
    chosen = chosen.with_for_update(skip_locked=skip_locked, key_share=True).cte("chosen")
    taken = (
        update(StockShard)
        .where(StockShard.event_id == chosen.c.event_id, StockShard.shard == chosen.c.shard)
        .values(available=StockShard.available - 1)
        .returning(StockShard.event_id)
        .cte("taken")
    )
    return await sessao.scalar(
        insert(Pedido)
        .from_select(
            ["evento_id", "comprador", "chave_idempotencia", "status", "expira_em"],
            select(
                taken.c.event_id,
                literal(comprador),
                literal(chave),
                literal(Status.RESERVADO.value),
                literal(expira_em, DateTime(timezone=True)),
            ),
        )
        .returning(Pedido)
    )


async def take_from_shard(
    sessao: AsyncSession, evento_id: int, comprador: str, chave: str, expira_em: datetime
) -> Pedido | None:
    """Takes a ticket from any shard and records the order, in a single statement.

    Returns None only when every shard is empty.
    """
    while True:
        # First a shard nobody is using; if all are busy, wait for one of them.
        for skip_locked in (True, False):
            pedido = await _try_shard(sessao, evento_id, comprador, chave, expira_em, skip_locked)
            if pedido is not None:
                await sessao.commit()
                return pedido
        left = await sessao.scalar(
            select(func.count()).where(StockShard.event_id == evento_id, StockShard.available > 0)
        )
        if not left:
            return None
