import asyncio
from uuid import uuid4

import pytest

from app.ao_vivo import Transmissor
from app.banco import criar_sessao, criar_sessao_direta
from app.compras import Esgotado, abrir_sessao, comprar
from app.consultas import ver_pedidos, ver_resumos
from app.espera import (
    ForaDaEspera,
    HaIngressos,
    PedidoNaoEncontrado,
    desistir,
    devolver_ingressos,
    entrar_na_espera,
)
from app.modelos import Evento
from tests.apoio import executar, novo_evento


async def reservar(evento_id, chave=None):
    async with abrir_sessao("atomico") as sessao:
        return (await comprar("atomico", sessao, evento_id, "ana", chave or str(uuid4())))[0].id


async def esperar(evento_id, chave=None):
    async with criar_sessao_direta() as sessao:
        pedido, posicao = await entrar_na_espera(sessao, evento_id, "ana", chave or str(uuid4()))
        return pedido.id, posicao is not None


async def devolver(evento_id, quantidade=1):
    async with criar_sessao() as sessao:
        await devolver_ingressos(sessao, evento_id, quantidade)
        await sessao.commit()


async def sair(pedido_id, chave):
    async with criar_sessao() as sessao:
        await desistir(sessao, pedido_id, chave)


async def ver(*ids):
    async with criar_sessao() as sessao:
        pedidos = await ver_pedidos(sessao, list(ids))
    return [(pedidos[i]["status"], pedidos[i]["posicao"]) for i in ids]


async def livres(evento_id):
    async with criar_sessao() as sessao:
        return (await sessao.get(Evento, evento_id)).disponiveis


def test_ingresso_devolvido_vai_para_o_primeiro_da_fila():
    async def cenario():
        evento = await novo_evento(1)
        await reservar(evento)
        a, b, c = [(await esperar(evento))[0] for _ in range(3)]
        assert await ver(a, b, c) == [("em_espera", 1), ("em_espera", 2), ("em_espera", 3)]
        await devolver(evento)
        assert await ver(a, b, c) == [("reservado", None), ("em_espera", 1), ("em_espera", 2)]
        # Quem chega agora não passa na frente de quem espera.
        assert await livres(evento) == 0
        with pytest.raises(Esgotado):
            await reservar(evento)
        # Mais devoluções que pessoas: o resto volta ao estoque.
        await devolver(evento, 5)
        assert await ver(b, c) == [("reservado", None)] * 2
        assert await livres(evento) == 3

    executar(cenario)


def test_nao_entra_na_fila_se_ha_ingresso():
    async def cenario():
        evento = await novo_evento(1)
        with pytest.raises(HaIngressos):
            await esperar(evento)

    executar(cenario)


def test_cliques_simultaneos_ocupam_um_lugar_na_fila():
    async def cenario():
        evento, chave = await novo_evento(1), str(uuid4())
        await reservar(evento)
        respostas = await asyncio.gather(*(esperar(evento, chave) for _ in range(20)))
        assert len({i for i, _ in respostas}) == 1
        assert sum(novo for _, novo in respostas) == 1

    executar(cenario)


def test_desistir_exige_a_chave_e_pode_ser_repetido():
    async def cenario():
        evento, chave = await novo_evento(1), str(uuid4())
        chave_do_dono = str(uuid4())
        dono = await reservar(evento, chave_do_dono)
        a, _ = await esperar(evento, chave)
        b, _ = await esperar(evento)
        with pytest.raises(PedidoNaoEncontrado):
            await sair(a, "chave de outra pessoa")
        await sair(a, chave)
        await sair(a, chave)
        assert await ver(a, b) == [("desistiu", None), ("em_espera", 1)]
        with pytest.raises(ForaDaEspera):
            await sair(dono, chave_do_dono)

    executar(cenario)


async def durante_uma_devolucao(evento_id, acao):
    """Executa a ação enquanto uma devolução está pela metade, sem commit."""
    async with criar_sessao() as sessao:
        await devolver_ingressos(sessao, evento_id, 1)
        tarefa = asyncio.create_task(acao)
        await asyncio.wait([tarefa], timeout=0.5)
        assert not tarefa.done(), "não esperou a devolução terminar"
        await sessao.commit()
    return await tarefa


def test_quem_entra_durante_uma_devolucao_descobre_que_ha_ingresso():
    async def cenario():
        evento = await novo_evento(1)
        await reservar(evento)
        with pytest.raises(HaIngressos):
            await durante_uma_devolucao(evento, esperar(evento))

    executar(cenario)


def test_quem_desiste_durante_uma_devolucao_nao_perde_o_ingresso_ganho():
    async def cenario():
        evento, chave = await novo_evento(1), str(uuid4())
        await reservar(evento)
        a, _ = await esperar(evento, chave)
        with pytest.raises(ForaDaEspera):
            await durante_uma_devolucao(evento, sair(a, chave))
        assert await ver(a) == [("reservado", None)]

    executar(cenario)


def test_ninguem_espera_com_ingresso_livre_mesmo_com_tudo_ao_mesmo_tempo():
    async def cenario():
        for _ in range(3):
            evento = await novo_evento(10)
            for _ in range(10):
                await reservar(evento)

            async def entrar(evento=evento):
                chave = str(uuid4())
                try:
                    return (await esperar(evento, chave))[0], chave
                except HaIngressos:
                    return None

            entradas = await asyncio.gather(*(entrar() for _ in range(6)))
            saindo = [e for e in entradas if e][:3]

            async def tentar_sair(pedido, chave):
                try:
                    await sair(pedido, chave)
                except ForaDaEspera:
                    pass  # ganhou o ingresso antes

            await asyncio.gather(
                *(entrar() for _ in range(12)),
                *(devolver(evento) for _ in range(10)),
                *(tentar_sair(*e) for e in saindo),
            )
            async with criar_sessao() as sessao:
                r = (await ver_resumos(sessao, [evento]))[evento]
            assert not (r["em_espera"] and r["disponiveis"]), r
            # 10 reservas iniciais foram devolvidas 10 vezes, sem mudar de situação.
            assert r["reservados"] + r["disponiveis"] == 20, r

    executar(cenario)


def test_ao_vivo_envia_o_estado_as_mudancas_e_esquece_a_tela_fechada(monkeypatch):
    monkeypatch.setattr("app.ao_vivo.INTERVALO", 0.05)

    async def cenario():
        evento = await novo_evento(2)
        transmissor = Transmissor("resumo", ver_resumos)
        rodando = asyncio.create_task(transmissor.rodar())
        tela = transmissor.ouvir(evento, (await transmissor.ler([evento]))[evento])
        assert '"disponiveis": 2' in await anext(tela)
        pedido = await reservar(evento)
        mensagem = await asyncio.wait_for(anext(tela), 5)
        assert mensagem.startswith("event: resumo\n") and '"disponiveis": 1' in mensagem
        assert f'"pedido_id": {pedido}' in mensagem
        await tela.aclose()
        assert transmissor.total == 0
        rodando.cancel()

    executar(cenario)
