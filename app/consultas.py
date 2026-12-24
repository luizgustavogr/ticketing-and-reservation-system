"""Leituras usadas pelas telas. Os formatos estão em docs/api.md."""

from sqlalchemy import JSON, Integer, any_, func, literal, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modelos import Evento, Pedido, Status
from app.stock import AVAILABLE

NOMES = {
    Status.RESERVADO: "reservados",
    Status.CONFIRMADO: "confirmados",
    Status.RECUSADO: "recusados",
    Status.EXPIRADO: "expirados",
    Status.EM_ESPERA: "em_espera",
    Status.DESISTIU: "desistencias",
}
CONTAGENS = [
    func.count().filter(Pedido.status == status).label(nome) for status, nome in NOMES.items()
]


def _seats(status: Status):
    """Seats of an event in that situation. Always empty in general admission."""
    chosen = func.array_agg(Pedido.seat).filter(Pedido.status == status, Pedido.seat.is_not(None))
    return func.coalesce(chosen, literal([], ARRAY(Integer)))


def _entre(coluna, ids: list[int]):
    # Um único parâmetro, por maior que seja a lista.
    return coluna == any_(literal(ids, ARRAY(Integer)))


async def ver_eventos(sessao: AsyncSession, *filtros, limite: int = 1) -> list[dict]:
    na_espera = (
        select(func.count())
        .where(Pedido.evento_id == Evento.id, Pedido.status == Status.EM_ESPERA)
        .scalar_subquery()
    )
    linhas = await sessao.execute(
        select(
            Evento.id,
            Evento.nome,
            Evento.capacidade,
            AVAILABLE.label("disponiveis"),
            Evento.seated,
            na_espera.label("em_espera"),
        )
        .where(*filtros)
        .order_by(Evento.id.desc())
        .limit(limite)
    )
    return [dict(linha._mapping) for linha in linhas]


async def ver_resumos(sessao: AsyncSession, ids: list[int]) -> dict[int, dict]:
    # Tudo em um comando: em dois, uma compra feita entre eles apareceria nos
    # últimos pedidos sem ter saído do estoque.
    ultimo = aliased(Pedido)
    ultimos = (
        select(func.json_build_object("pedido_id", ultimo.id, "status", ultimo.status))
        .where(ultimo.evento_id == Evento.id)
        .order_by(ultimo.id.desc())
        .limit(10)
        .correlate(Evento)
        .scalar_subquery()
    )
    linhas = await sessao.execute(
        select(
            Evento.id.label("evento_id"),
            Evento.nome,
            Evento.capacidade,
            AVAILABLE.label("disponiveis"),
            Evento.seated,
            _seats(Status.CONFIRMADO).label("seats_paid"),
            _seats(Status.RESERVADO).label("seats_held"),
            *CONTAGENS,
            func.array(ultimos, type_=ARRAY(JSON)).label("ultimos"),
        )
        .outerjoin(Pedido, Pedido.evento_id == Evento.id)
        .where(_entre(Evento.id, ids))
        .group_by(Evento.id)
    )
    return {linha.evento_id: dict(linha._mapping) for linha in linhas}


async def ver_pedidos(sessao: AsyncSession, ids: list[int]) -> dict[int, dict]:
    eventos = select(Pedido.evento_id).where(
        _entre(Pedido.id, ids), Pedido.status == Status.EM_ESPERA
    )
    fila = (
        select(
            Pedido.id,
            func.row_number()
            .over(partition_by=Pedido.evento_id, order_by=Pedido.id)
            .label("posicao"),
        )
        .where(Pedido.status == Status.EM_ESPERA, Pedido.evento_id.in_(eventos))
        .subquery()
    )
    linhas = await sessao.execute(
        select(
            Pedido.id.label("pedido_id"),
            Pedido.evento_id,
            Pedido.status,
            Pedido.expira_em,
            Pedido.seat,
            fila.c.posicao,
        )
        .outerjoin(fila, fila.c.id == Pedido.id)
        .where(_entre(Pedido.id, ids))
    )
    return {linha.pedido_id: dict(linha._mapping) for linha in linhas}
