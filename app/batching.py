"""Purchases written to the database in groups instead of one by one.

While one group is being written, the purchases that arrive form the next one. There is
no timer: a lone buyer is served at once, and the busier it gets, the larger the groups.
Each API process handles one group per event at a time, so the whole stock can stay in
the event row: only a handful of transactions compete for it.
"""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Row, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncConnection

from app.banco import engine
from app.compras import (
    PRAZO_DA_RESERVA,
    ChaveReutilizada,
    Esgotado,
    EventoNaoEncontrado,
    conferir_dono,
)
from app.modelos import Evento, Status
from app.seats import SeatTaken, check_choice, taken_among
from app.stock import AVAILABLE

MAX_BATCH = 500

_ORDER = "id, evento_id, comprador, chave_idempotencia, status, expira_em, seat"
_FIND = text(f"SELECT {_ORDER} FROM pedidos WHERE chave_idempotencia = ANY(:keys)")
_LOCK = text("SELECT disponiveis FROM eventos WHERE id = :event FOR NO KEY UPDATE")
_INSERT = text(
    f"""
    INSERT INTO pedidos (evento_id, comprador, chave_idempotencia, status, expira_em, seat)
    SELECT :event, buyer, key, '{Status.RESERVADO.value}', :expires, seat
    FROM unnest(CAST(:buyers AS text[]), CAST(:keys AS text[]), CAST(:seats AS int[]))
      WITH ORDINALITY AS arrived (buyer, key, seat, position)
    ORDER BY position
    ON CONFLICT (chave_idempotencia) DO NOTHING
    RETURNING {_ORDER}
    """
)
_TAKE = text("UPDATE eventos SET disponiveis = disponiveis - :sold WHERE id = :event")


@dataclass(eq=False)
class Purchase:
    buyer: str
    key: str
    seat: int | None = None
    answer: asyncio.Future = field(
        default_factory=lambda: asyncio.get_running_loop().create_future()
    )

    def resolve(self, result: tuple[Row[Any], bool] | Exception) -> None:
        if self.answer.done():  # the buyer gave up waiting
            return
        if isinstance(result, Exception):
            self.answer.set_exception(result)
        else:
            self.answer.set_result(result)


class Batcher:
    def __init__(self) -> None:
        self.waiting: dict[int, list[Purchase]] = {}
        self.tasks: set[asyncio.Task] = set()

    async def buy(
        self, event_id: int, buyer: str, key: str, seat: int | None = None
    ) -> tuple[Row[Any], bool]:
        """Returns the order and whether it is new, like compras.comprar."""
        purchase = Purchase(buyer, key, seat)
        if event_id in self.waiting:
            self.waiting[event_id].append(purchase)
        else:  # nobody is writing for this event: start now
            self.waiting[event_id] = [purchase]
            task = asyncio.create_task(self._run(event_id))
            self.tasks.add(task)  # asyncio only keeps weak references to tasks
            task.add_done_callback(self.tasks.discard)
        return await purchase.answer

    async def _run(self, event_id: int) -> None:
        while queue := self.waiting[event_id]:
            batch, self.waiting[event_id] = queue[:MAX_BATCH], queue[MAX_BATCH:]
            again = await self._write(event_id, batch)
            self.waiting[event_id][:0] = again
        del self.waiting[event_id]

    async def _write(self, event_id: int, batch: list[Purchase]) -> list[Purchase]:
        try:
            return await write_batch(event_id, batch)
        except Exception as error:
            refused = isinstance(error, DBAPIError) and not error.connection_invalidated
            if len(batch) == 1 or not refused:
                for purchase in batch:
                    purchase.resolve(error)
                return []
            # The database is up but refused something in this group, such as a name with
            # an invalid character. The others must not pay for it: write one by one.
            for purchase in batch:
                if not purchase.answer.done():
                    while await self._write(event_id, [purchase]):
                        pass
            return []


async def write_batch(event_id: int, batch: Sequence[Purchase]) -> list[Purchase]:
    """Answers every purchase, except the ones it returns, which must be tried again."""
    async with engine.connect() as connection:
        # Same shortcut as in compras.comprar: stock first, then the orders. A sold-out
        # event is answered without locking anything.
        event = (
            await connection.execute(
                select(AVAILABLE.label("available"), Evento.seated, Evento.capacidade).where(
                    Evento.id == event_id
                )
            )
        ).one_or_none()
        if event is None:
            for purchase in batch:
                purchase.resolve(EventoNaoEncontrado())
            return []
        pending = await _answer_known(connection, event_id, batch)
        pending = _refuse(pending, lambda p: check_choice(event.seated, event.capacidade, p.seat))
        if event.available <= 0:
            for purchase in pending:
                purchase.resolve(Esgotado())
            return []
        if not pending:
            return []

        # From here on nobody else sells or returns tickets of this event.
        available = await connection.scalar(_LOCK, {"event": event_id})
        pending = await _answer_known(connection, event_id, pending)
        first: dict[str, Purchase] = {}
        repeated = [p for p in pending if first.setdefault(p.key, p) is not p]
        if event.seated and available:
            await _give_seats(connection, event_id, first)
        lucky = list(first.values())[:available]
        orders = {}
        if lucky:
            rows = await connection.execute(
                _INSERT,
                {
                    "event": event_id,
                    "expires": datetime.now(UTC) + PRAZO_DA_RESERVA,
                    "buyers": [p.buyer for p in lucky],
                    "keys": [p.key for p in lucky],
                    "seats": [p.seat for p in lucky],
                },
            )
            orders = {row.chave_idempotencia: row for row in rows}
            await connection.execute(_TAKE, {"event": event_id, "sold": len(orders)})
        await connection.commit()

    # Only now, with everything saved, does anyone hear that they got a ticket.
    for purchase in lucky:
        if purchase.key in orders:
            purchase.resolve((orders[purchase.key], True))
    missing = [p for p in lucky if p.key not in orders]
    unlucky = list(first.values())[len(lucky) :]
    if missing:  # keys taken meanwhile in another event: their tickets are still free
        return [*missing, *unlucky, *repeated]
    for purchase in unlucky:
        purchase.resolve(Esgotado())
    return repeated  # the next group finds the order of the first click


def _refuse(
    batch: Sequence[Purchase], problem: Callable[[Purchase], Exception | None]
) -> list[Purchase]:
    accepted = []
    for purchase in batch:
        if error := problem(purchase):
            purchase.resolve(error)
        else:
            accepted.append(purchase)
    return accepted


async def _give_seats(
    connection: AsyncConnection, event_id: int, first: dict[str, Purchase]
) -> None:
    """Leaves in the group only the first to ask for each free seat."""
    taken = await taken_among(connection, event_id, [p.seat for p in first.values()])
    for purchase in list(first.values()):
        if purchase.seat in taken:
            purchase.resolve(SeatTaken())
            del first[purchase.key]
        else:
            taken.add(purchase.seat)


async def _answer_known(
    connection: AsyncConnection, event_id: int, batch: Sequence[Purchase]
) -> list[Purchase]:
    rows = await connection.execute(_FIND, {"keys": [p.key for p in batch]})
    orders = {row.chave_idempotencia: row for row in rows}
    pending = []
    for purchase in batch:
        order = orders.get(purchase.key)
        if order is None:
            pending.append(purchase)
            continue
        try:
            if order.seat != purchase.seat:
                raise ChaveReutilizada
            purchase.resolve((conferir_dono(order, event_id, purchase.buyer), False))
        except Exception as error:
            purchase.resolve(error)
    return pending
