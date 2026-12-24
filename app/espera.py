"""Lista de espera.

Events with sections have one waitlist per section, and everything below applies to each
of them on its own.

A regra: se há alguém esperando, não existe ingresso livre. Um ingresso devolvido
vai direto para o primeiro da fila, sem passar pelo estoque.

Para isso valer, quem entra na fila e quem devolve ingresso não podem agir ao mesmo
tempo sobre o mesmo evento. Sem a trava, alguém entraria na fila no instante em que
o último ingresso volta ao estoque, e ficaria esperando com ingresso sobrando.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    Integer,
    Row,
    and_,
    cast,
    func,
    insert,
    literal,
    null,
    select,
    text,
    update,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.compras import PRAZO_DA_RESERVA, EventoNaoEncontrado, conferir_dono
from app.modelos import Evento, Pedido, Section, Status
from app.seats import SectionInvalid, SectionRequired, best_free
from app.stock import AVAILABLE

_PROMOTE = text(
    f"""
    UPDATE pedidos p
    SET status = '{Status.RESERVADO.value}', expira_em = :expires, seat = given.seat
    FROM unnest(CAST(:orders AS int[]), CAST(:seats AS int[])) AS given (id, seat)
    WHERE p.id = given.id
    """
)


class HaIngressos(Exception):
    """Não precisa esperar: é só comprar."""


class PedidoNaoEncontrado(Exception):
    pass


class ForaDaEspera(Exception):
    """O pedido já deixou a fila por outro motivo."""


async def entrar_na_espera(
    sessao: AsyncSession,
    evento_id: int,
    comprador: str,
    chave: str,
    section_id: int | None = None,
) -> tuple[Pedido, int | None]:
    """Usa a sessão direta. Devolve o pedido e, se ele for novo, a posição na fila.

    Quando os ingressos acabam, milhares de pessoas chegam aqui juntas. Por isso o
    caminho comum é um comando só, e as conferências ficam para quando ele não grava.
    """
    # FOR SHARE: muitas pessoas entram na fila ao mesmo tempo sem se bloquear, mas
    # nenhuma entra enquanto alguém devolve um ingresso deste evento.
    if section_id is None:
        sold_out = select(Evento.id, null().label("section_id")).where(
            Evento.id == evento_id, Evento.category.is_(None), AVAILABLE <= 0
        )
    else:
        sold_out = select(Section.event_id.label("id"), Section.id.label("section_id")).where(
            Section.id == section_id, Section.event_id == evento_id, Section.available <= 0
        )
    evento = sold_out.with_for_update(read=True).cte("evento")
    outro = aliased(Pedido)
    na_frente = (
        select(func.count())
        .where(
            outro.evento_id == evento_id,
            outro.section_id.is_not_distinct_from(section_id),
            outro.status == Status.EM_ESPERA,
        )
        .scalar_subquery()
    )
    try:
        linha = (
            await sessao.execute(
                insert(Pedido)
                .from_select(
                    ["evento_id", "section_id", "comprador", "chave_idempotencia", "status"],
                    select(
                        evento.c.id,
                        cast(evento.c.section_id, Integer),
                        literal(comprador),
                        literal(chave),
                        literal(Status.EM_ESPERA.value),
                    ),
                )
                .returning(Pedido, na_frente.label("na_frente"))
            )
        ).one_or_none()
    except IntegrityError:  # a chave já tem pedido
        await sessao.rollback()
        linha = None
    if linha is not None:
        return linha.Pedido, linha.na_frente + 1

    atual = (
        await sessao.execute(
            select(Evento.id, Evento.category, Section.id.label("section_id"), Pedido)
            .select_from(Evento)
            .outerjoin(Pedido, Pedido.chave_idempotencia == chave)
            .outerjoin(Section, and_(Section.id == section_id, Section.event_id == Evento.id))
            .where(Evento.id == evento_id)
        )
    ).one_or_none()
    if atual is None:
        raise EventoNaoEncontrado
    if atual.Pedido is not None:
        return conferir_dono(atual.Pedido, evento_id, comprador, section_id), None
    if section_id is None and atual.category:
        raise SectionRequired
    if atual.section_id != section_id:
        raise SectionInvalid
    raise HaIngressos


async def _lock_stock(sessao: AsyncSession, evento_id: int, section_id: int | None) -> Row:
    if section_id is None:
        query = select(Evento.seated, Evento.capacidade.label("capacity")).where(
            Evento.id == evento_id
        )
    else:
        query = select(Section.per_row.is_not(None).label("seated"), Section.capacity).where(
            Section.id == section_id
        )
    return (await sessao.execute(query.with_for_update(key_share=True))).one()


async def devolver_ingressos(
    sessao: AsyncSession, evento_id: int, quantidade: int, section_id: int | None = None
) -> None:
    """Passa os ingressos para a fila, e só o que sobrar volta ao estoque.

    Não faz commit: precisa valer junto com a mudança do pedido que devolveu.
    """
    stock = await _lock_stock(sessao, evento_id, section_id)
    if stock.capacity is None:  # no limit: nobody waits, and there is no stock to refill
        return
    proximos = (
        await sessao.scalars(
            select(Pedido.id)
            .where(
                Pedido.evento_id == evento_id,
                Pedido.section_id.is_not_distinct_from(section_id),
                Pedido.status == Status.EM_ESPERA,
            )
            .order_by(Pedido.id)
            .limit(quantidade)
        )
    ).all()
    if proximos:
        # publicado_em continua vazio, então as rotinas enviam o pedido ao pagamento
        # do mesmo jeito que uma compra comum.
        seats = [None] * len(proximos)
        if stock.seated:  # the first in line gets the one closest to the stage
            seats = await best_free(sessao, evento_id, section_id, stock.capacity, len(proximos))
        await sessao.execute(
            _PROMOTE,
            {
                "expires": datetime.now(UTC) + PRAZO_DA_RESERVA,
                "orders": list(proximos),
                "seats": list(seats),
            },
        )
    if sobra := quantidade - len(proximos):
        if section_id is None:
            refill = update(Evento).where(Evento.id == evento_id)
            refill = refill.values(disponiveis=Evento.disponiveis + sobra)
        else:
            refill = update(Section).where(Section.id == section_id)
            refill = refill.values(available=Section.available + sobra)
        await sessao.execute(refill)


async def desistir(sessao: AsyncSession, pedido_id: int, chave: str) -> None:
    """A chave prova que o pedido é de quem está pedindo. Repetir não tem efeito."""
    place = (
        await sessao.execute(
            select(Pedido.evento_id, Pedido.section_id).where(
                Pedido.id == pedido_id, Pedido.chave_idempotencia == chave
            )
        )
    ).one_or_none()
    if place is None:
        raise PedidoNaoEncontrado
    # Mesma trava da devolução: não dá para sair da fila e ganhar o ingresso juntos.
    await _lock_stock(sessao, place.evento_id, place.section_id)
    status = await sessao.scalar(select(Pedido.status).where(Pedido.id == pedido_id))
    if status == Status.DESISTIU:
        return
    if status != Status.EM_ESPERA:
        raise ForaDaEspera
    await sessao.execute(
        update(Pedido).where(Pedido.id == pedido_id).values(status=Status.DESISTIU)
    )
    await sessao.commit()
