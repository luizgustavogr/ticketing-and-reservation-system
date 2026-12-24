import asyncio
import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Path, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AfterValidator, BaseModel, Field, StringConstraints, model_validator
from sqlalchemy import func, select, tuple_
from sqlalchemy.exc import TimeoutError as SemConexaoLivre
from sqlalchemy.ext.asyncio import AsyncSession

from app.ao_vivo import Transmissor
from app.banco import criar_sessao_direta, engine, obter_sessao, obter_sessao_das_telas
from app.batching import Batcher
from app.compras import (
    ESTRATEGIAS,
    ChaveReutilizada,
    Esgotado,
    EventoNaoEncontrado,
    MuitaDisputa,
    abrir_sessao,
    comprar,
)
from app.consultas import (
    CONTAGENS,
    SECTIONS,
    ver_eventos,
    ver_pedidos,
    ver_resumos,
    ver_sections,
)
from app.espera import (
    ForaDaEspera,
    HaIngressos,
    PedidoNaoEncontrado,
    desistir,
    entrar_na_espera,
)
from app.gate import Gate
from app.metrics import DB_CONNECTIONS, LIVE_SCREENS, RequestMetrics, serve_metrics
from app.modelos import HOLDS_TICKET, Cobranca, Evento, Pedido, Status
from app.seats import (
    MAX_SEATS,
    SeatInvalid,
    SeatRequired,
    SeatTaken,
    SectionInvalid,
    SectionRequired,
)
from app.stock import AVAILABLE, SHARDS, create_categorized_event, create_event
from app.venues import Category

# Um nome inválido derruba a API na inicialização, em vez de falhar na venda.
ESTRATEGIA = os.environ.get("ESTRATEGIA", "batched")
if ESTRATEGIA not in (*ESTRATEGIAS, "batched", "redis"):
    raise ValueError(f"ESTRATEGIA inválida: {ESTRATEGIA}")

resumos_ao_vivo = Transmissor("resumo", ver_resumos)
sections_ao_vivo = Transmissor("resumo", ver_sections)
pedidos_ao_vivo = Transmissor("pedido", ver_pedidos)
TRANSMISSORES = (resumos_ao_vivo, sections_ao_vivo, pedidos_ao_vivo)
# Both write purchases in groups. With Redis, sold-out answers skip the database.
batcher = Batcher()
GROUPED = {"batched": batcher, "redis": Gate(batcher)}


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    DB_CONNECTIONS.set_function(engine.pool.checkedout)
    LIVE_SCREENS.set_function(lambda: sum(t.total for t in TRANSMISSORES))
    serve_metrics()
    tarefas = [asyncio.create_task(t.rodar()) for t in TRANSMISSORES]
    yield
    for tarefa in tarefas:
        tarefa.cancel()


# O Nginx publica a API em /api e retira esse prefixo antes de repassar.
# Without redirect_slashes=False, "/eventos/" would redirect to whatever Host was sent.
app = FastAPI(
    title="Tickets Manager", root_path="/api", lifespan=ciclo_de_vida, redirect_slashes=False
)
app.add_middleware(RequestMetrics)

Sessao = Annotated[AsyncSession, Depends(obter_sessao)]
SessaoDasTelas = Annotated[AsyncSession, Depends(obter_sessao_das_telas)]
Chave = Annotated[
    str, Header(alias="Idempotency-Key", min_length=1, max_length=100, pattern=r"^[\x20-\x7e]+$")
]
IdInPath = Annotated[int, Path(ge=1, le=2**31 - 1)]
Id = Annotated[int, Field(ge=1, le=2**31 - 1)]


def _storable(text: str) -> str:
    """Refuses what Postgres cannot store, which would otherwise be an error 500."""
    if "\0" in text or any("\ud800" <= char <= "\udfff" for char in text):
        raise ValueError("invalid character")
    return text


def _name(max_length: int):
    limits = StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)
    return Annotated[str, limits, AfterValidator(_storable)]


class NovoEvento(BaseModel):
    nome: _name(200)
    capacidade: int | None = Field(default=None, gt=0, le=1_000_000)
    seated: bool = False
    # With a category, the place decides the sections, and the price is of the cheapest one.
    category: Category | None = None
    price_cents: int | None = Field(default=None, gt=0, le=1_000_000)

    @model_validator(mode="after")
    def _one_kind_or_the_other(self):
        if self.category:
            if self.price_cents is None or self.capacidade is not None or self.seated:
                raise ValueError("an event with a category takes only its price_cents")
            return self
        if self.capacidade is None or self.price_cents is not None:
            raise ValueError("an event without a category takes capacidade, and no price")
        if self.seated and self.capacidade > MAX_SEATS:
            raise ValueError(f"an event with numbered seats can have at most {MAX_SEATS}")
        return self


