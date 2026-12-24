"""Leituras usadas pelas telas. Os formatos estão em docs/api.md."""

from sqlalchemy import JSON, Integer, and_, any_, func, literal, literal_column, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.modelos import HOLDS_TICKET, Evento, Pedido, Section, Status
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


_HOLDS = ", ".join(f"'{status.value}'" for status in HOLDS_TICKET)
# The sections of an event, for any query that reads from eventos.
SECTIONS = literal_column(
    f"""
    (SELECT coalesce(json_agg(json_build_object(
        'id', s.id, 'code', s.code, 'name', s.name, 'price_cents', s.price_cents,
        'capacity', s.capacity, 'available', s.available, 'per_row', s.per_row,
        'taken', coalesce(o.taken, 0), 'waiting', coalesce(o.waiting, 0)
      ) ORDER BY s.id), '[]')
    FROM sections s
    LEFT JOIN (
      SELECT section_id,
        count(*) FILTER (WHERE status IN ({_HOLDS})) AS taken,
        count(*) FILTER (WHERE status = '{Status.EM_ESPERA.value}') AS waiting
      FROM pedidos WHERE evento_id = eventos.id GROUP BY section_id
    ) o ON o.section_id = s.id
    WHERE s.event_id = eventos.id)
    """,
    JSON,
).label("sections")


def _seats(status: Status):
    """Seats in that situation. Those of sections come from ver_sections instead."""
    chosen = func.array_agg(Pedido.seat).filter(
        Pedido.status == status, Pedido.seat.is_not(None), Pedido.section_id.is_(None)
    )
    return func.coalesce(chosen, literal([], ARRAY(Integer)))


def _entre(coluna, ids: list[int]):
    # Um único parâmetro, por maior que seja a lista.
    return coluna == any_(literal(ids, ARRAY(Integer)))


async def ver_eventos(
    sessao: AsyncSession, *filtros, limite: int = 1, sections: bool = False
) -> list[dict]:
    price_from = (
        select(func.min(Section.price_cents)).where(Section.event_id == Evento.id).scalar_subquery()
    )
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
            Evento.category,
            price_from.label("price_from"),
            na_espera.label("em_espera"),
            *([SECTIONS] if sections else []),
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
            Evento.category,
            SECTIONS,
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


async def ver_sections(sessao: AsyncSession, ids: list[int]) -> dict[int, dict]:
    """The summary of the event plus the taken seats of one section.

    Together, so that a screen needs a single connection. The seats of a whole stadium
    would be too much to send every second to everyone.
    """
    linhas = (
        await sessao.execute(
            select(
                Section.id,
                Section.event_id,
                func.array_remove(func.array_agg(Pedido.seat), None).label("seats_taken"),
            )
            .outerjoin(
                Pedido,
                and_(
                    Pedido.evento_id == Section.event_id,
                    Pedido.section_id == Section.id,
                    Pedido.status.in_(HOLDS_TICKET),
                ),
            )
            .where(_entre(Section.id, ids))
            .group_by(Section.id)
        )
    ).all()
    events = await ver_resumos(sessao, list({linha.event_id for linha in linhas}))
    return {
        linha.id: {
            **events[linha.event_id],
            "section_id": linha.id,
            "seats_taken": sorted(linha.seats_taken),
        }
        for linha in linhas
    }


async def ver_pedidos(sessao: AsyncSession, ids: list[int]) -> dict[int, dict]:
    eventos = select(Pedido.evento_id).where(
        _entre(Pedido.id, ids), Pedido.status == Status.EM_ESPERA
    )
    fila = (
        select(
            Pedido.id,
            func.row_number()
            .over(partition_by=(Pedido.evento_id, Pedido.section_id), order_by=Pedido.id)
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
            Pedido.section_id,
            Pedido.seat,
            fila.c.posicao,
        )
        .outerjoin(fila, fila.c.id == Pedido.id)
        .where(_entre(Pedido.id, ids))
    )
    return {linha.pedido_id: dict(linha._mapping) for linha in linhas}
