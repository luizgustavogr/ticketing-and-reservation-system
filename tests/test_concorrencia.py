import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.banco import criar_sessao, engine
from app.compras import ESTRATEGIAS, ChaveReutilizada, Esgotado, abrir_sessao, comprar
from app.modelos import Evento, Pedido
from tests.apoio import abrir_conexoes, executar, novo_evento

INGRESSOS = 10
COMPRADORES = 60


async def disputar(estrategia):
    try:
        await abrir_conexoes()
        async with criar_sessao() as sessao:
            evento = Evento(nome="Teste", capacidade=INGRESSOS, disponiveis=INGRESSOS)
            sessao.add(evento)
            await sessao.commit()

        async def tentar(i):
            async with abrir_sessao(estrategia) as sessao:
                try:
                    await ESTRATEGIAS[estrategia](sessao, evento.id, f"comprador-{i}", str(uuid4()))
                    return True
                except Esgotado:
                    return False

        confirmadas = sum(await asyncio.gather(*(tentar(i) for i in range(COMPRADORES))))
        async with criar_sessao() as sessao:
            final = await sessao.get(Evento, evento.id)
            pedidos = await sessao.scalar(
                select(func.count()).select_from(Pedido).where(Pedido.evento_id == evento.id)
            )
        return confirmadas, pedidos, final.disponiveis
    finally:
        await engine.dispose()


@pytest.mark.parametrize("nome", ["atomico", "trava", "otimista"])
def test_vende_exatamente_o_estoque(nome):
    assert asyncio.run(disputar(nome)) == (INGRESSOS, INGRESSOS, 0)


def test_versao_ingenua_vende_a_mais():
    """Garante que o teste acima é capaz de detectar o problema."""
    _, pedidos, _ = asyncio.run(disputar("ingenuo"))
    assert pedidos > INGRESSOS


async def tentar_compra(estrategia, evento_id, comprador, chave):
    async with abrir_sessao(estrategia) as sessao:
        pedido, novo = await comprar(estrategia, sessao, evento_id, comprador, chave)
        return pedido.id, novo


async def estoque(evento_id):
    async with criar_sessao() as sessao:
        return (await sessao.get(Evento, evento_id)).disponiveis


# Com 1 ingresso, a repetição encontra tudo esgotado. Com 5, encontra a chave ocupada.
@pytest.mark.parametrize("capacidade", [1, 5])
@pytest.mark.parametrize("estrategia", ["atomico", "trava", "otimista"])
def test_cliques_simultaneos_geram_um_pedido(estrategia, capacidade):
    async def cenario():
        evento_id, chave = await novo_evento(capacidade), str(uuid4())
        respostas = await asyncio.gather(
            *(tentar_compra(estrategia, evento_id, "ana", chave) for _ in range(20))
        )
        assert len({pedido_id for pedido_id, _ in respostas}) == 1
        assert sum(novo for _, novo in respostas) == 1
        assert await estoque(evento_id) == capacidade - 1

    executar(cenario)


def test_chave_de_outra_compra_e_recusada_sem_gastar_ingresso():
    async def cenario():
        evento_id, chave = await novo_evento(5), str(uuid4())
        await tentar_compra("atomico", evento_id, "ana", chave)
        with pytest.raises(ChaveReutilizada):
            await tentar_compra("atomico", evento_id, "bruno", chave)
        assert await estoque(evento_id) == 4

    executar(cenario)


def test_mesma_pessoa_compra_de_novo_com_outra_chave():
    async def cenario():
        evento_id = await novo_evento(5)
        for _ in range(2):
            assert (await tentar_compra("atomico", evento_id, "ana", str(uuid4())))[1]
        assert await estoque(evento_id) == 3

    executar(cenario)
