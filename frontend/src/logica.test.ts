import { expect, test } from 'vitest'
import { interpretar } from './api'
import { diferencaDoRelogio, formatarTempo, segundosRestantes } from './contagem'

test.each([
  ['compras', 201, 'pedido'],
  ['compras', 200, 'pedido'],
  ['compras', 409, 'esgotado'],
  ['espera', 409, 'ha-ingressos'],
  ['compras', 503, 'incerto'],
  ['compras', 502, 'incerto'],
  ['compras', 429, 'incerto'],
  ['espera', 404, 'erro'],
  ['espera', 422, 'erro'],
] as const)('%s com status %i vira %s', (acao, status, tipo) => {
  expect(interpretar(acao, status, {}).tipo).toBe(tipo)
})

test('422 mostra o detalhe em texto ou em lista', () => {
  const lista = { detail: [{ msg: 'campo obrigatório' }, { msg: 'muito longo' }] }
  expect(interpretar('compras', 422, lista)).toMatchObject({
    mensagem: expect.stringContaining('campo obrigatório; muito longo'),
  })
  expect(interpretar('compras', 422, { detail: 'chave já usada' })).toMatchObject({
    mensagem: expect.stringContaining('chave já usada'),
  })
})

test('a contagem arredonda para cima, corrige o relógio e nunca fica negativa', () => {
  const agora = Date.parse('2026-01-01T12:00:00Z')
  expect(segundosRestantes('2026-01-01T12:01:04.200Z', agora)).toBe(65)
  expect(segundosRestantes('2026-01-01T11:59:00Z', agora)).toBe(0)
  expect(segundosRestantes('inválido', agora)).toBe(0)
  expect(formatarTempo(65)).toBe('1:05')
  expect(diferencaDoRelogio('Thu, 01 Jan 2026 12:00:10 GMT', agora)).toBe(10_000)
  expect(diferencaDoRelogio(null, agora)).toBe(0)
})
