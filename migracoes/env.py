import asyncio

from alembic import context

from app.banco import engine
from app.modelos import Base


def executar(conexao):
    context.configure(connection=conexao, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()


async def principal():
    async with engine.connect() as conexao:
        await conexao.run_sync(executar)
    await engine.dispose()


asyncio.run(principal())
