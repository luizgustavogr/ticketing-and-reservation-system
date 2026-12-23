// @vitest-environment jsdom
import { act, StrictMode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from './App'
import { chaveDoPedido } from './tentativas'
import type { Evento, Pedido, Resumo } from './tipos'

class FonteFalsa extends EventTarget {
  static CLOSED = 2
  static abertas: FonteFalsa[] = []
  readyState = 1
  onopen: (() => void) | null = null
  onerror: (() => void) | null = null
  constructor(readonly url: string) {
    super()
    FonteFalsa.abertas.push(this)
  }
  close() {
    this.readyState = 2
    FonteFalsa.abertas = FonteFalsa.abertas.filter((f) => f !== this)
  }
  enviar(nome: string, dados: unknown) {
    this.dispatchEvent(new MessageEvent(nome, { data: JSON.stringify(dados) }))
  }
}

type Envio = { url: string; chave: string; corpo: { comprador: string } }
let envios: Envio[]
let respostas: (() => Response)[]
let evento: Evento
let pedido: Pedido
let raiz: Root
let caixa: HTMLElement

const json = (status: number, corpo: unknown) => () => new Response(JSON.stringify(corpo), { status })
const cair = () => {
  throw new TypeError('Failed to fetch')
}
const resumo = (parte: Partial<Resumo>): Resumo => ({
  evento_id: 7, nome: 'Show', capacidade: 10, disponiveis: 3, reservados: 0, confirmados: 7,
  recusados: 0, expirados: 0, em_espera: 0, desistencias: 0, ultimos: [], ...parte,
})

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('EventSource', FonteFalsa)
  FonteFalsa.abertas = []
  envios = []
  respostas = []
  evento = { id: 7, nome: 'Show', capacidade: 10, disponiveis: 3, em_espera: 0 }
  pedido = { pedido_id: 42, evento_id: 7, status: 'reservado', expira_em: null, posicao: null }
  vi.stubGlobal('fetch', async (url: string, opcoes?: RequestInit) => {
    if (opcoes?.method === 'POST') {
      const chave = new Headers(opcoes.headers).get('Idempotency-Key')!
      // A chave já precisa estar gravada quando o envio começa.
      if (!url.endsWith('/desistir')) expect(JSON.stringify({ ...sessionStorage })).toContain(chave)
      envios.push({ url, chave, corpo: opcoes.body ? JSON.parse(String(opcoes.body)) : null })
      return respostas.shift()!()
    }
    return json(200, url.includes('/pedidos/') ? pedido : url.includes('?') ? [evento] : evento)()
  })
  caixa = document.body.appendChild(document.createElement('div'))
})
afterEach(async () => {
  await act(async () => raiz.unmount())
  expect(FonteFalsa.abertas).toHaveLength(0) // nenhuma conexão esquecida
  caixa.remove()
  sessionStorage.clear()
})

const abrir = (caminho: string) =>
  act(async () => {
    raiz = createRoot(caixa)
    raiz.render(
      <StrictMode>
        <MemoryRouter initialEntries={[caminho]}>
          <App />
        </MemoryRouter>
      </StrictMode>,
    )
  })
const digitar = (nome: string) =>
  act(async () => {
    const campo = caixa.querySelector('input')!
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')!.set!.call(campo, nome)
    campo.dispatchEvent(new Event('input', { bubbles: true }))
  })
const clicar = (texto: string) =>
  act(async () => {
    const botao = [...caixa.querySelectorAll('button')].find((b) => b.textContent === texto)
    if (!botao) throw new Error(`Sem botão "${texto}" em: ${caixa.textContent}`)
    botao.click()
  })
const receber = (nome: string, dados: unknown) =>
  act(async () => FonteFalsa.abertas.at(-1)!.enviar(nome, dados))

test('resposta perdida: repete com a mesma chave, mesmo se esgotar ou recarregar', async () => {
  respostas = [cair, json(502, null), json(200, pedido)]
  await abrir('/eventos/7')
  await digitar('Ana')
  await clicar('Comprar ingresso')
  expect(caixa.textContent).toContain('A conexão falhou')

  // Esgotou, mas a compra dela pode ter funcionado: não oferece a espera ainda.
  await receber('resumo', resumo({ disponiveis: 0 }))
  await clicar('Tentar de novo')

  await act(async () => raiz.unmount())
  await abrir('/eventos/7')
  expect(caixa.querySelector('input')!.value).toBe('Ana')
  await clicar('Tentar de novo')

  expect(envios.map((e) => e.url)).toEqual(Array(3).fill('/api/eventos/7/compras'))
  expect(new Set(envios.map((e) => e.chave)).size).toBe(1)
  expect(chaveDoPedido(42)).toBe(envios[0]!.chave)
  expect(caixa.querySelector('h1')!.textContent).toBe('Reservado')
})

