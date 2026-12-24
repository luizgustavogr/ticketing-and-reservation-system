"""Regra de compra. É aqui que a disputa pelos ingressos acontece.

As cinco versões fazem a mesma coisa de formas diferentes. A variável de
ambiente ESTRATEGIA escolhe qual a API usa, para podermos compará-las.

The default is none of these: it writes purchases in groups (app/batching.py).
"""

import asyncio
import os
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import DateTime, insert, literal, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.banco import criar_sessao, criar_sessao_direta
from app.modelos import Evento, Pedido, Status
from app.seats import SeatRequired, SectionRequired
from app.stock import AVAILABLE, take_from_shard

MAX_TENTATIVAS = 20
PRAZO_DA_RESERVA = timedelta(seconds=int(os.environ.get("RESERVA_SEGUNDOS", "120")))


class EventoNaoEncontrado(Exception):
    pass


class Esgotado(Exception):
    pass


class ChaveReutilizada(Exception):
    """A mesma chave chegou com outro evento, outro comprador ou outro lugar."""


def conferir_dono(
    pedido: Pedido, evento_id: int, comprador: str, section_id: int | None = None
) -> Pedido:
    if (pedido.evento_id, pedido.section_id, pedido.comprador) != (
        evento_id,
        section_id,
        comprador,
    ):
        raise ChaveReutilizada
    return pedido


class MuitaDisputa(Exception):
    """A versão otimista desistiu depois de MAX_TENTATIVAS conflitos."""


async def _registrar_pedido(
    sessao: AsyncSession, evento_id: int, comprador: str, chave: str
) -> Pedido:
    # O commit grava a baixa no estoque e o pedido juntos: ou os dois, ou nenhum.
    # O envio ao RabbitMQ não acontece aqui: o pedido fica com publicado_em vazio e
    # as rotinas o publicam. Assim, a venda funciona mesmo com a fila fora do ar.
    pedido = Pedido(
        evento_id=evento_id,
        comprador=comprador,
        chave_idempotencia=chave,
        expira_em=datetime.now(UTC) + PRAZO_DA_RESERVA,
    )
    sessao.add(pedido)
    await sessao.commit()
    return pedido


async def comprar_ingenuo(
    sessao: AsyncSession, evento_id: int, comprador: str, chave: str
) -> Pedido:
    """INCORRETA DE PROPÓSITO: vende a mais quando há compras simultâneas."""
    evento = await sessao.get(Evento, evento_id)
    if evento is None:
        raise EventoNaoEncontrado
    if evento.disponiveis <= 0:
        raise Esgotado
    # Grava o valor calculado no Python: "disponiveis = 499". Quem leu o mesmo
    # 500 grava o mesmo 499, e uma das baixas se perde.
    evento.disponiveis = evento.disponiveis - 1
    return await _registrar_pedido(sessao, evento_id, comprador, chave)


async def comprar_atomico(
    sessao: AsyncSession, evento_id: int, comprador: str, chave: str
) -> Pedido:
    """Baixa o estoque e grava o pedido em um único comando.

    Todos os compradores disputam a mesma linha do evento. Em comandos separados,
    ela ficaria travada durante as idas e vindas entre a API e o banco. Assim, a
    trava dura só a execução do comando. Se a chave já existir, nada é gravado.
    """
    baixa = (
        update(Evento)
        .where(Evento.id == evento_id, Evento.disponiveis > 0)
        .values(disponiveis=Evento.disponiveis - 1)
        .returning(Evento.id)
        .cte("baixa")
    )
    pedido = await sessao.scalar(
        insert(Pedido)
        .from_select(
            ["evento_id", "comprador", "chave_idempotencia", "status", "expira_em"],
            select(
                baixa.c.id,
                literal(comprador),
                literal(chave),
                literal(Status.RESERVADO.value),
                literal(datetime.now(UTC) + PRAZO_DA_RESERVA, DateTime(timezone=True)),
            ),
        )
        .returning(Pedido)
    )
    if pedido is None:
        raise Esgotado
    await sessao.commit()
    return pedido


