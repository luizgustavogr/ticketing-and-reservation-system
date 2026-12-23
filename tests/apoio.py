import asyncio

from app.banco import criar_sessao, engine, engine_das_telas
from app.modelos import Evento


async def conectar():
    return await engine.connect()


async def abrir_conexoes():
    """Enche o pool antes da largada. Sem isso, as primeiras conexões compram
    tudo enquanto as outras ainda estão abrindo, e não há disputa real."""
    conexoes = await asyncio.gather(*(conectar() for _ in range(engine.pool.size())))
    for conexao in conexoes:
        await conexao.close()


async def novo_evento(capacidade):
    async with criar_sessao() as sessao:
        evento = Evento(nome="Teste", capacidade=capacidade, disponiveis=capacidade)
        sessao.add(evento)
        await sessao.commit()
        return evento.id


def executar(cenario):
    async def com_pool():
        try:
            await abrir_conexoes()
            await cenario()
        finally:
            await engine.dispose()
            await engine_das_telas.dispose()

    asyncio.run(com_pool())
