import os

import aio_pika

RABBITMQ_URL = os.environ.get("RABBITMQ_URL", "amqp://tickets:tickets@127.0.0.1:5672/")
PAGAMENTOS = "pagamentos"
ESPERA = "pagamentos.espera"
MORTAS = "pagamentos.mortas"
ESPERA_MS = 2000


async def declarar_filas(canal: aio_pika.abc.AbstractChannel) -> aio_pika.abc.AbstractQueue:
    # Ninguém consome a fila de espera. Quando o tempo da mensagem acaba, o
    # RabbitMQ a devolve sozinho para a fila de pagamentos.
    await canal.declare_queue(
        ESPERA,
        durable=True,
        arguments={
            "x-message-ttl": ESPERA_MS,
            "x-dead-letter-exchange": "",
            "x-dead-letter-routing-key": PAGAMENTOS,
        },
    )
    await canal.declare_queue(MORTAS, durable=True)
    return await canal.declare_queue(PAGAMENTOS, durable=True)


async def publicar(
    canal: aio_pika.abc.AbstractChannel, fila: str, corpo: bytes, tentativas: int = 0
) -> None:
    """Só retorna depois que o RabbitMQ confirma que recebeu (publisher confirm)."""
    await canal.default_exchange.publish(
        aio_pika.Message(
            corpo,
            delivery_mode=aio_pika.DeliveryMode.PERSISTENT,
            headers={"tentativas": tentativas},
        ),
        routing_key=fila,
        timeout=5,
    )