test('trocar o nome depois de uma falha usa outra chave', async () => {
  respostas = [cair, json(201, pedido)]
  await abrir('/eventos/7')
  await digitar('Ana')
  await clicar('Comprar ingresso')
  await digitar('Bruno')
  await clicar('Tentar de novo')
  expect(envios.map((e) => e.corpo.comprador)).toEqual(['Ana', 'Bruno'])
  expect(envios[0]!.chave).not.toBe(envios[1]!.chave)
})

test('esgotado leva à espera, e a espera leva de volta à compra, com chaves novas', async () => {
  respostas = [json(409, {}), json(409, {}), json(201, pedido)]
  await abrir('/eventos/7')
  await digitar('Ana')
  await clicar('Comprar ingresso')
  await clicar('Entrar na lista de espera')
  await clicar('Comprar ingresso')
  expect(envios.map((e) => e.url.split('/').at(-1))).toEqual(['compras', 'espera', 'compras'])
  expect(new Set(envios.map((e) => e.chave)).size).toBe(3)
})

test('na espera, mostra a posição, permite desistir e fecha a conexão', async () => {
  pedido = { ...pedido, status: 'em_espera', posicao: 4 }
  sessionStorage.setItem('pedido:42', 'minha-chave')
  respostas = [json(200, { ...pedido, status: 'desistiu', posicao: null })]
  await abrir('/pedidos/42')
  expect(caixa.textContent).toContain('4º')
  await clicar('Desistir da espera')
  expect(envios[0]!.chave).toBe('minha-chave')
  expect(caixa.querySelector('h1')!.textContent).toBe('Desistiu')
  expect(FonteFalsa.abertas).toHaveLength(0)
})

test('sem a chave não há como desistir, e a situação final encerra a conexão', async () => {
  pedido = { ...pedido, status: 'em_espera', posicao: 1 }
  await abrir('/pedidos/42')
  expect(caixa.querySelector('button')).toBeNull()
  await receber('pedido', { ...pedido, status: 'confirmado', posicao: null })
  expect(caixa.querySelector('h1')!.textContent).toBe('Confirmado')
  expect(FonteFalsa.abertas).toHaveLength(0)
})

test('o painel sem id troca sozinho para o evento mais novo', async () => {
  vi.useFakeTimers()
  await abrir('/ao-vivo')
  await act(() => vi.advanceTimersByTimeAsync(0))
  expect(FonteFalsa.abertas.at(-1)!.url).toBe('/api/eventos/7/ao-vivo')
  await receber('resumo', resumo({ disponiveis: 3 }))
  evento = { ...evento, id: 8 }
  await act(() => vi.advanceTimersByTimeAsync(2100))
  vi.useRealTimers()
  expect(FonteFalsa.abertas.map((f) => f.url)).toEqual(['/api/eventos/8/ao-vivo'])
  expect(caixa.querySelector('.letreiro strong')!.textContent).toBe('–')
})

test('the home page features the newest event on sale and filters the wall', async () => {
  const list: Evento[] = [
    { ...evento, id: 9, nome: 'Samba', disponiveis: 0, em_espera: 4 },
    { ...evento, id: 8, nome: 'Teatro' },
    { ...evento, id: 7, nome: 'Show' },
  ]
  vi.stubGlobal('fetch', async () => new Response(JSON.stringify(list)))
  await abrir('/')
  const wall = () => [...caixa.querySelectorAll('.wall h2')].map((h) => h.textContent)
  expect(caixa.querySelector('.featured h2')!.textContent).toBe('Teatro')
  expect(wall()).toEqual(['Samba', 'Teatro', 'Show'])
  expect(caixa.textContent).toContain('4 na lista de espera')
  await clicar('À venda')
  expect(wall()).toEqual(['Teatro', 'Show'])
  await digitar('SHO')
  expect(wall()).toEqual(['Show'])
  await clicar('Lista de espera')
  expect(caixa.textContent).toContain('Nenhum evento encontrado')
})

test('my tickets lists the orders made in this tab, and one missing order hides no other', async () => {
  sessionStorage.setItem('pedido:42', 'a')
  sessionStorage.setItem('pedido:43', 'b')
  const answer = globalThis.fetch
  vi.stubGlobal('fetch', async (url: string, options?: RequestInit) =>
    url.includes('/pedidos/43') ? new Response('{}', { status: 404 }) : answer(url, options),
  )
  await abrir('/meus-ingressos')
  expect([...caixa.querySelectorAll('.stub a')].map((a) => a.getAttribute('href'))).toEqual(['/pedidos/42'])
  expect(caixa.textContent).toContain('Reservado')
})
