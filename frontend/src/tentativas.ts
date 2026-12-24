/**
 * Chaves de idempotência.
 *
 * Uma tentativa fica pendente até a API dar uma resposta definitiva. Enquanto
 * isso, repetir usa a mesma chave: se a primeira requisição tiver funcionado e
 * só a resposta se perdeu, a pessoa recebe o mesmo pedido em vez de comprar dois.
 */
export type Acao = 'compras' | 'espera'
export type Tentativa = { chave: string; comprador: string; seat?: number | null; section?: number | null }

const memoria = new Map<string, string>()

// O navegador pode bloquear ou encher o sessionStorage. Só nesse caso a memória
// guarda a chave, enquanto a página estiver aberta.
export function ler(nome: string): string | null {
  try {
    return sessionStorage.getItem(nome) ?? memoria.get(nome) ?? null
  } catch {
    return memoria.get(nome) ?? null
  }
}

export function gravar(nome: string, valor: string | null) {
  memoria.delete(nome)
  try {
    if (valor === null) sessionStorage.removeItem(nome)
    else sessionStorage.setItem(nome, valor)
  } catch {
    if (valor !== null) memoria.set(nome, valor)
  }
}

function novaChave(): string {
  // randomUUID só existe em HTTPS e em localhost.
  if (typeof crypto.randomUUID === 'function') return crypto.randomUUID()
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) =>
    b.toString(16).padStart(2, '0'),
  ).join('')
}

const nomeDaTentativa = (acao: Acao, eventoId: number) => `tentativa:${acao}:${eventoId}`

export function tentativaPendente(acao: Acao, eventoId: number): Tentativa | null {
  const texto = ler(nomeDaTentativa(acao, eventoId))
  return texto ? (JSON.parse(texto) as Tentativa) : null
}

/** Grava a chave antes do envio, para ela sobreviver a uma página recarregada. */
export function iniciarTentativa(
  acao: Acao,
  eventoId: number,
  comprador: string,
  seat: number | null = null,
  section: number | null = null,
): string {
  const pendente = tentativaPendente(acao, eventoId)
  const same =
    pendente?.comprador === comprador &&
    (pendente.seat ?? null) === seat &&
    (pendente.section ?? null) === section
  if (same) return pendente.chave
  const chave = novaChave()
  gravar(nomeDaTentativa(acao, eventoId), JSON.stringify({ chave, comprador, seat, section }))
  return chave
}

/** A API deu uma resposta definitiva: a próxima tentativa terá outra chave. */
export function encerrarTentativa(acao: Acao, eventoId: number, pedidoId?: number) {
  const tentativa = tentativaPendente(acao, eventoId)
  if (tentativa && pedidoId !== undefined) gravar(`pedido:${pedidoId}`, tentativa.chave)
  gravar(nomeDaTentativa(acao, eventoId), null)
}

/** Orders made in this tab, newest first. */
export function myOrders(): number[] {
  let names = [...memoria.keys()]
  try {
    names = names.concat(Object.keys(sessionStorage))
  } catch {
    // storage is blocked: only what is in memory
  }
  const ids = names.flatMap((name) => /^pedido:(\d+)$/.exec(name)?.[1] ?? []).map(Number)
  return [...new Set(ids)].sort((a, b) => b - a)
}

export const chaveDoPedido = (pedidoId: number) => ler(`pedido:${pedidoId}`)