class Comprador(BaseModel):
    comprador: _name(100)


class NewOrder(Comprador):
    section_id: Id | None = None


class NewPurchase(NewOrder):
    seat: int | None = Field(default=None, ge=1, le=MAX_SEATS)


class SectionNotFound(Exception):
    pass


ERROS = {
    EventoNaoEncontrado: (404, "Event not found"),
    PedidoNaoEncontrado: (404, "Order not found"),
    Esgotado: (409, "Sold out"),
    HaIngressos: (409, "Tickets are still available, just buy one"),
    ForaDaEspera: (409, "The order is no longer on the waitlist"),
    ChaveReutilizada: (422, "Idempotency-Key already used for another order"),
    SectionNotFound: (404, "Section not found"),
    SectionRequired: (422, "Choose a section"),
    SectionInvalid: (422, "This event has no such section"),
    SeatRequired: (422, "Choose a seat"),
    SeatInvalid: (422, "There is no such seat"),
    SeatTaken: (409, "Seat already taken"),
    MuitaDisputa: (503, "Demand is very high, try again"),
    SemConexaoLivre: (503, "Demand is very high, try again"),
}


# For whoever needs to tell apart two answers with the same status.
CODES = {SeatTaken: "seat_taken"}


def _tratar(status: int, mensagem: str, code: str | None):
    async def tratar(*_):
        return JSONResponse(
            {"detail": mensagem, **({"code": code} if code else {})}, status_code=status
        )

    return tratar


for erro, (status, mensagem) in ERROS.items():
    app.add_exception_handler(erro, _tratar(status, mensagem, CODES.get(erro)))


@app.exception_handler(RequestValidationError)
async def explain_invalid_request(_, error: RequestValidationError):
    # The standard answer repeats what was sent, and fails when that cannot be written
    # as JSON, such as an infinite number.
    detail = [{"loc": e["loc"], "msg": e["msg"], "type": e["type"]} for e in error.errors()]
    return JSONResponse({"detail": detail}, status_code=422)


def ver(pedido: Pedido, posicao: int | None = None) -> dict:
    return {
        "pedido_id": pedido.id,
        "evento_id": pedido.evento_id,
        "status": pedido.status,
        "expira_em": pedido.expira_em,
        "section_id": pedido.section_id,
        "seat": pedido.seat,
        "posicao": posicao,
    }


@app.get("/saude")
async def saude():
    return {"status": "ok", "telas_ao_vivo": sum(t.total for t in TRANSMISSORES)}


@app.get("/eventos")
async def listar_eventos(
    sessao: SessaoDasTelas,
    limite: Annotated[int, Query(ge=1, le=100)] = 20,
    category: Category | None = None,
):
    filters = [Evento.category == category] if category else []
    return await ver_eventos(sessao, *filters, limite=limite)


@app.post("/eventos", status_code=201)
async def criar_evento(dados: NovoEvento, sessao: Sessao):
    if dados.category:
        evento = await create_categorized_event(
            sessao, dados.nome, dados.category, dados.price_cents
        )
        return (await ver_eventos(sessao, Evento.id == evento.id, sections=True))[0]
    # Only that strategy, kept for comparison, looks for tickets in the shards.
    shards = SHARDS if ESTRATEGIA == "sharded" and not dados.seated else 0
    evento = await create_event(sessao, dados.nome, dados.capacidade, shards, dados.seated)
    return (await ver_eventos(sessao, Evento.id == evento.id, sections=True))[0]


@app.get("/eventos/{evento_id}")
async def consultar_evento(evento_id: IdInPath, sessao: SessaoDasTelas):
    eventos = await ver_eventos(sessao, Evento.id == evento_id, sections=True)
    if not eventos:
        raise EventoNaoEncontrado
    return eventos[0]


@app.post("/eventos/{evento_id}/compras", status_code=201)
async def criar_compra(evento_id: IdInPath, dados: NewPurchase, chave: Chave, resposta: Response):
    # Seats and sections are always sold in groups, even when comparing the other
    # strategies, and the count kept in Redis does not know about sections.
    grouped = GROUPED.get(ESTRATEGIA)
    order = [evento_id, dados.comprador, chave, dados.seat]
    if dados.section_id or (dados.seat and not grouped):
        grouped = batcher
        order.append(dados.section_id)
    if grouped:
        pedido, novo = await grouped.buy(*order)
        if novo:
            return ver(pedido)
        resposta.status_code = 200
        async with criar_sessao_direta() as sessao:
            return (await ver_pedidos(sessao, [pedido.id]))[pedido.id]

    async with abrir_sessao(ESTRATEGIA) as sessao:
        pedido, novo = await comprar(ESTRATEGIA, sessao, evento_id, dados.comprador, chave)
        if novo:
            return ver(pedido)
        # 200: repetição, devolve o pedido original como ele está agora.
        resposta.status_code = 200
        return (await ver_pedidos(sessao, [pedido.id]))[pedido.id]


