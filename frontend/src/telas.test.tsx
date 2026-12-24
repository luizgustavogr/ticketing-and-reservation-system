// @vitest-environment jsdom
import { act, StrictMode } from 'react'
import { createRoot, type Root } from 'react-dom/client'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { App } from './App'
import { chaveDoPedido } from './tentativas'
import type { Category, Evento, Pedido, Resumo, Section } from './tipos'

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

type Envio = { url: string; chave: string; corpo: { comprador: string; seat?: number; section_id?: number } }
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
  evento_id: 7, nome: 'Show', category: null, sections: [], capacidade: 10, disponiveis: 3, reservados: 0, confirmados: 7, seated: false,
  seats_paid: [], seats_held: [],
  recusados: 0, expirados: 0, em_espera: 0, desistencias: 0, ultimos: [], ...parte,
})

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true)
  vi.stubGlobal('EventSource', FonteFalsa)
  FonteFalsa.abertas = []
  envios = []
  respostas = []
  evento = { id: 7, nome: 'Show', category: null, price_from: null, capacidade: 10, disponiveis: 3, seated: false, em_espera: 0 }
  pedido = { pedido_id: 42, evento_id: 7, status: 'reservado', expira_em: null, section_id: null, seat: null, posicao: null }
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
  await abrir('/events/7')
  await digitar('Ana')
  await clicar('Buy ticket')
  expect(caixa.textContent).toContain('The connection failed')

  // Esgotou, mas a compra dela pode ter funcionado: não oferece a espera ainda.
  await receber('resumo', resumo({ disponiveis: 0 }))
  await clicar('Try again')

  await act(async () => raiz.unmount())
  await abrir('/events/7')
  expect(caixa.querySelector('input')!.value).toBe('Ana')
  await clicar('Try again')

  expect(envios.map((e) => e.url)).toEqual(Array(3).fill('/api/eventos/7/compras'))
  expect(new Set(envios.map((e) => e.chave)).size).toBe(1)
  expect(chaveDoPedido(42)).toBe(envios[0]!.chave)
  expect(caixa.querySelector('h1')!.textContent).toBe('Reserved')
})

test('trocar o nome depois de uma falha usa outra chave', async () => {
  respostas = [cair, json(201, pedido)]
  await abrir('/events/7')
  await digitar('Ana')
  await clicar('Buy ticket')
  await digitar('Bruno')
  await clicar('Try again')
  expect(envios.map((e) => e.corpo.comprador)).toEqual(['Ana', 'Bruno'])
  expect(envios[0]!.chave).not.toBe(envios[1]!.chave)
})

test('esgotado leva à espera, e a espera leva de volta à compra, com chaves novas', async () => {
  respostas = [json(409, {}), json(409, {}), json(201, pedido)]
  await abrir('/events/7')
  await digitar('Ana')
  await clicar('Buy ticket')
  await clicar('Join the waitlist')
  await clicar('Buy ticket')
  expect(envios.map((e) => e.url.split('/').at(-1))).toEqual(['compras', 'espera', 'compras'])
  expect(new Set(envios.map((e) => e.chave)).size).toBe(3)
})

test('na espera, mostra a posição, permite desistir e fecha a conexão', async () => {
  pedido = { ...pedido, status: 'em_espera', posicao: 4 }
  sessionStorage.setItem('pedido:42', 'minha-chave')
  respostas = [json(200, { ...pedido, status: 'desistiu', posicao: null })]
  await abrir('/orders/42')
  expect(caixa.textContent).toContain('#4')
  await clicar('Leave the waitlist')
  expect(envios[0]!.chave).toBe('minha-chave')
  expect(caixa.querySelector('h1')!.textContent).toBe('Left the waitlist')
  expect(FonteFalsa.abertas).toHaveLength(0)
})

test('sem a chave não há como desistir, e a situação final encerra a conexão', async () => {
  pedido = { ...pedido, status: 'em_espera', posicao: 1 }
  await abrir('/orders/42')
  expect(caixa.querySelector('button')).toBeNull()
  await receber('pedido', { ...pedido, status: 'confirmado', posicao: null })
  expect(caixa.querySelector('h1')!.textContent).toBe('Confirmed')
  expect(FonteFalsa.abertas).toHaveLength(0)
})

test('o painel sem id troca sozinho para o evento mais novo', async () => {
  vi.useFakeTimers()
  await abrir('/live')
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
  expect(caixa.textContent).toContain('4 on the waitlist')
  await clicar('On sale')
  expect(wall()).toEqual(['Teatro', 'Show'])
  await digitar('SHO')
  expect(wall()).toEqual(['Show'])
  await clicar('Waitlist')
  expect(caixa.textContent).toContain('No events match')
})

