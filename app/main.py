import asyncio
import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Path, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from sqlalchemy import func, select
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
from app.consultas import CONTAGENS, ver_eventos, ver_pedidos, ver_resumos
from app.espera import (
    ForaDaEspera,
    HaIngressos,
    PedidoNaoEncontrado,
    desistir,
    entrar_na_espera,
)
from app.gate import Gate
from app.metrics import DB_CONNECTIONS, LIVE_SCREENS, RequestMetrics, serve_metrics
from app.modelos import Cobranca, Evento, Pedido, Status
from app.stock import AVAILABLE, SHARDS, create_event

# Um nome inválido derruba a API na inicialização, em vez de falhar na venda.
ESTRATEGIA = os.environ.get("ESTRATEGIA", "batched")
if ESTRATEGIA not in (*ESTRATEGIAS, "batched", "redis"):
    raise ValueError(f"ESTRATEGIA inválida: {ESTRATEGIA}")

resumos_ao_vivo = Transmissor("resumo", ver_resumos)
pedidos_ao_vivo = Transmissor("pedido", ver_pedidos)
# Both write purchases in groups. With Redis, sold-out answers skip the database.
batcher = Batcher()
GROUPED = {"batched": batcher, "redis": Gate(batcher)}


@asynccontextmanager
async def ciclo_de_vida(_: FastAPI):
    DB_CONNECTIONS.set_function(engine.pool.checkedout)
    LIVE_SCREENS.set_function(lambda: resumos_ao_vivo.total + pedidos_ao_vivo.total)
    serve_metrics()
    tarefas = [asyncio.create_task(t.rodar()) for t in (resumos_ao_vivo, pedidos_ao_vivo)]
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
Id = Annotated[int, Path(ge=1, le=2**31 - 1)]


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
    capacidade: int = Field(gt=0, le=1_000_000)


class Comprador(BaseModel):
    comprador: _name(100)


ERROS = {
    EventoNaoEncontrado: (404, "Evento não encontrado"),
    PedidoNaoEncontrado: (404, "Pedido não encontrado"),
    Esgotado: (409, "Ingressos esgotados"),
    HaIngressos: (409, "Ainda há ingressos, é só comprar"),
    ForaDaEspera: (409, "O pedido não está mais em espera"),
    ChaveReutilizada: (422, "Idempotency-Key já usada em outra compra"),
    MuitaDisputa: (503, "Muita procura, tente novamente"),
    SemConexaoLivre: (503, "Muita procura, tente novamente"),
}


def _tratar(status: int, mensagem: str):
    async def tratar(*_):
        return Response(
            f'{{"detail":"{mensagem}"}}', status_code=status, media_type="application/json"
        )

    return tratar


for erro, (status, mensagem) in ERROS.items():
    app.add_exception_handler(erro, _tratar(status, mensagem))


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
        "posicao": posicao,
    }


@app.get("/saude")
async def saude():
    return {"status": "ok", "telas_ao_vivo": resumos_ao_vivo.total + pedidos_ao_vivo.total}


@app.get("/eventos")
async def listar_eventos(sessao: SessaoDasTelas, limite: Annotated[int, Query(ge=1, le=100)] = 20):
    return await ver_eventos(sessao, limite=limite)


@app.post("/eventos", status_code=201)
async def criar_evento(dados: NovoEvento, sessao: Sessao):
    # Only that strategy, kept for comparison, looks for tickets in the shards.
    shards = SHARDS if ESTRATEGIA == "sharded" else 0
    evento = await create_event(sessao, dados.nome, dados.capacidade, shards)
    return (await ver_eventos(sessao, Evento.id == evento.id))[0]


@app.get("/eventos/{evento_id}")
async def consultar_evento(evento_id: Id, sessao: SessaoDasTelas):
    eventos = await ver_eventos(sessao, Evento.id == evento_id)
    if not eventos:
        raise EventoNaoEncontrado
    return eventos[0]


@app.post("/eventos/{evento_id}/compras", status_code=201)
async def criar_compra(evento_id: Id, dados: Comprador, chave: Chave, resposta: Response):
    if grouped := GROUPED.get(ESTRATEGIA):
        pedido, novo = await grouped.buy(evento_id, dados.comprador, chave)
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
async def criar_espera(evento_id: Id, dados: Comprador, chave: Chave, resposta: Response):
    async with criar_sessao_direta() as sessao:
        pedido, posicao = await entrar_na_espera(sessao, evento_id, dados.comprador, chave)
        if posicao is not None:
            return ver(pedido, posicao)
        resposta.status_code = 200
        return (await ver_pedidos(sessao, [pedido.id]))[pedido.id]


@app.get("/pedidos/{pedido_id}")
async def consultar_pedido(pedido_id: Id, sessao: Sessao):
    pedidos = await ver_pedidos(sessao, [pedido_id])
    if not pedidos:
        raise PedidoNaoEncontrado
    return pedidos[pedido_id]


@app.post("/pedidos/{pedido_id}/desistir")
async def desistir_da_espera(pedido_id: Id, chave: Chave, sessao: Sessao):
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
async def evento_ao_vivo(evento_id: Id):
    return await transmitir(resumos_ao_vivo, evento_id, EventoNaoEncontrado)


@app.get("/pedidos/{pedido_id}/ao-vivo")
async def pedido_ao_vivo(pedido_id: Id):
    return await transmitir(pedidos_ao_vivo, pedido_id, PedidoNaoEncontrado)


@app.get("/eventos/{evento_id}/auditoria")
async def auditoria(evento_id: Id, sessao: Sessao):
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
            )
            .outerjoin(Pedido, Pedido.evento_id == Evento.id)
            .outerjoin(Cobranca, Cobranca.pedido_id == Pedido.id)
            .where(Evento.id == evento_id)
            .group_by(Evento.id)
        )
    ).one_or_none()
    if linha is None:
        raise EventoNaoEncontrado
    ocupados = linha.reservados + linha.confirmados
    return {
        **linha._mapping,
        "vendidos_a_mais": max(0, ocupados - linha.capacidade),
        "espera_com_ingresso_livre": linha.em_espera > 0 and linha.disponiveis > 0,
        "consistente": ocupados + linha.disponiveis == linha.capacidade,
    }