@app.post("/eventos/{evento_id}/espera", status_code=201)
async def criar_espera(evento_id: IdInPath, dados: NewOrder, chave: Chave, resposta: Response):
    async with criar_sessao_direta() as sessao:
        pedido, posicao = await entrar_na_espera(
            sessao, evento_id, dados.comprador, chave, dados.section_id
        )
        if posicao is not None:
            return ver(pedido, posicao)
        resposta.status_code = 200
        return (await ver_pedidos(sessao, [pedido.id]))[pedido.id]


@app.get("/pedidos/{pedido_id}")
async def consultar_pedido(pedido_id: IdInPath, sessao: Sessao):
    pedidos = await ver_pedidos(sessao, [pedido_id])
    if not pedidos:
        raise PedidoNaoEncontrado
    return pedidos[pedido_id]


@app.post("/pedidos/{pedido_id}/desistir")
async def desistir_da_espera(pedido_id: IdInPath, chave: Chave, sessao: Sessao):
    await desistir(sessao, pedido_id, chave)
    return (await ver_pedidos(sessao, [pedido_id]))[pedido_id]


async def transmitir(transmissor: Transmissor, i: int, nao_encontrado: type[Exception]):
    inicial = (await transmissor.ler([i])).get(i)
    if inicial is None:
        raise nao_encontrado
    return StreamingResponse(
        transmissor.ouvir(i, inicial),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/eventos/{evento_id}/ao-vivo")
async def evento_ao_vivo(evento_id: IdInPath):
    return await transmitir(resumos_ao_vivo, evento_id, EventoNaoEncontrado)


@app.get("/sections/{section_id}/ao-vivo")
async def section_live(section_id: IdInPath):
    return await transmitir(sections_ao_vivo, section_id, SectionNotFound)


@app.get("/pedidos/{pedido_id}/ao-vivo")
async def pedido_ao_vivo(pedido_id: IdInPath):
    return await transmitir(pedidos_ao_vivo, pedido_id, PedidoNaoEncontrado)


@app.get("/eventos/{evento_id}/auditoria")
async def auditoria(evento_id: IdInPath, sessao: Sessao):
    """Confere estoque, pedidos e cobranças, sem confiar em nenhum deles sozinho."""
    # Um único comando, para que tudo seja do mesmo instante.
    linha = (
        await sessao.execute(
            select(
                Evento.capacidade,
                AVAILABLE.label("disponiveis"),
                *CONTAGENS,
                func.count()
                .filter(Cobranca.status == "aprovada", Pedido.status != Status.CONFIRMADO)
                .label("cobrados_sem_ingresso"),
                func.count()
                .filter(
                    Pedido.status == Status.CONFIRMADO,
                    Cobranca.status.is_distinct_from("aprovada"),
                )
                .label("ingressos_sem_cobranca"),
                Evento.seated,
                func.count(tuple_(func.coalesce(Pedido.section_id, 0), Pedido.seat).distinct())
                .filter(Pedido.status.in_(HOLDS_TICKET), Pedido.seat.is_not(None))
                .label("seats_taken"),
                SECTIONS,
            )
            .outerjoin(Pedido, Pedido.evento_id == Evento.id)
            .outerjoin(Cobranca, Cobranca.pedido_id == Pedido.id)
            .where(Evento.id == evento_id)
            .group_by(Evento.id)
        )
    ).one_or_none()
    if linha is None:
        raise EventoNaoEncontrado
    total = linha.reservados + linha.confirmados
    # Each stock is checked on its own: a mistake in one section could hide another.
    stocks = [
        (s["capacity"], s["available"], s["taken"], s["waiting"], s["per_row"] is not None)
        for s in linha.sections
    ] or [(linha.capacidade, linha.disponiveis, total, linha.em_espera, linha.seated)]
    limited = [stock for stock in stocks if stock[0] is not None]
    with_seat = sum(taken for _, _, taken, _, seated in stocks if seated)
    return {
        **{name: value for name, value in linha._mapping.items() if name != "sections"},
        "vendidos_a_mais": sum(max(0, taken - capacity) for capacity, _, taken, *_ in limited),
        "espera_com_ingresso_livre": any(w > 0 and free > 0 for _, free, _, w, _ in limited),
        "consistente": all(taken + free == capacity for capacity, free, taken, *_ in limited)
        and sum(taken for _, _, taken, *_ in stocks) == total
        # Every numbered ticket with its own seat, and no seat in the others.
        and linha.seats_taken == with_seat,
    }
