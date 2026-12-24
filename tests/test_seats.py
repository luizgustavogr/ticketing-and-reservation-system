import asyncio
import random
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app import pagamentos
from app.banco import criar_sessao, criar_sessao_direta
from app.batching import Batcher
from app.compras import ChaveReutilizada, Esgotado, comprar
from app.consultas import ver_resumos
from app.espera import entrar_na_espera
from app.main import auditoria
from app.modelos import HOLDS_TICKET, Pedido, Status
from app.seats import SeatInvalid, SeatRequired, SeatTaken
from tests.apoio import available, executar, novo_evento


async def buy(event, seat, buyer="ana", key=None):
    order, _ = await Batcher().buy(event, buyer, key or str(uuid4()), seat)
    return order


async def seats_of(event):
    async with criar_sessao() as sessao:
        rows = await sessao.scalars(
            select(Pedido.seat).where(Pedido.evento_id == event, Pedido.status.in_(HOLDS_TICKET))
        )
        return sorted(rows)


async def audit(event):
    async with criar_sessao() as sessao:
        return await auditoria(event, sessao)


async def pay(monkeypatch, order_id, approved):
    async def charge(_):
        return approved

    monkeypatch.setattr(pagamentos, "cobrar", charge)
    return await pagamentos.processar_pagamento(order_id)


async def join_waitlist(event, buyer):
    async with criar_sessao_direta() as sessao:
        order, _ = await entrar_na_espera(sessao, event, buyer, str(uuid4()))
        return order.id


def test_everyone_wants_the_same_seat():
    async def scenario():
        event = await novo_evento(10, seated=True)
        # Four batchers, like the four API copies.
        batchers = [Batcher() for _ in range(4)]
        answers = await asyncio.gather(
            *(batchers[i % 4].buy(event, f"b{i}", str(uuid4()), 7) for i in range(80)),
            return_exceptions=True,
        )
        assert sum(isinstance(a, tuple) for a in answers) == 1
        assert sum(isinstance(a, SeatTaken) for a in answers) == 79
        assert (await seats_of(event), await available(event)) == ([7], 9)

    executar(scenario)


def test_a_crowd_fills_the_hall_without_repeating_a_seat():
    async def scenario():
        capacity = 60
        event = await novo_evento(capacity, seated=True)
        batchers = [Batcher() for _ in range(4)]

        async def person(i):
            for seat in random.sample(range(1, capacity + 1), capacity):
                try:
                    await batchers[i % 4].buy(event, f"b{i}", str(uuid4()), seat)
                    return "bought"
                except SeatTaken:
                    continue
                except Esgotado:
                    return "sold out"
            return "gave up"

        answers = await asyncio.gather(*(person(i) for i in range(150)))
        assert answers.count("bought") == capacity
        assert await seats_of(event) == list(range(1, capacity + 1))
        report = await audit(event)
        assert (report["consistente"], report["seats_taken"]) == (True, capacity)

    executar(scenario)


def test_same_attempt_returns_the_same_seat():
    async def scenario():
        event, key = await novo_evento(5, seated=True), str(uuid4())
        clicks = await asyncio.gather(*(Batcher().buy(event, "ana", key, 3) for _ in range(6)))
        assert {(order.id, order.seat) for order, _ in clicks} == {(clicks[0][0].id, 3)}
        assert sum(new for _, new in clicks) == 1
        with pytest.raises(ChaveReutilizada):
            await buy(event, 4, key=key)
        assert await seats_of(event) == [3]

    executar(scenario)


def test_the_choice_must_fit_the_event():
    async def scenario():
        seated, standing = await novo_evento(5, seated=True), await novo_evento(5)
        with pytest.raises(SeatRequired):
            await buy(seated, None)
        with pytest.raises(SeatInvalid):
            await buy(seated, 6)
        with pytest.raises(SeatInvalid):
            await buy(standing, 1)
        # The strategies kept for comparison do not know about seats.
        async with criar_sessao() as sessao:
            with pytest.raises(SeatRequired):
                await comprar("atomico", sessao, seated, "ana", str(uuid4()))
        assert (await buy(standing, None)).seat is None
        assert (await available(seated), await available(standing)) == (5, 4)

    executar(scenario)


def test_a_declined_seat_goes_back_on_sale(monkeypatch):
    async def scenario():
        event = await novo_evento(3, seated=True)
        order = await buy(event, 2)
        assert await pay(monkeypatch, order.id, approved=False) == "declined"
        assert (await seats_of(event), await available(event)) == ([], 3)
        assert (await buy(event, 2, "bruno")).seat == 2

    executar(scenario)


def test_the_waitlist_inherits_the_returned_seats(monkeypatch):
    async def scenario():
        event = await novo_evento(4, seated=True)
        orders = [await buy(event, seat) for seat in (1, 2, 3, 4)]
        waiting = [await join_waitlist(event, name) for name in ("bia", "caio", "davi")]
        # Two reservations expire together, and then a payment is declined.
        async with criar_sessao() as sessao:
            late = [orders[3].id, orders[1].id]
            await sessao.execute(
                update(Pedido).where(Pedido.id.in_(late)).values(expira_em=Pedido.criado_em)
            )
            await sessao.commit()
            assert await pagamentos.expirar_reservas(sessao) == 2
        assert await pay(monkeypatch, orders[0].id, approved=False) == "declined"
        async with criar_sessao() as sessao:
            given = [(await sessao.get(Pedido, i)).seat for i in waiting]
        assert given == [2, 4, 1]
        assert (await seats_of(event), await available(event)) == ([1, 2, 3, 4], 0)
        assert (await audit(event))["consistente"]

    executar(scenario)


def test_the_live_panel_knows_every_seat(monkeypatch):
    async def scenario():
        event, standing = await novo_evento(9, seated=True), await novo_evento(9)
        paid = await buy(event, 5)
        await buy(event, 8)
        await buy(standing, None)
        await pay(monkeypatch, paid.id, approved=True)
        async with criar_sessao() as sessao:
            seen = await ver_resumos(sessao, [event, standing])
        assert (seen[event]["seats_paid"], seen[event]["seats_held"]) == ([5], [8])
        assert (seen[standing]["seats_paid"], seen[standing]["seats_held"]) == ([], [])

    executar(scenario)


def test_the_database_refuses_a_repeated_seat():
    async def scenario():
        event = await novo_evento(3, seated=True)
        await buy(event, 1)
        async with criar_sessao() as sessao:
            for status in (Status.RECUSADO, Status.RESERVADO):
                sessao.add(
                    Pedido(
                        evento_id=event,
                        comprador="x",
                        chave_idempotencia=str(uuid4()),
                        status=status,
                        seat=1,
                    )
                )
                if status == Status.RESERVADO:
                    with pytest.raises(IntegrityError):
                        await sessao.flush()
                else:
                    await sessao.flush()

    executar(scenario)
