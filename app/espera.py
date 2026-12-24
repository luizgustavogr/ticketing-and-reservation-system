"""Lista de espera.

A regra: se há alguém esperando, não existe ingresso livre. Um ingresso devolvido
vai direto para o primeiro da fila, sem passar pelo estoque.

Para isso valer, quem entra na fila e quem devolve ingresso não podem agir ao mesmo
tempo sobre o mesmo evento. Sem a trava, alguém entraria na fila no instante em que
o último ingresso volta ao estoque, e ficaria esperando com ingresso sobrando.
"""

from datetime import UTC, datetime

from sqlalchemy import Row, func, insert, literal, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.compras import PRAZO_DA_RESERVA, EventoNaoEncontrado, conferir_dono
from app.modelos import Evento, Pedido, Status
from app.seats import best_free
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
    sessao: AsyncSession, evento_id: int, comprador: str, chave: str
) -> tuple[Pedido, int | None]:
    """Usa a sessão direta. Devolve o pedido e, se ele for novo, a posição na fila.

    Quando os ingressos acabam, milhares de pessoas chegam aqui juntas. Por isso o
    caminho comum é um comando só, e as conferências ficam para quando ele não grava.
    """
    # FOR SHARE: muitas pessoas entram na fila ao mesmo tempo sem se bloquear, mas
    # nenhuma entra enquanto alguém devolve um ingresso deste evento.
    evento = (
        select(Evento.id)
        .where(Evento.id == evento_id, AVAILABLE <= 0)
        .with_for_update(read=True)
        .cte("evento")
    )
    outro = aliased(Pedido)
    na_frente = (
        select(func.count())
        .where(outro.evento_id == evento_id, outro.status == Status.EM_ESPERA)
        .scalar_subquery()
    )
    try:
        linha = (
            await sessao.execute(
                insert(Pedido)
                .from_select(
                    ["evento_id", "comprador", "chave_idempotencia", "status"],
                    select(
                        evento.c.id,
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
            select(Evento.id, Pedido)
            .outerjoin(Pedido, Pedido.chave_idempotencia == chave)
            .where(Evento.id == evento_id)
        )
    ).one_or_none()
    if atual is None:
        raise EventoNaoEncontrado
    if atual.Pedido is None:
        raise HaIngressos
    return conferir_dono(atual.Pedido, evento_id, comprador), None


async def _travar_evento(sessao: AsyncSession, evento_id: int) -> Row:
    linha = await sessao.execute(
        select(Evento.seated, Evento.capacidade)
        .where(Evento.id == evento_id)
        .with_for_update(key_share=True)
    )
    return linha.one()


async def devolver_ingressos(sessao: AsyncSession, evento_id: int, quantidade: int) -> None:
    """Passa os ingressos para a fila, e só o que sobrar volta ao estoque.

    Não faz commit: precisa valer junto com a mudança do pedido que devolveu.
    """
    evento = await _travar_evento(sessao, evento_id)
    proximos = (
        await sessao.scalars(
            select(Pedido.id)
            .where(Pedido.evento_id == evento_id, Pedido.status == Status.EM_ESPERA)
            .order_by(Pedido.id)
            .limit(quantidade)
        )
    ).all()
    if proximos:
        # publicado_em continua vazio, então as rotinas enviam o pedido ao pagamento
        # do mesmo jeito que uma compra comum.
        seats = [None] * len(proximos)
        if evento.seated:  # the first in line gets the one closest to the stage
            seats = await best_free(sessao, evento_id, evento.capacidade, len(proximos))
        await sessao.execute(
            _PROMOTE,
            {
                "expires": datetime.now(UTC) + PRAZO_DA_RESERVA,
                "orders": list(proximos),
                "seats": list(seats),
            },
        )
    if sobra := quantidade - len(proximos):
        await sessao.execute(
            update(Evento)
            .where(Evento.id == evento_id)
            .values(disponiveis=Evento.disponiveis + sobra)
        )


async def desistir(sessao: AsyncSession, pedido_id: int, chave: str) -> None:
    """A chave prova que o pedido é de quem está pedindo. Repetir não tem efeito."""
    evento_id = await sessao.scalar(
        select(Pedido.evento_id).where(Pedido.id == pedido_id, Pedido.chave_idempotencia == chave)
    )
    if evento_id is None:
        raise PedidoNaoEncontrado
    # Mesma trava da devolução: não dá para sair da fila e ganhar o ingresso juntos.
    await _travar_evento(sessao, evento_id)
    status = await sessao.scalar(select(Pedido.status).where(Pedido.id == pedido_id))
    if status == Status.DESISTIU:
        return
    if status != Status.EM_ESPERA:
        raise ForaDaEspera
    await sessao.execute(
        update(Pedido).where(Pedido.id == pedido_id).values(status=Status.DESISTIU)
    )
    await sessao.commit()
