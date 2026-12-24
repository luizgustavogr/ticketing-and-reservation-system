"""O que acontece com a reserva depois da venda.

Toda mudança de situação exige "status = reservado". Se o worker e a expiração
disputarem o mesmo pedido, só um consegue, e o ingresso volta no máximo uma vez.
"""

from collections import Counter

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.banco import criar_sessao
from app.espera import devolver_ingressos
from app.modelos import Cobranca, Pedido, Status
from app.provedor import cobrar


async def processar_pagamento(pedido_id: int) -> str:
    """Returns what happened, for the metrics."""
    async with criar_sessao() as sessao:
        status = await sessao.scalar(select(Pedido.status).where(Pedido.id == pedido_id))
    if status != Status.RESERVADO:
        return "ignored"  # mensagem repetida, ou a reserva já expirou

    # Sem sessão aberta: a cobrança é lenta e prenderia uma conexão do banco.
    aprovado = await cobrar(pedido_id)

    async with criar_sessao() as sessao:
        changed = await sessao.execute(
            update(Pedido)
            .where(Pedido.id == pedido_id, Pedido.status == Status.RESERVADO)
            .values(status=Status.CONFIRMADO if aprovado else Status.RECUSADO)
            .returning(Pedido.evento_id, Pedido.section_id)
        )
        place = changed.one_or_none()
        # place vazio: expirou durante a cobrança. O estorno fica com as rotinas.
        if place is not None and not aprovado:
            await devolver_ingressos(sessao, place.evento_id, 1, place.section_id)
        await sessao.commit()
    if place is None:
        return "expired"
    return "approved" if aprovado else "declined"


async def expirar_reservas(sessao: AsyncSession, limite: int = 500) -> int:
    vencidas = (
        select(Pedido.id)
        .where(Pedido.status == Status.RESERVADO, Pedido.expira_em < func.now())
        .order_by(Pedido.expira_em)
        .limit(limite)
        .with_for_update(skip_locked=True)
    )
    places = (
        await sessao.execute(
            update(Pedido)
            .where(Pedido.id.in_(vencidas))
            .values(status=Status.EXPIRADO)
            .returning(Pedido.evento_id, Pedido.section_id)
            .execution_options(synchronize_session=False)
        )
    ).all()
    # Always in the same order, so that two of these never block each other forever.
    returned = Counter((place.evento_id, place.section_id) for place in places)
    for evento_id, section_id in sorted(returned, key=lambda p: (p[0], p[1] or 0)):
        quantidade = returned[evento_id, section_id]
        await devolver_ingressos(sessao, evento_id, quantidade, section_id)
    await sessao.commit()
    return len(places)


async def estornar_orfas(sessao: AsyncSession) -> int:
    """Estorna quem pagou, mas perdeu a reserva porque o prazo acabou antes."""
    expirados = select(Pedido.id).where(Pedido.status == Status.EXPIRADO)
    resultado = await sessao.execute(
        update(Cobranca)
        .where(Cobranca.status == "aprovada", Cobranca.pedido_id.in_(expirados))
        .values(status="estornada")
        .execution_options(synchronize_session=False)
    )
    await sessao.commit()
    return resultado.rowcount
