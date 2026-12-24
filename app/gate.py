"""Redis in front of the database: turns people away without touching Postgres.

Redis never sells. It keeps a rough count of how many purchases may still go through, and
Postgres has the last word on each of them. So a wrong count costs time, not tickets:

- too high: the purchase reaches Postgres and is refused there;
- too low: people hear "sold out" until the count is read again, in REFRESH seconds.

The second case also covers returned tickets, which reopen the gate by themselves.
Without Redis, every purchase goes to Postgres, as if the gate did not exist.

Known limit: a retry is recognized by the keys stored in Redis. If one API copy lost Redis
while the others kept it, a buyer served by that copy could retry and hear "sold out",
although the order exists. That is why this is an experiment and not the default.
"""

import logging
import os
from typing import Any

from redis.asyncio import BlockingConnectionPool, Redis
from redis.exceptions import RedisError
from sqlalchemy import Row, select

from app.banco import criar_sessao_direta
from app.batching import Batcher
from app.compras import Esgotado
from app.modelos import Evento, Pedido
from app.stock import AVAILABLE

REDIS_URL = os.environ.get("REDIS_URL", "redis://127.0.0.1:6380/0")
REFRESH = 1  # seconds
KEYS_TTL = 24 * 60 * 60

GO, SOLD_OUT, UNKNOWN = 1, 0, -1
# Runs as one step inside Redis, so two people never take the same place.
_ENTER = """
if redis.call('SISMEMBER', KEYS[2], ARGV[1]) == 1 then return 1 end
local left = redis.call('GET', KEYS[1])
if not left or redis.call('SISMEMBER', KEYS[2], '') == 0 then return -1 end
if tonumber(left) <= 0 then return 0 end
redis.call('DECR', KEYS[1])
redis.call('SADD', KEYS[2], ARGV[1])
return 1
"""

logger = logging.getLogger(__name__)


def _names(event_id: int) -> tuple[str, str]:
    return f"gate:{event_id}:left", f"gate:{event_id}:keys"


class Gate:
    def __init__(self, batcher: Batcher, url: str = REDIS_URL) -> None:
        self.batcher = batcher
        pool = BlockingConnectionPool.from_url(
            url, max_connections=50, timeout=5, socket_timeout=1, socket_connect_timeout=1
        )
        self.redis = Redis(connection_pool=pool)
        self._enter = self.redis.register_script(_ENTER)

    async def buy(
        self, event_id: int, buyer: str, key: str, seat: int | None = None
    ) -> tuple[Row[Any], bool]:
        try:
            answer = await self._enter(keys=_names(event_id), args=[key])
            if answer == UNKNOWN:
                await self._load(event_id)
                answer = await self._enter(keys=_names(event_id), args=[key])
            if answer == UNKNOWN:
                # Someone else is still reading the count. Whoever goes ahead anyway must
                # be remembered, or a retry of theirs would hear "sold out" later.
                await self.redis.sadd(_names(event_id)[1], key)
        except RedisError as error:
            logger.warning("Redis unavailable, going straight to Postgres: %r", error)
            answer = GO
        if answer == SOLD_OUT:
            raise Esgotado
        return await self.batcher.buy(event_id, buyer, key, seat)

    async def _load(self, event_id: int) -> None:
        left, keys = _names(event_id)
        # One reader at a time. The others go to Postgres, which groups them anyway.
        if not await self.redis.set(f"{left}:loading", 1, nx=True, ex=REFRESH):
            return
        async with criar_sessao_direta() as sessao:
            # Stock first: if it is zero, the orders that used it up are already visible.
            available = await sessao.scalar(select(AVAILABLE).where(Evento.id == event_id))
            if available is None:
                return
            known = []
            if not await self.redis.sismember(keys, ""):
                known = (
                    await sessao.scalars(
                        select(Pedido.chave_idempotencia).where(Pedido.evento_id == event_id)
                    )
                ).all()
        async with self.redis.pipeline() as pipe:
            pipe.sadd(keys, "", *known)  # "" is never a real key: it marks the set as filled
            pipe.expire(keys, KEYS_TTL)
            pipe.set(left, available, ex=REFRESH)
            pipe.delete(f"{left}:loading")
            await pipe.execute()
