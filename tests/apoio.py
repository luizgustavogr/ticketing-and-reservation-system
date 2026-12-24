import asyncio
from uuid import uuid4

from sqlalchemy import select

from app.banco import criar_sessao, engine, engine_das_telas
from app.batching import Batcher
from app.modelos import Evento
from app.stock import AVAILABLE, create_event


async def conectar():
    return await engine.connect()


async def abrir_conexoes():
    """Enche o pool antes da largada. Sem isso, as primeiras conexões compram
    tudo enquanto as outras ainda estão abrindo, e não há disputa real."""
    conexoes = await asyncio.gather(*(conectar() for _ in range(engine.pool.size())))
    for conexao in conexoes:
        await conexao.close()


async def novo_evento(capacidade, shards=0, seated=False):
    async with criar_sessao() as sessao:
        return (await create_event(sessao, "Teste", capacidade, shards, seated)).id


async def buy(evento_id, chave=None):
    """Buys the way the API does by default. Returns the order id."""
    pedido, _ = await Batcher().buy(evento_id, "ana", chave or str(uuid4()))
    return pedido.id


async def available(evento_id):
    async with criar_sessao() as sessao:
        return await sessao.scalar(select(AVAILABLE).where(Evento.id == evento_id))


def executar(cenario):
    async def com_pool():
        try:
            await abrir_conexoes()
            await cenario()
        finally:
            await engine.dispose()
            await engine_das_telas.dispose()

    asyncio.run(com_pool())
