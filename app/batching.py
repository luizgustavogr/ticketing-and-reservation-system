"""Purchases written to the database in groups instead of one by one.

While one group is being written, the purchases that arrive form the next one. There is
no timer: a lone buyer is served at once, and the busier it gets, the larger the groups.
Each API process handles one group per event at a time, so the whole stock can stay in
the event row: only a handful of transactions compete for it.

In events with sections, each section has its own row and its own groups, so people
buying in different sections never wait for each other.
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
from app.modelos import Evento, Section, Status
from app.seats import (
    SeatTaken,
    SectionInvalid,
    SectionRequired,
    check_choice,
    taken_among,
)
from app.stock import AVAILABLE

MAX_BATCH = 500

_ORDER = "id, evento_id, comprador, chave_idempotencia, status, expira_em, seat, section_id"
_FIND = text(f"SELECT {_ORDER} FROM pedidos WHERE chave_idempotencia = ANY(:keys)")
_LOCK_EVENT = text("SELECT disponiveis FROM eventos WHERE id = :id FOR NO KEY UPDATE")
_LOCK_SECTION = text("SELECT available FROM sections WHERE id = :id FOR NO KEY UPDATE")
_INSERT = text(
    f"""
    INSERT INTO pedidos
      (evento_id, section_id, comprador, chave_idempotencia, status, expira_em, seat)
    SELECT :event, CAST(:section AS int), buyer, key, '{Status.RESERVADO.value}', :expires, seat
    FROM unnest(CAST(:buyers AS text[]), CAST(:keys AS text[]), CAST(:seats AS int[]))
      WITH ORDINALITY AS arrived (buyer, key, seat, position)
    ORDER BY position
    ON CONFLICT (chave_idempotencia) DO NOTHING
    RETURNING {_ORDER}
    """
)
_TAKE_EVENT = text("UPDATE eventos SET disponiveis = disponiveis - :sold WHERE id = :id")
_TAKE_SECTION = text("UPDATE sections SET available = available - :sold WHERE id = :id")

Target = tuple[int, int | None]  # event and section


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
        self.waiting: dict[Target, list[Purchase]] = {}
        self.tasks: set[asyncio.Task] = set()

    async def buy(
        self,
        event_id: int,
        buyer: str,
        key: str,
        seat: int | None = None,
        section_id: int | None = None,
    ) -> tuple[Row[Any], bool]:
        """Returns the order and whether it is new, like compras.comprar."""
        purchase = Purchase(buyer, key, seat)
        target = (event_id, section_id)
        if target in self.waiting:
            self.waiting[target].append(purchase)
        else:  # nobody is writing for this event or section: start now
            self.waiting[target] = [purchase]
            task = asyncio.create_task(self._run(target))
            self.tasks.add(task)  # asyncio only keeps weak references to tasks
            task.add_done_callback(self.tasks.discard)
        return await purchase.answer

    async def _run(self, target: Target) -> None:
        while queue := self.waiting[target]:
            batch, self.waiting[target] = queue[:MAX_BATCH], queue[MAX_BATCH:]
            again = await self._write(target, batch)
            self.waiting[target][:0] = again
        del self.waiting[target]

    async def _write(self, target: Target, batch: list[Purchase]) -> list[Purchase]:
        try:
            return await write_batch(target, batch)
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
                    while await self._write(target, [purchase]):
                        pass
            return []


async def _read_stock(connection: AsyncConnection, target: Target) -> Row[Any] | Exception:
    event_id, section_id = target
    if section_id is None:
        query = select(
            AVAILABLE.label("available"),
            Evento.capacidade.label("capacity"),
            Evento.seated,
            Evento.category,
        ).where(Evento.id == event_id)
        event = (await connection.execute(query)).one_or_none()
        if event is None:
            return EventoNaoEncontrado()
        return SectionRequired() if event.category else event
    query = select(
        Section.available, Section.capacity, Section.per_row.is_not(None).label("seated")
    ).where(Section.id == section_id, Section.event_id == event_id)
    return (await connection.execute(query)).one_or_none() or SectionInvalid()


async def write_batch(target: Target, batch: Sequence[Purchase]) -> list[Purchase]:
    """Answers every purchase, except the ones it returns, which must be tried again."""
    event_id, section_id = target
    async with engine.connect() as connection:
        # Same shortcut as in compras.comprar: stock first, then the orders. A sold-out
        # event is answered without locking anything.
        stock = await _read_stock(connection, target)
        if isinstance(stock, Exception):
            for purchase in batch:
                purchase.resolve(stock)
            return []
        pending = await _answer_known(connection, target, batch)
        pending = _refuse(pending, lambda p: check_choice(stock.seated, stock.capacity, p.seat))
        limited = stock.available is not None
        if limited and stock.available <= 0:
            for purchase in pending:
                purchase.resolve(Esgotado())
            return []
        if not pending:
            return []

        available = None  # no limit: nothing to compete for, so nothing to lock
        if limited:
            # From here on nobody else sells or returns tickets of this event or section.
            lock = _LOCK_EVENT if section_id is None else _LOCK_SECTION
            available = await connection.scalar(lock, {"id": section_id or event_id})
            pending = await _answer_known(connection, target, pending)
        first: dict[str, Purchase] = {}
        repeated = [p for p in pending if first.setdefault(p.key, p) is not p]
        if stock.seated and available:
            await _give_seats(connection, target, first)
        lucky = list(first.values())[:available]
        orders = {}
        if lucky:
            rows = await connection.execute(
                _INSERT,
                {
                    "event": event_id,
                    "section": section_id,
                    "expires": datetime.now(UTC) + PRAZO_DA_RESERVA,
                    "buyers": [p.buyer for p in lucky],
                    "keys": [p.key for p in lucky],
                    "seats": [p.seat for p in lucky],
                },
            )
            orders = {row.chave_idempotencia: row for row in rows}
            if limited:
                take = _TAKE_EVENT if section_id is None else _TAKE_SECTION
                await connection.execute(take, {"id": section_id or event_id, "sold": len(orders)})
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
    connection: AsyncConnection, target: Target, first: dict[str, Purchase]
) -> None:
    """Leaves in the group only the first to ask for each free seat."""
    taken = await taken_among(connection, *target, [p.seat for p in first.values()])
    for purchase in list(first.values()):
        if purchase.seat in taken:
            purchase.resolve(SeatTaken())
            del first[purchase.key]
        else:
            taken.add(purchase.seat)


async def _answer_known(
    connection: AsyncConnection, target: Target, batch: Sequence[Purchase]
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
            event_id, section_id = target
            conferir_dono(order, event_id, purchase.buyer, section_id)
            purchase.resolve((order, False))
        except Exception as error:
            purchase.resolve(error)
    return pending
