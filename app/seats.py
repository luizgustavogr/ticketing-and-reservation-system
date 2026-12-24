"""Numbered seats.

An event, or a section of it, is either general admission, where a ticket is just a
ticket, or seated, where every ticket is a seat from 1 (closest to the stage) to the
capacity. Buying a seated ticket requires choosing one, and whoever confirms first gets
it: clicking holds nothing.

Two people never get the same seat. Purchases and returned tickets already lock the row
with the stock, so the check below is safe, and a unique index in the database has the last word.
"""

from collections.abc import Sequence

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncSession

from app.modelos import HOLDS_TICKET

# One dot per seat on the map. Above this, choosing one would be a struggle.
MAX_SEATS = 600

_HOLDS = ", ".join(f"'{status.value}'" for status in HOLDS_TICKET)
_TAKEN = text(
    f"""
    SELECT seat FROM pedidos
    WHERE evento_id = :event AND section_id IS NOT DISTINCT FROM CAST(:section AS int)
      AND seat = ANY(:seats) AND status IN ({_HOLDS})
    """
)
_FREE = text(
    f"""
    SELECT seat FROM generate_series(1, :capacity) AS seat
    WHERE NOT EXISTS (
      SELECT FROM pedidos p
      WHERE p.evento_id = :event AND p.section_id IS NOT DISTINCT FROM CAST(:section AS int)
        AND p.seat = seat.seat AND p.status IN ({_HOLDS})
    )
    ORDER BY seat LIMIT :count
    """
)


class SectionRequired(Exception):
    pass


class SectionInvalid(Exception):
    """The event has no such section, or no sections at all."""


class SeatRequired(Exception):
    pass


class SeatInvalid(Exception):
    """The event has no such seat, or no seats at all."""


class SeatTaken(Exception):
    """Someone else got it first. Other seats may still be free."""


def check_choice(seated: bool, capacity: int | None, seat: int | None) -> Exception | None:
    if seated and seat is None:
        return SeatRequired()
    if seat is not None and (not seated or not 1 <= seat <= capacity):
        return SeatInvalid()
    return None


async def taken_among(
    connection: AsyncConnection, event_id: int, section_id: int | None, seats: list[int]
) -> set[int]:
    """Only reliable while the row with the stock is locked."""
    values = {"event": event_id, "section": section_id, "seats": seats}
    return set(await connection.scalars(_TAKEN, values))


async def best_free(
    session: AsyncSession, event_id: int, section_id: int | None, capacity: int, count: int
) -> Sequence[int]:
    """The free seats closest to the stage. Only reliable while the row with the stock is locked."""
    values = {"event": event_id, "section": section_id, "capacity": capacity, "count": count}
    return (await session.scalars(_FREE, values)).all()
