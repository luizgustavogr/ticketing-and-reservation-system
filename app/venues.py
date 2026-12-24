"""The four kinds of events and the place where each one happens.

Every place is divided into sections, each with its own price, stock and waitlist. The
site draws them by their code (frontend/src/venues.ts), so the codes must match there.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

from app.modelos import Section


class Category(StrEnum):
    TALK = "talk"
    SPORTS = "sports"
    MUSIC = "music"
    ONLINE = "online"


@dataclass(frozen=True)
class Place:
    code: str
    name: str
    price: int  # % of the cheapest ticket of the event
    capacity: int | None = None  # None: no limit
    per_row: int | None = None  # None: no numbered seats


def _stadium() -> Iterator[Place]:
    # Twelve sections per ring, clockwise from the middle of the top sideline.
    sidelines = {1, 2, 6, 7, 8, 12}
    for i in range(1, 13):
        yield Place(f"{100 + i}", f"Lower {100 + i}", 300 if i in sidelines else 200, 120, 15)
    for i in range(1, 13):
        yield Place(f"{200 + i}", f"Upper {200 + i}", 150 if i in sidelines else 100, 180, 18)


VENUES: dict[Category, list[Place]] = {
    Category.TALK: [
        Place("front", "Front rows", 200, 60, 20),
        Place("middle", "Middle rows", 150, 100, 20),
        Place("back", "Back rows", 100, 140, 20),
    ],
    Category.SPORTS: list(_stadium()),
    Category.MUSIC: [
        Place("front-floor", "Front floor", 200, 500),
        Place("floor", "Floor", 100, 1500),
        Place("box-left", "Left box", 300, 48, 8),
        Place("box-right", "Right box", 300, 48, 8),
        Place("box-center", "Center box", 400, 72, 12),
    ],
    Category.ONLINE: [Place("online", "Online access", 100)],
}


def capacity_of(category: Category) -> int | None:
    sizes = [place.capacity for place in VENUES[category]]
    return None if None in sizes else sum(sizes)


def sections_of(event_id: int, category: Category, price_cents: int) -> list[Section]:
    return [
        Section(
            event_id=event_id,
            code=place.code,
            name=place.name,
            price_cents=price_cents * place.price // 100,
            capacity=place.capacity,
            available=place.capacity,
            per_row=place.per_row,
        )
        for place in VENUES[category]
    ]
