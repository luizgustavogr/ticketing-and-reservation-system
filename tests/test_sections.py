import asyncio
import random
from uuid import uuid4

import pytest
from sqlalchemy import select, update

from app import pagamentos
from app.banco import criar_sessao, criar_sessao_direta
from app.batching import Batcher
from app.compras import ChaveReutilizada, Esgotado, comprar
from app.consultas import ver_eventos, ver_pedidos, ver_sections
from app.espera import HaIngressos, desistir, entrar_na_espera
from app.main import auditoria
from app.modelos import Evento, Pedido, Section
from app.seats import SeatInvalid, SeatRequired, SeatTaken, SectionInvalid, SectionRequired
from app.stock import create_categorized_event
from app.venues import VENUES, Category
from tests.apoio import available, executar, novo_evento


async def new_event(category, price=5000, **capacity):
    """Returns the event id and its sections by code, some of them made smaller."""
    async with criar_sessao() as sessao:
        event = (await create_categorized_event(sessao, "Test", category, price)).id
        for code, size in capacity.items():
            await sessao.execute(
                update(Section)
                .where(Section.event_id == event, Section.code == code.replace("_", "-"))
                .values(capacity=size, available=size)
            )
        await sessao.commit()
        rows = await sessao.scalars(select(Section).where(Section.event_id == event))
        return event, {section.code: section.id for section in rows}


async def buy(event, section, seat=None, buyer="ana", key=None):
    order, _ = await Batcher().buy(event, buyer, key or str(uuid4()), seat, section)
    return order


async def wait_for(event, section, buyer="bia", key=None):
    async with criar_sessao_direta() as sessao:
        return await entrar_na_espera(sessao, event, buyer, key or str(uuid4()), section)


async def pay(monkeypatch, order_id, approved):
    async def charge(_):
        return approved

    monkeypatch.setattr(pagamentos, "cobrar", charge)
    return await pagamentos.processar_pagamento(order_id)


async def section(event, section_id):
    async with criar_sessao() as sessao:
        found = await ver_eventos(sessao, Evento.id == event, sections=True)
    return next(s for s in found[0]["sections"] if s["id"] == section_id)


async def audit(event):
    async with criar_sessao() as sessao:
        return await auditoria(event, sessao)


def test_every_place_fits_its_drawing():
    for places in VENUES.values():
        assert len({place.code for place in places}) == len(places)
        assert min(place.price for place in places) == 100  # price_cents is the cheapest
        for place in places:
            assert place.per_row is None or place.capacity % place.per_row == 0


def test_the_floor_is_cheaper_and_only_boxes_have_seats():
    music = {place.code: place for place in VENUES[Category.MUSIC]}
    floors = [place for code, place in music.items() if "floor" in code]
    boxes = [place for code, place in music.items() if "box" in code]
    assert max(f.price for f in floors) < min(b.price for b in boxes)
    assert all(f.per_row is None for f in floors) and all(b.per_row for b in boxes)


def test_a_crowd_empties_several_sections_at_once():
    async def scenario():
        event, sections = await new_event(
            Category.MUSIC, front_floor=40, floor=50, box_left=16, box_right=16, box_center=24
        )
        seated = {"box-left": 16, "box-right": 16, "box-center": 24}
        batchers = [Batcher() for _ in range(4)]

        async def person(i):
            code = random.choice(list(sections))
            seats = (
                random.sample(range(1, seated[code] + 1), seated[code])
                if code in seated
                else [None]
            )
            for seat in seats:
                try:
                    await batchers[i % 4].buy(event, f"b{i}", str(uuid4()), seat, sections[code])
                    return "bought"
                except SeatTaken:
                    continue
                except Esgotado:
                    return "sold out"

        answers = await asyncio.gather(*(person(i) for i in range(500)))
        report = await audit(event)
        assert answers.count("bought") == 146
        assert (await available(event), report["consistente"]) == (0, True)
        assert (report["seats_taken"], report["vendidos_a_mais"]) == (56, 0)

    executar(scenario)


def test_the_same_seat_number_exists_in_each_section():
    async def scenario():
        event, sections = await new_event(Category.SPORTS)
        assert (await buy(event, sections["101"], 7)).seat == 7
        assert (await buy(event, sections["201"], 7)).seat == 7
        with pytest.raises(SeatTaken):
            await buy(event, sections["101"], 7)
        async with criar_sessao() as sessao:
            ids = [sections["101"], sections["102"]]
            seen = await ver_sections(sessao, ids)
        assert [seen[i]["seats_taken"] for i in ids] == [[7], []]
        assert seen[ids[0]]["disponiveis"] == 3600 - 2
        assert seen[ids[0]]["seats_held"] == []  # those belong to events without sections
        assert (await audit(event))["consistente"]

    executar(scenario)


