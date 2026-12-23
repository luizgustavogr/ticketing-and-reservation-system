// Servidor simulado, só para desenvolver as telas sem o backend.
// Segue docs/api.md e guarda tudo em memória.
//   npm run simulado
//   API_ALVO=http://localhost:8020 npm run dev
import { createServer } from 'node:http'

const PORTA = 8020
const PRAZO_MS = 30_000
const eventos = []
const pedidos = []
const porChave = new Map()

const criarEvento = (nome, capacidade) => {
  const evento = { id: eventos.length + 1, nome, capacidade, disponiveis: capacidade }
  eventos.push(evento)
  return evento
}
const doEvento = (id, status) =>
  pedidos.filter((p) => p.evento_id === id && (!status || p.status === status))
const verEvento = (e) => ({ ...e, em_espera: doEvento(e.id, 'em_espera').length })
const verPedido = (p) => ({
  pedido_id: p.id,
  evento_id: p.evento_id,
  status: p.status,
  expira_em: p.expira_em,
  posicao:
    p.status === 'em_espera'
      ? doEvento(p.evento_id, 'em_espera').findIndex((o) => o.id === p.id) + 1
      : null,
})
const verResumo = (e) => {
  const contar = (status) => doEvento(e.id, status).length
  return {
    evento_id: e.id,
    nome: e.nome,
    capacidade: e.capacidade,
    disponiveis: e.disponiveis,
    reservados: contar('reservado'),
    confirmados: contar('confirmado'),
    recusados: contar('recusado'),
    expirados: contar('expirado'),
    em_espera: contar('em_espera'),
    desistencias: contar('desistiu'),
    ultimos: doEvento(e.id)
      .slice(-10)
      .reverse()
      .map((p) => ({ pedido_id: p.id, status: p.status })),
  }
}

function devolver(evento) {
  const proximo = doEvento(evento.id, 'em_espera')[0]
  if (proximo) reservar(proximo)
  else evento.disponiveis++
}

function reservar(pedido) {
  pedido.status = 'reservado'
  pedido.expira_em = new Date(Date.now() + PRAZO_MS).toISOString()
  const evento = eventos[pedido.evento_id - 1]
  // O comprador "lento" nunca paga: serve para ver a contagem até expirar.
  const lento = pedido.comprador === 'lento'
  setTimeout(
    () => {
      const recusa = pedido.comprador === 'recusado' || Math.random() < 0.1
      pedido.status = lento ? 'expirado' : recusa ? 'recusado' : 'confirmado'
      if (pedido.status !== 'confirmado') devolver(evento)
    },
    lento ? PRAZO_MS : 2000 + Math.random() * 4000,
  )
}

function criarPedido(evento, comprador, chave, status) {
  const pedido = { id: pedidos.length + 1, evento_id: evento.id, comprador, chave, status, expira_em: null }
  pedidos.push(pedido)
  porChave.set(chave, pedido)
  if (status === 'reservado') {
    evento.disponiveis--
    reservar(pedido)
  }
  return pedido
}

criarEvento('Orquestra na praça', 1200)
criarEvento('Festival de inverno: passaporte de três dias com acampamento', 80)
criarEvento('Final do campeonato', 500)
for (let i = 0; i < 95; i++) {
  const evento = eventos[1]
  criarPedido(evento, `p${i}`, `inicial-${i}`, evento.disponiveis ? 'reservado' : 'em_espera')
}
// Uma multidão compra aos poucos no evento mais novo.
setInterval(() => {
  const evento = eventos.at(-1)
  for (let i = 0; i < 6 && evento.disponiveis > 0; i++) {
    criarPedido(evento, 'multidão', crypto.randomUUID(), 'reservado')
  }
}, 700).unref()

function abrirSse(req, res, nome, ver) {
  res.writeHead(200, { 'Content-Type': 'text/event-stream', 'Cache-Control': 'no-store' })
  let anterior = ''
  const enviar = () => {
    const texto = JSON.stringify(ver())
    if (texto !== anterior) res.write(`event: ${nome}\ndata: ${(anterior = texto)}\n\n`)
  }
  enviar()
  const relogio = setInterval(enviar, 1000)
  req.on('close', () => clearInterval(relogio))
}

createServer(async (req, res) => {
  const responder = (status, corpo) => {
    res.writeHead(status, { 'Content-Type': 'application/json' })
    res.end(JSON.stringify(corpo))
  }
  const url = new URL(req.url, 'http://x')
  const [, api, recurso, idTexto, acao] = url.pathname.split('/')
  const id = Number(idTexto)
  let corpo = {}
  if (req.method === 'POST') {
    let texto = ''
    for await (const parte of req) texto += parte
    corpo = texto ? JSON.parse(texto) : {}
  }
  if (api !== 'api') return responder(404, { detail: 'Not Found' })
  const rota = `${req.method} ${recurso}${idTexto ? '/id' : ''}${acao ? `/${acao}` : ''}`

  if (rota === 'GET eventos') {
    const limite = Number(url.searchParams.get('limite') ?? 20)
    return responder(200, eventos.toReversed().slice(0, limite).map(verEvento))
  }
  if (rota === 'POST eventos') {
    return responder(201, verEvento(criarEvento(corpo.nome, corpo.capacidade)))
  }

  const item = (recurso === 'eventos' ? eventos : recurso === 'pedidos' ? pedidos : [])[id - 1]
  if (!item) return responder(404, { detail: 'Não encontrado' })
  const chave = req.headers['idempotency-key']

  switch (rota) {
    case 'GET eventos/id':
      return responder(200, verEvento(item))
    case 'GET pedidos/id':
      return responder(200, verPedido(item))
    case 'GET eventos/id/ao-vivo':
      return abrirSse(req, res, 'resumo', () => verResumo(item))
    case 'GET pedidos/id/ao-vivo':
      return abrirSse(req, res, 'pedido', () => verPedido(item))
    case 'POST pedidos/id/desistir':
      if (item.chave !== chave) return responder(404, { detail: 'Pedido não encontrado' })
      if (item.status !== 'em_espera') return responder(409, { detail: 'Não está mais em espera' })
      item.status = 'desistiu'
      return responder(200, verPedido(item))
    case 'POST eventos/id/compras':
    case 'POST eventos/id/espera': {
      if (!chave || !corpo.comprador) {
        return responder(422, { detail: [{ msg: 'Field required', loc: ['body', 'comprador'] }] })
      }
      const existente = porChave.get(chave)
      if (existente) {
        const mesmo = existente.evento_id === id && existente.comprador === corpo.comprador
        return mesmo
          ? responder(200, verPedido(existente))
          : responder(422, { detail: 'Idempotency-Key já usada em outra compra' })
      }
      // O comprador "queda" compra, mas perde a primeira resposta.
      const responderOuCair = (pedido) =>
        corpo.comprador === 'queda' ? req.socket.destroy() : responder(201, verPedido(pedido))
      if (acao === 'compras') {
        if (item.disponiveis <= 0) return responder(409, { detail: 'Ingressos esgotados' })
        return responderOuCair(criarPedido(item, corpo.comprador, chave, 'reservado'))
      }
      if (item.disponiveis > 0) return responder(409, { detail: 'Ainda há ingressos' })
      return responderOuCair(criarPedido(item, corpo.comprador, chave, 'em_espera'))
    }
    default:
      return responder(404, { detail: 'Not Found' })
  }
}).listen(PORTA, () => console.log(`Simulado em http://localhost:${PORTA}/api`))
