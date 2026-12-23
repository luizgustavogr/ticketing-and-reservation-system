"""Provedor de pagamento simulado: demora, recusa e às vezes falha."""

import asyncio
import os
import random

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.banco import criar_sessao
from app.modelos import Cobranca

RECUSA = float(os.environ.get("PAGAMENTO_RECUSA", "0.1"))
FALHA = float(os.environ.get("PAGAMENTO_FALHA", "0.1"))


class FalhaTemporaria(Exception):
    pass


async def cobrar(pedido_id: int) -> bool:
    """Cobra uma única vez por pedido, como fazem os provedores reais.

    Se o worker cair depois de cobrar, a nova tentativa recebe o mesmo resultado
    em vez de cobrar de novo.
    """
    await asyncio.sleep(random.uniform(0.1, 0.5))
    if random.random() < FALHA:
        raise FalhaTemporaria("provedor fora do ar")
    status = "recusada" if random.random() < RECUSA else "aprovada"
    async with criar_sessao() as sessao:
        await sessao.execute(
            insert(Cobranca)
            .values(pedido_id=pedido_id, status=status)
            .on_conflict_do_nothing(index_elements=["pedido_id"])
        )
        await sessao.commit()
        registrada = await sessao.scalar(
            select(Cobranca.status).where(Cobranca.pedido_id == pedido_id)
        )
    return registrada == "aprovada"
