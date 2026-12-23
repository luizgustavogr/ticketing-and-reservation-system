import os
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

DATABASE_URL = os.environ.get(
    "DATABASE_URL", "postgresql+asyncpg://tickets:tickets@127.0.0.1:5433/tickets"
)

# No máximo 20 conexões por processo. As demais requisições esperam na fila do
# pool e falham se passarem de 30 segundos sem conseguir uma conexão.
engine = create_async_engine(DATABASE_URL, pool_size=20, max_overflow=0, pool_timeout=30)
criar_sessao = async_sessionmaker(engine, expire_on_commit=False)

# Cada comando é confirmado na hora, sem abrir transação. Usa o mesmo pool.
criar_sessao_direta = async_sessionmaker(
    engine.execution_options(isolation_level="AUTOCOMMIT"), expire_on_commit=False
)

# Conexões só para mostrar eventos: listas e telas ao vivo. No pico, elas ficariam
# na fila atrás de milhares de compras, e o painel congelaria na melhor hora.
engine_das_telas = create_async_engine(
    DATABASE_URL, pool_size=4, max_overflow=0, isolation_level="AUTOCOMMIT"
)
criar_sessao_das_telas = async_sessionmaker(engine_das_telas, expire_on_commit=False)


async def obter_sessao() -> AsyncIterator[AsyncSession]:
    async with criar_sessao() as sessao:
        yield sessao


async def obter_sessao_das_telas() -> AsyncIterator[AsyncSession]:
    async with criar_sessao_das_telas() as sessao:
        yield sessao