def test_the_choice_must_fit_the_section():
    async def scenario():
        event, sections = await new_event(Category.MUSIC)
        other, _ = await new_event(Category.TALK)
        plain = await novo_evento(5)
        for wrong, place, seat, error in (
            (event, None, None, SectionRequired),
            (event, None, 1, SectionRequired),
            (other, sections["floor"], None, SectionInvalid),
            (plain, sections["floor"], None, SectionInvalid),
            (event, sections["floor"], 1, SeatInvalid),
            (event, sections["box-left"], None, SeatRequired),
            (event, sections["box-left"], 49, SeatInvalid),
        ):
            with pytest.raises(error):
                await buy(wrong, place, seat)
        async with criar_sessao() as sessao:
            with pytest.raises(SectionRequired):
                await comprar("atomico", sessao, event, "ana", str(uuid4()))
        assert await available(event) == 2168

    executar(scenario)


def test_same_attempt_is_one_order_and_changing_section_is_another():
    async def scenario():
        event, sections = await new_event(Category.MUSIC)
        key = str(uuid4())
        clicks = await asyncio.gather(
            *(Batcher().buy(event, "ana", key, None, sections["floor"]) for _ in range(6))
        )
        assert len({order.id for order, _ in clicks}) == 1
        assert sum(new for _, new in clicks) == 1
        with pytest.raises(ChaveReutilizada):
            await buy(event, sections["front-floor"], key=key)

    executar(scenario)


def test_each_section_has_its_own_waitlist(monkeypatch):
    async def scenario():
        event, sections = await new_event(Category.MUSIC, floor=1, box_left=2)
        floor, box = sections["floor"], sections["box-left"]
        on_floor = await buy(event, floor)
        first, second = await buy(event, box, 1), await buy(event, box, 2)

        with pytest.raises(HaIngressos):  # the event has tickets, and so does this section
            await wait_for(event, sections["front-floor"])
        with pytest.raises(SectionRequired):
            await wait_for(event, None)
        with pytest.raises(SectionInvalid):
            await wait_for(event, 999_999)
        key = str(uuid4())
        bia, position = await wait_for(event, floor, "bia", key)
        again, _ = await wait_for(event, floor, "bia", key)
        caio, other_position = await wait_for(event, box, "caio")
        assert (again.id, position, other_position) == (bia.id, 1, 1)

        # The box returns a seat: it goes to who waits for the box, not to who came first.
        assert await pay(monkeypatch, second.id, approved=False) == "declined"
        async with criar_sessao() as sessao:
            seen = await ver_pedidos(sessao, [bia.id, caio.id])
        assert (seen[caio.id]["status"], seen[caio.id]["seat"]) == ("reservado", 2)
        assert (seen[bia.id]["status"], seen[bia.id]["posicao"]) == ("em_espera", 1)

        # Everyone waiting for the floor gives up, so its ticket goes back to the floor.
        async with criar_sessao() as sessao:
            await desistir(sessao, bia.id, key)
        await pay(monkeypatch, on_floor.id, approved=False)
        assert ((await section(event, floor))["available"], first.seat) == (1, 1)
        assert ((await section(event, box))["available"]) == 0
        assert (await audit(event))["consistente"]

    executar(scenario)


def test_expired_reservations_go_back_to_their_sections():
    async def scenario():
        event, sections = await new_event(Category.MUSIC)
        plain = await novo_evento(3)
        for code in ("floor", "floor", "front-floor"):
            await buy(event, sections[code])
        await Batcher().buy(plain, "ana", str(uuid4()))
        async with criar_sessao() as sessao:
            await sessao.execute(update(Pedido).values(expira_em=Pedido.criado_em))
            await sessao.commit()
            assert await pagamentos.expirar_reservas(sessao) >= 4
        assert (await section(event, sections["floor"]))["available"] == 1500
        assert (await section(event, sections["front-floor"]))["available"] == 500
        assert (await available(event), await available(plain)) == (2168, 3)

    executar(scenario)


def test_online_never_sells_out(monkeypatch):
    async def scenario():
        event, sections = await new_event(Category.ONLINE)
        online = sections["online"]
        batchers = [Batcher() for _ in range(4)]
        answers = await asyncio.gather(
            *(batchers[i % 4].buy(event, f"b{i}", str(uuid4()), None, online) for i in range(300))
        )
        assert all(new for _, new in answers)
        assert await pay(monkeypatch, answers[0][0].id, approved=False) == "declined"
        with pytest.raises(HaIngressos):
            await wait_for(event, online)
        seen = await section(event, online)
        assert (seen["available"], seen["capacity"], seen["taken"]) == (None, None, 299)
        report = await audit(event)
        assert (report["disponiveis"], report["consistente"]) == (None, True)

    executar(scenario)


def test_the_audit_notices_a_mistake_hidden_by_another_section():
    async def scenario():
        event, sections = await new_event(Category.MUSIC)
        assert (await audit(event))["consistente"]
        async with criar_sessao() as sessao:
            for code, change in (("floor", -1), ("front-floor", 1)):  # the total is the same
                await sessao.execute(
                    update(Section)
                    .where(Section.id == sections[code])
                    .values(available=Section.available + change)
                )
            await sessao.commit()
        assert await available(event) == 2168
        assert not (await audit(event))["consistente"]

    executar(scenario)