test('my tickets lists the orders made in this tab, and one missing order hides no other', async () => {
  sessionStorage.setItem('pedido:42', 'a')
  sessionStorage.setItem('pedido:43', 'b')
  const answer = globalThis.fetch
  vi.stubGlobal('fetch', async (url: string, options?: RequestInit) =>
    url.includes('/pedidos/43') ? new Response('{}', { status: 404 }) : answer(url, options),
  )
  await abrir('/my-tickets')
  expect([...caixa.querySelectorAll('.stub a')].map((a) => a.getAttribute('href'))).toEqual(['/orders/42'])
  expect(caixa.textContent).toContain('Reserved')
})

const pick = (seat: number) =>
  act(async () => {
    caixa
      .querySelector(`[data-seat="${seat}"]`)!
      .dispatchEvent(new MouseEvent('click', { bubbles: true }))
  })
const field = (id: string) => caixa.querySelector<HTMLSelectElement>(`#${id}`)!
const choose = (id: string, value: string) =>
  act(async () => {
    field(id).value = value
    field(id).dispatchEvent(new Event('change', { bubbles: true }))
  })

test('choosing a seat: taken ones are refused, and the loser picks another with a new key', async () => {
  evento = { ...evento, seated: true }
  pedido = { ...pedido, seat: 5 }
  respostas = [json(409, { code: 'seat_taken' }), json(201, pedido)]
  await abrir('/events/7')
  await receber('resumo', resumo({ seated: true, seats_paid: [1], seats_held: [2] }))
  await digitar('Ana')
  await pick(1)
  expect(field('seat').value).toBe('')
  await clicar('Buy ticket') // nothing chosen: nothing is sent
  expect(envios).toHaveLength(0)

  await pick(4)
  await clicar('Buy seat B2')
  expect(caixa.textContent).toContain('Someone got that seat first')
  await pick(5)
  await clicar('Buy seat B3')
  expect(envios.map((e) => e.corpo.seat)).toEqual([4, 5])
  expect(envios[0]!.chave).not.toBe(envios[1]!.chave)
  expect(caixa.querySelector('.ticket-seat')!.textContent).toBe('Row BSeat 3')
})

test('the fields offer the same choice as the map, and a seat sold meanwhile is given up', async () => {
  evento = { ...evento, seated: true }
  await abrir('/events/7')
  await receber('resumo', resumo({ seated: true, seats_paid: [1, 2, 3] }))
  expect(field('row').options[1]!.disabled).toBe(true) // row A is full
  await choose('row', '1')
  const seat = Number(field('seat').value)
  expect(caixa.querySelector(`[data-seat="${seat}"]`)!.classList).toContain('mine')
  await receber('resumo', resumo({ seated: true, seats_paid: [1, 2, 3], seats_held: [seat] }))
  expect(caixa.textContent).toContain('has just been taken')
  expect(field('row').value).toBe('')
})

test('without an answer, the chosen seat is kept even if the map says it is taken', async () => {
  evento = { ...evento, seated: true }
  respostas = [cair, json(200, { ...pedido, seat: 4 })]
  await abrir('/events/7')
  await receber('resumo', resumo({ seated: true }))
  await digitar('Ana')
  await pick(4)
  await clicar('Buy seat B2')
  // It is taken by her own first try.
  await receber('resumo', resumo({ seated: true, seats_held: [4] }))
  await act(async () => raiz.unmount())
  await abrir('/events/7')
  await receber('resumo', resumo({ seated: true, seats_held: [4] }))
  await clicar('Try again')
  expect(envios.map((e) => e.corpo.seat)).toEqual([4, 4])
  expect(envios[0]!.chave).toBe(envios[1]!.chave)
  expect(caixa.querySelector('h1')!.textContent).toBe('Reserved')
})

test('the live panel marks the seats people chose', async () => {
  await abrir('/live/7')
  await receber('resumo', resumo({ seated: true, seats_paid: [9], seats_held: [2] }))
  const dots = [...caixa.querySelectorAll('.seat')].map((d) => d.getAttribute('class'))
  expect(dots.indexOf('seat paid')).toBe(8)
  expect(dots.indexOf('seat held')).toBe(1)
  expect(dots.filter((d) => d === 'seat')).toHaveLength(8)
})

const section = (id: number, code: string, part: Partial<Section> = {}): Section => ({
  id, code, name: code, price_cents: 5000, capacity: 48, available: 48, per_row: null,
  taken: 0, waiting: 0, ...part,
})
const place = (category: Category, sections: Section[]) => {
  evento = { ...evento, category, sections, price_from: 5000, capacidade: 96, disponiveis: 96 }
  return { category, sections, capacidade: 96, disponiveis: 96 }
}
const area = (id: number) =>
  act(async () => {
    caixa
      .querySelector(`[data-section="${id}"] path`)!
      .dispatchEvent(new MouseEvent('click', { bubbles: true }))
  })

