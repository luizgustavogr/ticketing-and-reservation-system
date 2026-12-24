import { diferencaDoRelogio } from './contagem'
import { encerrarTentativa, iniciarTentativa, type Acao } from './tentativas'
import type { Category, Evento, Pedido } from './tipos'

export class ErroDaApi extends Error {
  constructor(
    readonly status: number,
    mensagem: string,
  ) {
    super(mensagem)
  }
}

export type Resultado =
  | { tipo: 'pedido'; pedido: Pedido }
  | { tipo: 'esgotado' }
  | { tipo: 'seat-taken' }
  | { tipo: 'ha-ingressos' }
  /** Não se sabe se funcionou. Repetir com a mesma chave é seguro. */
  | { tipo: 'incerto'; mensagem: string }
  | { tipo: 'erro'; mensagem: string }

function lerDetalhe(corpo: unknown): string | null {
  const detalhe = (corpo as { detail?: unknown } | null)?.detail
  if (typeof detalhe === 'string') return detalhe
  if (Array.isArray(detalhe)) {
    const mensagens = detalhe.map((d: { msg?: unknown }) => d?.msg).filter(Boolean)
    return mensagens.join('; ') || null
  }
  return null
}

export function interpretar(acao: Acao, status: number, corpo: unknown): Resultado {
  if (status === 200 || status === 201) return { tipo: 'pedido', pedido: corpo as Pedido }
  if (status === 409 && (corpo as { code?: unknown } | null)?.code === 'seat_taken') {
    return { tipo: 'seat-taken' }
  }
  if (status === 409) return { tipo: acao === 'compras' ? 'esgotado' : 'ha-ingressos' }
  if (status === 503) {
    return { tipo: 'incerto', mensagem: 'Demand is very high right now. Try again in a moment.' }
  }
  if (status === 429) {
    // This one was not even looked at, but an earlier try with the same key may have worked.
    return { tipo: 'incerto', mensagem: 'Too many tries in a row. Wait a few seconds.' }
  }
  if (status >= 500) {
    return { tipo: 'incerto', mensagem: 'The server could not answer.' }
  }
  if (status === 404) return { tipo: 'erro', mensagem: 'This event no longer exists.' }
  const detalhe = lerDetalhe(corpo)
  return {
    tipo: 'erro',
    mensagem: detalhe
      ? `Your order was not accepted: ${detalhe}.`
      : 'Your order was not accepted. Check the name and try again.',
  }
}

// No pico, a resposta pode demorar. O limite só evita esperar para sempre.
const LIMITE_MS = 70_000

export async function pedirIngresso(
  acao: Acao,
  eventoId: number,
  comprador: string,
  seat: number | null = null,
  section: number | null = null,
): Promise<Resultado> {
  const chave = iniciarTentativa(acao, eventoId, comprador, seat, section)
  let resultado: Resultado
  try {
    const resposta = await fetch(`/api/eventos/${eventoId}/${acao}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Idempotency-Key': chave },
      body: JSON.stringify({
        comprador,
        ...(seat !== null && { seat }),
        ...(section !== null && { section_id: section }),
      }),
      signal: AbortSignal.timeout(LIMITE_MS),
    })
    const corpo: unknown = await resposta.json().catch(() => null)
    resultado =
      resposta.ok && corpo === null
        ? { tipo: 'incerto', mensagem: 'The answer arrived incomplete.' }
        : interpretar(acao, resposta.status, corpo)
  } catch {
    resultado = { tipo: 'incerto', mensagem: 'The connection failed before the answer.' }
  }
  if (resultado.tipo === 'pedido') {
    encerrarTentativa(acao, eventoId, resultado.pedido.pedido_id)
  } else if (resultado.tipo !== 'incerto') {
    encerrarTentativa(acao, eventoId)
  }
  return resultado
}

async function buscar(caminho: string, opcoes?: RequestInit): Promise<Response> {
  const resposta = await fetch(`/api${caminho}`, opcoes)
  if (!resposta.ok) {
    const corpo: unknown = await resposta.json().catch(() => null)
    throw new ErroDaApi(resposta.status, lerDetalhe(corpo) ?? `Error ${resposta.status}`)
  }
  return resposta
}

export async function listarEventos(
  limite: number,
  signal?: AbortSignal,
  category?: Category | null,
): Promise<Evento[]> {
  const filter = category ? `&category=${category}` : ''
  return (await buscar(`/eventos?limite=${limite}${filter}`, { signal })).json()
}

export async function buscarEvento(id: number, signal?: AbortSignal): Promise<Evento> {
  return (await buscar(`/eventos/${id}`, { signal })).json()
}

export async function buscarPedido(id: number, signal?: AbortSignal) {
  const resposta = await buscar(`/pedidos/${id}`, { signal, cache: 'no-store' })
  const diferenca = diferencaDoRelogio(resposta.headers.get('Date'), Date.now())
  return { pedido: (await resposta.json()) as Pedido, diferenca }
}

export async function desistir(pedidoId: number, chave: string): Promise<Pedido> {
  return (
    await buscar(`/pedidos/${pedidoId}/desistir`, {
      method: 'POST',
      headers: { 'Idempotency-Key': chave },
    })
  ).json()
}