async def comprar_com_trava(
    sessao: AsyncSession, evento_id: int, comprador: str, chave: str
) -> Pedido:
    """Pessimista: tranca a linha ao ler, e os outros esperam até o commit."""
    evento = await sessao.get(Evento, evento_id, with_for_update=True)
    if evento is None:
        raise EventoNaoEncontrado
    if evento.disponiveis <= 0:
        raise Esgotado
    evento.disponiveis = evento.disponiveis - 1
    return await _registrar_pedido(sessao, evento_id, comprador, chave)


async def comprar_otimista(
    sessao: AsyncSession, evento_id: int, comprador: str, chave: str
) -> Pedido:
    """Lê sem trancar e só grava se a versão ainda for a mesma."""
    for _ in range(MAX_TENTATIVAS):
        linha = (
            await sessao.execute(
                select(Evento.disponiveis, Evento.versao).where(Evento.id == evento_id)
            )
        ).one_or_none()
        if linha is None:
            raise EventoNaoEncontrado
        if linha.disponiveis <= 0:
            raise Esgotado
        resultado = await sessao.execute(
            update(Evento)
            .where(Evento.id == evento_id, Evento.versao == linha.versao)
            .values(disponiveis=linha.disponiveis - 1, versao=linha.versao + 1)
        )
        if resultado.rowcount == 1:
            return await _registrar_pedido(sessao, evento_id, comprador, chave)
        # Alguém comprou entre a leitura e a gravação. Desfaz, espera um tempo
        # aleatório (para não colidirem todos de novo) e recomeça.
        await sessao.rollback()
        await asyncio.sleep(random.uniform(0, 0.02))
    raise MuitaDisputa


async def buy_sharded(sessao: AsyncSession, evento_id: int, comprador: str, chave: str) -> Pedido:
    """Like the atomic version, but each purchase locks only one shard of the stock."""
    expira_em = datetime.now(UTC) + PRAZO_DA_RESERVA
    pedido = await take_from_shard(sessao, evento_id, comprador, chave, expira_em)
    # With the shards empty, only returned tickets are left, and those are in the event row.
    return pedido or await comprar_atomico(sessao, evento_id, comprador, chave)


ESTRATEGIAS = {
    "ingenuo": comprar_ingenuo,
    "atomico": comprar_atomico,
    "trava": comprar_com_trava,
    "otimista": comprar_otimista,
    "sharded": buy_sharded,
}


def abrir_sessao(estrategia: str) -> AsyncSession:
    """A atômica e a dividida são um comando só e dispensam transação."""
    return criar_sessao_direta() if estrategia in ("atomico", "sharded") else criar_sessao()


async def comprar(
    estrategia: str, sessao: AsyncSession, evento_id: int, comprador: str, chave: str
) -> tuple[Pedido, bool]:
    """Compra uma única vez por chave. Devolve o pedido e se ele é novo."""
    # Atalho: estoque e chave em uma só consulta, sem trava. Precisam vir juntos,
    # porque assim são do mesmo instante: se o estoque lido é zero, os pedidos que
    # o esgotaram também estão visíveis, e "sem pedido" quer dizer mesmo esgotado.
    linha = (
        await sessao.execute(
            select(AVAILABLE.label("disponiveis"), Evento.seated, Evento.category, Pedido)
            .outerjoin(Pedido, Pedido.chave_idempotencia == chave)
            .where(Evento.id == evento_id)
        )
    ).one_or_none()
    if linha is None:
        raise EventoNaoEncontrado
    if linha.Pedido is not None:
        return conferir_dono(linha.Pedido, evento_id, comprador), False
    if linha.category:  # and so are sections
        raise SectionRequired
    if linha.seated:  # seats are only sold in groups, whatever the strategy
        raise SeatRequired
    if linha.disponiveis <= 0:
        raise Esgotado

    try:
        return await ESTRATEGIAS[estrategia](sessao, evento_id, comprador, chave), True
    except (IntegrityError, Esgotado):
        # Algo mudou depois do atalho. Pode ter sido outro clique com a mesma
        # chave, então procura o pedido dele. O rollback devolve o ingresso.
        await sessao.rollback()
        pedido = await sessao.scalar(select(Pedido).where(Pedido.chave_idempotencia == chave))
        if pedido is None:
            raise
        return conferir_dono(pedido, evento_id, comprador), False
