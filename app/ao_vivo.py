"""Atualizações ao vivo por SSE.

Cada processo faz uma consulta por segundo para todas as telas abertas nele, e não
uma por tela. Com mil pessoas olhando o mesmo evento, o banco nem percebe.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi.encoders import jsonable_encoder
from sqlalchemy.ext.asyncio import AsyncSession

from app.banco import criar_sessao_das_telas

log = logging.getLogger("uvicorn.error")

INTERVALO = 1
SINAL_DE_VIDA = 15


class Transmissor:
    def __init__(
        self,
        nome: str,
        buscar: Callable[[AsyncSession, list[int]], Awaitable[dict[int, dict]]],
    ) -> None:
        self.nome = nome
        self.buscar = buscar
        self.telas: dict[int, set[asyncio.Queue[str]]] = {}

    @property
    def total(self) -> int:
        return sum(len(filas) for filas in self.telas.values())

    async def ler(self, ids: list[int]) -> dict[int, str]:
        async with criar_sessao_das_telas() as sessao:
            dados = await self.buscar(sessao, ids)
        return {i: json.dumps(jsonable_encoder(d), ensure_ascii=False) for i, d in dados.items()}

    async def rodar(self) -> None:
        while True:
            await asyncio.sleep(INTERVALO)
            if not self.telas:
                continue
            try:
                atuais = await self.ler(list(self.telas))
            except Exception as erro:
                log.warning("ao vivo (%s) falhou: %r", self.nome, erro)
                continue
            for i, texto in atuais.items():
                for fila in self.telas.get(i, ()):
                    if fila.full():
                        fila.get_nowait()  # tela lenta: só o estado mais novo importa
                    fila.put_nowait(texto)

    async def ouvir(self, i: int, inicial: str) -> AsyncIterator[str]:
        fila: asyncio.Queue[str] = asyncio.Queue(1)
        self.telas.setdefault(i, set()).add(fila)
        try:
            enviado = inicial
            yield self._mensagem(inicial)
            silencio = 0
            while True:
                try:
                    texto = await asyncio.wait_for(fila.get(), SINAL_DE_VIDA)
                except TimeoutError:
                    texto = enviado
                    silencio = SINAL_DE_VIDA
                if texto != enviado:
                    enviado, silencio = texto, 0
                    yield self._mensagem(texto)
                elif (silencio := silencio + INTERVALO) >= SINAL_DE_VIDA:
                    silencio = 0
                    yield ": continua\n\n"
        finally:
            self.telas[i].discard(fila)
            if not self.telas[i]:
                del self.telas[i]

    def _mensagem(self, texto: str) -> str:
        return f"event: {self.nome}\ndata: {texto}\n\n"
