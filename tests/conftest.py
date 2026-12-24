"""Precisa do Postgres do docker compose rodando (porta 5433).

Os testes usam um banco separado. No banco normal, o worker e as rotinas
processariam os pedidos dos testes e mudariam o resultado.
"""

import asyncio
import os

import asyncpg

SERVIDOR = "tickets:tickets@127.0.0.1:5433"
# Definido antes de qualquer teste importar app.banco.
os.environ["DATABASE_URL"] = f"postgresql+asyncpg://{SERVIDOR}/tickets_teste"


async def limpar_banco():
    """Sobras de outras execuções interferem: a rotina de expiração trabalha com
    um limite por vez e gastaria a vez dela com reservas antigas."""
    conexao = await asyncpg.connect(f"postgresql://{SERVIDOR}/tickets_teste")
    try:
        await conexao.execute(
            "TRUNCATE eventos, sections, stock_shards, pedidos, cobrancas RESTART IDENTITY"
        )
    finally:
        await conexao.close()


async def criar_banco():
    conexao = await asyncpg.connect(f"postgresql://{SERVIDOR}/tickets")
    try:
        await conexao.execute("CREATE DATABASE tickets_teste")
    except asyncpg.DuplicateDatabaseError:
        pass
    finally:
        await conexao.close()


def pytest_sessionstart():
    from alembic import command
    from alembic.config import Config

    asyncio.run(criar_banco())
    command.upgrade(Config("alembic.ini"), "head")
    asyncio.run(limpar_banco())
