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
        evento_id = await sessao.scalar(
            update(Pedido)
            .where(Pedido.id == pedido_id, Pedido.status == Status.RESERVADO)
            .values(status=Status.CONFIRMADO if aprovado else Status.RECUSADO)
            .returning(Pedido.evento_id)
        )
        # evento_id vazio: expirou durante a cobrança. O estorno fica com as rotinas.
        if evento_id is not None and not aprovado:
            await devolver_ingressos(sessao, evento_id, 1)
        await sessao.commit()
    if evento_id is None:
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
    eventos = (
        await sessao.scalars(
            update(Pedido)
            .where(Pedido.id.in_(vencidas))
            .values(status=Status.EXPIRADO)
            .returning(Pedido.evento_id)
            .execution_options(synchronize_session=False)
        )
    ).all()
    for evento_id, quantidade in sorted(Counter(eventos).items()):
        await devolver_ingressos(sessao, evento_id, quantidade)
    await sessao.commit()
    return len(eventos)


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
