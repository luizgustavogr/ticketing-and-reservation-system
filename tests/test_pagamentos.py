import asyncio
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, update

from app import pagamentos, provedor
from app.banco import criar_sessao
from app.compras import abrir_sessao, comprar
from app.modelos import Cobranca, Evento, Pedido
from app.pagamentos import estornar_orfas, expirar_reservas, processar_pagamento
from tests.apoio import executar, novo_evento


@pytest.fixture(autouse=True)
def provedor_previsivel(monkeypatch):
    monkeypatch.setattr(provedor, "FALHA", 0)
    monkeypatch.setattr(provedor, "RECUSA", 0)
    monkeypatch.setattr(provedor.random, "uniform", lambda *_: 0)


async def reservar(evento_id):
    async with abrir_sessao("atomico") as sessao:
        pedido, _ = await comprar(
            "atomico", sessao, evento_id, "ana", str(uuid4())
        )
        return pedido.id


async def vencer(pedido_id):
    async with criar_sessao() as sessao:
        await sessao.execute(
            update(Pedido)
            .where(Pedido.id == pedido_id)
            .values(expira_em=func.now() - timedelta(seconds=1))
        )
        await sessao.commit()


async def expirar():
    async with criar_sessao() as sessao:
        await expirar_reservas(sessao)


async def situacao(evento_id, pedido_id):
    async with criar_sessao() as sessao:
        cobranca = await sessao.get(Cobranca, pedido_id)
        return (
            (await sessao.get(Pedido, pedido_id)).status,
            cobranca and cobranca.status,
            (await sessao.get(Evento, evento_id)).disponiveis,
        )


def test_aprovado_confirma_e_mensagem_repetida_nao_muda_nada():
    async def cenario():
        evento = await novo_evento(5)
        pedido = await reservar(evento)
        await asyncio.gather(*(processar_pagamento(pedido) for _ in range(5)))
        await processar_pagamento(pedido)
        assert await situacao(evento, pedido) == ("confirmado", "aprovada", 4)

    executar(cenario)


def test_recusado_devolve_o_ingresso_uma_unica_vez(monkeypatch):
    monkeypatch.setattr(provedor, "RECUSA", 1)

    async def cenario():
        evento = await novo_evento(5)
        pedido = await reservar(evento)
        await asyncio.gather(*(processar_pagamento(pedido) for _ in range(5)))
        assert await situacao(evento, pedido) == ("recusado", "recusada", 5)

    executar(cenario)


def test_expirado_devolve_o_ingresso_e_nao_e_cobrado_depois():
    async def cenario():
        evento = await novo_evento(5)
        pedido = await reservar(evento)
        await vencer(pedido)
        await asyncio.gather(expirar(), expirar())
        await processar_pagamento(pedido)
        assert await situacao(evento, pedido) == ("expirado", None, 5)

    executar(cenario)


def test_expirar_durante_a_cobranca_gera_estorno(monkeypatch):
    async def cenario():
        evento = await novo_evento(5)
        pedido = await reservar(evento)

        async def cobrar_e_expirar(pedido_id):
            aprovado = await provedor.cobrar(pedido_id)
            await vencer(pedido_id)
            await expirar()
            return aprovado

        monkeypatch.setattr(pagamentos, "cobrar", cobrar_e_expirar)
        await processar_pagamento(pedido)
        assert await situacao(evento, pedido) == ("expirado", "aprovada", 5)
        async with criar_sessao() as sessao:
            await estornar_orfas(sessao)
        assert await situacao(evento, pedido) == ("expirado", "estornada", 5)

    executar(cenario)


def test_queda_depois_de_cobrar_nao_cobra_de_novo(monkeypatch):
    async def cenario():
        evento = await novo_evento(5)
        pedido = await reservar(evento)
        assert await provedor.cobrar(pedido)  # cobrou, e o worker caiu aqui
        monkeypatch.setattr(provedor, "RECUSA", 1)  # uma nova cobrança seria recusada
        await processar_pagamento(pedido)
        assert await situacao(evento, pedido) == ("confirmado", "aprovada", 4)

    executar(cenario)
