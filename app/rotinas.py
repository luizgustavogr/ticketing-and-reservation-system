"""Tarefas repetidas: publicar pedidos, expirar reservas e estornar cobranças."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

import aio_pika
from sqlalchemy import func, select, update

from app.banco import criar_sessao
from app.consultas import ver_eventos, ver_resumos
from app.fila import PAGAMENTOS, RABBITMQ_URL, declarar_filas, publicar
from app.metrics import NEWEST_EVENT, serve_metrics
from app.modelos import Pedido, Status
from app.pagamentos import estornar_orfas, expirar_reservas

log = logging.getLogger("rotinas")


async def publicar_pendentes(canal: aio_pika.abc.AbstractChannel, limite: int = 200) -> int:
    async with criar_sessao() as sessao:
        ids = (
            await sessao.scalars(
                select(Pedido.id)
                .where(Pedido.publicado_em.is_(None), Pedido.status == Status.RESERVADO)
                .order_by(Pedido.id)
                .limit(limite)
                .with_for_update(skip_locked=True)
            )
        ).all()
        if ids:
            await asyncio.gather(*(publicar(canal, PAGAMENTOS, str(i).encode()) for i in ids))
            # Se cair antes deste commit, os pedidos serão publicados de novo. O
            # worker ignora repetidos; já uma mensagem perdida não teria conserto.
            await sessao.execute(
                update(Pedido).where(Pedido.id.in_(ids)).values(publicado_em=func.now())
            )
            await sessao.commit()
        return len(ids)


async def measure_newest_event() -> int:
    async with criar_sessao() as sessao:
        for evento in await ver_eventos(sessao):
            resumo = (await ver_resumos(sessao, [evento["id"]]))[evento["id"]]
            NEWEST_EVENT.labels("available").set(resumo["disponiveis"])
            NEWEST_EVENT.labels("reserved").set(resumo["reservados"])
            NEWEST_EVENT.labels("confirmed").set(resumo["confirmados"])
            NEWEST_EVENT.labels("waiting").set(resumo["em_espera"])
    return 0  # nothing left to do: wait for the next interval


async def repetir(nome: str, intervalo: float, tarefa: Callable[[], Awaitable[int]]) -> None:
    """Uma falha não pode parar a rotina nem atrapalhar as outras."""
    while True:
        try:
            quantidade = await tarefa()
            if quantidade:
                log.info("%s: %d", nome, quantidade)
        except Exception as erro:
            log.warning("%s falhou: %r", nome, erro)
            quantidade = 0
        if not quantidade:
            await asyncio.sleep(intervalo)


async def principal() -> None:
    conexao = await aio_pika.connect_robust(RABBITMQ_URL)
    async with conexao:
        canal = await conexao.channel()
        await declarar_filas(canal)

        async def expirar() -> int:
            async with criar_sessao() as sessao:
                return await expirar_reservas(sessao)

        async def estornar() -> int:
            async with criar_sessao() as sessao:
                return await estornar_orfas(sessao)

        await asyncio.gather(
            repetir("publicados", 0.2, lambda: publicar_pendentes(canal)),
            repetir("expirados", 1, expirar),
            repetir("estornados", 1, estornar),
            repetir("metrics", 2, measure_newest_event),
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    serve_metrics()
    asyncio.run(principal())