test('concert: the floor has no seats, and a box opens its own seat map', async () => {
  const music = place('music', [
    section(1, 'floor'),
    section(2, 'box-left', { price_cents: 15000, per_row: 8 }),
  ])
  pedido = { ...pedido, section_id: 2, seat: 10 }
  respostas = [json(409, { code: 'seat_taken' }), json(201, pedido)]
  await abrir('/events/7')
  await receber('resumo', resumo(music))
  await digitar('Ana')
  await clicar('Buy ticket') // no section chosen: nothing is sent
  expect(envios).toHaveLength(0)
  await area(1)
  expect(field('seat')).toBeNull()
  expect(caixa.textContent).toContain('Buy ticket for $50')

  await area(2)
  expect(FonteFalsa.abertas.map((f) => f.url)).toEqual(['/api/sections/2/ao-vivo'])
  expect(caixa.textContent).toContain('Loading the seat map')
  await receber('resumo', resumo({ ...music, section_id: 2, seats_taken: [1] }))
  await pick(1)
  expect(field('seat').value).toBe('')
  await pick(9)
  await clicar('Buy seat B1 for $150')
  expect(caixa.textContent).toContain('Someone got that seat first')
  await pick(10)
  await clicar('Buy seat B2 for $150')
  expect(envios.map((e) => e.corpo)).toEqual([
    { comprador: 'Ana', seat: 9, section_id: 2 },
    { comprador: 'Ana', seat: 10, section_id: 2 },
  ])
  expect(caixa.querySelector('.ticket-section')!.textContent).toBe('box-left $150')
  expect(caixa.querySelector('.ticket-seat')!.textContent).toBe('Row BSeat 2')
})

test('a sold-out section leads to its own waitlist, while others are still on sale', async () => {
  const sports = place('sports', [
    section(1, '101', { available: 0, waiting: 3, per_row: 8 }),
    section(2, '102', { per_row: 8 }),
  ])
  respostas = [json(201, { ...pedido, status: 'em_espera', posicao: 4 })]
  await abrir('/events/7')
  await receber('resumo', resumo(sports))
  await digitar('Ana')
  await choose('section', '1')
  await receber('resumo', resumo({ ...sports, section_id: 1, seats_taken: [] }))
  expect(caixa.textContent).toContain('3 ahead of you')
  await clicar('Join the waitlist')
  expect(envios.map((e) => [e.url, e.corpo])).toEqual([
    ['/api/eventos/7/espera', { comprador: 'Ana', section_id: 1 }],
  ])
})

test('without an answer, the section is kept after reloading, with the same key', async () => {
  const music = place('music', [section(1, 'floor'), section(3, 'front-floor')])
  respostas = [cair, json(200, { ...pedido, section_id: 3 })]
  await abrir('/events/7')
  await receber('resumo', resumo(music))
  await digitar('Ana')
  await choose('section', '3')
  await clicar('Buy ticket for $50')
  await act(async () => raiz.unmount())
  await abrir('/events/7')
  expect(field('section').value).toBe('3')
  await clicar('Try again')
  expect(envios[0]!.chave).toBe(envios[1]!.chave)
  expect(envios[1]!.corpo.section_id).toBe(3)
})

test('online has no map, no limit and no choice to make', async () => {
  place('online', [section(5, 'online', { capacity: null, available: null, price_cents: 1990 })])
  evento = { ...evento, capacidade: null, disponiveis: null }
  respostas = [json(201, { ...pedido, section_id: 5 })]
  await abrir('/events/7')
  expect(caixa.querySelector('.venue')).toBeNull()
  expect(field('section')).toBeNull()
  expect(caixa.textContent).toContain('no limit of places')
  await digitar('Ana')
  await clicar('Buy ticket for $19.90')
  expect(envios[0]!.corpo).toEqual({ comprador: 'Ana', section_id: 5 })
})

test('the categories filter the events in the API', async () => {
  const urls: string[] = []
  const list: Evento[] = [
    { ...evento, id: 9, nome: 'Derby', category: 'sports', price_from: 4000 },
    {
      ...evento, id: 8, nome: 'Webinar', category: 'online', capacidade: null,
      disponiveis: null, price_from: 900,
    },
  ]
  vi.stubGlobal('fetch', async (url: string) => {
    urls.push(url)
    const wanted = list.filter((e) => !url.includes('category') || url.includes(e.category!))
    return new Response(JSON.stringify(wanted))
  })
  await abrir('/')
  expect(caixa.textContent).toContain('Sports, from $40')
  expect(caixa.textContent).toContain('No limit of places')
  await clicar('Online')
  expect(urls.at(-1)).toBe('/api/eventos?limite=20&category=online')
  expect([...caixa.querySelectorAll('.wall h2')].map((h) => h.textContent)).toEqual(['Webinar'])
  await clicar('Music')
  expect(caixa.textContent).toContain('No events match')
})
