"""Consome a fila de pagamentos. Pode rodar em várias cópias."""

import asyncio
import logging

import aio_pika

from app.fila import ESPERA, MORTAS, RABBITMQ_URL, declarar_filas, publicar
from app.metrics import PAYMENTS, serve_metrics
from app.pagamentos import processar_pagamento

MAX_TENTATIVAS = 5
SIMULTANEOS = 20

log = logging.getLogger("worker")


async def principal() -> None:
    conexao = await aio_pika.connect_robust(RABBITMQ_URL)
    async with conexao:
        canal = await conexao.channel()
        # Recebe no máximo 20 mensagens sem confirmação. O resto espera na fila
        # e fica disponível para outros workers.
        await canal.set_qos(prefetch_count=SIMULTANEOS)
        fila = await declarar_filas(canal)

        async def tratar(mensagem: aio_pika.abc.AbstractIncomingMessage) -> None:
            # A mensagem só é confirmada no fim do bloco. Se o worker cair antes,
            # o RabbitMQ a entrega para outro.
            async with mensagem.process(requeue=True):
                try:
                    result = await processar_pagamento(int(mensagem.body))
                    PAYMENTS.labels(result).inc()
                except Exception as erro:
                    PAYMENTS.labels("failed").inc()
                    tentativas = int(mensagem.headers.get("tentativas", 0)) + 1
                    destino = MORTAS if tentativas >= MAX_TENTATIVAS else ESPERA
                    log.warning(
                        "pedido=%r tentativa=%d destino=%s erro=%r",
                        mensagem.body,
                        tentativas,
                        destino,
                        erro,
                    )
                    await publicar(canal, destino, mensagem.body, tentativas)

        await fila.consume(tratar)
        log.info("aguardando pagamentos")
        await asyncio.Future()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    serve_metrics()
    asyncio.run(principal())
