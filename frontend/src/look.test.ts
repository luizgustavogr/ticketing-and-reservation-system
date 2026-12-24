import { expect, test } from 'vitest'
import { perSecond, WINDOW } from './pace'
import { lookOf, PALETTES } from './look'
import { arrange, HALL, occupancy, rowsOf, seatCount, seatName, seatRadius } from './seats'

const luminance = (hex: string) => {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!
}

test('poster text is readable in every palette', () => {
  for (const { ground, ink } of PALETTES) {
    const [low, high] = [luminance(ground), luminance(ink)].sort((a, b) => a - b)
    expect((high! + 0.05) / (low! + 0.05), ground).toBeGreaterThanOrEqual(4.5)
  }
})

test('the same event always gets the same poster', () => {
  expect(lookOf('Orchestra in the square')).toEqual(lookOf(' orchestra in the square '))
  expect(lookOf('Championship final').motif).toBe('pitch')
  expect(lookOf('Festa de verão').motif).toBe('sun')
  expect(lookOf('')).toBeDefined()
})

test('every seat is inside the hall, and the rows add up', () => {
  for (const count of [0, 1, 2, 3, 40, 150, 599, 600]) {
    const seats = arrange(count)
    expect(seats).toHaveLength(count)
    for (const { x, y } of seats) {
      expect(x > 0 && x < HALL.width && y > 0 && y < HALL.height).toBe(true)
    }
  }
})

test('a sold-out event fills every seat', () => {
  for (const capacity of [1, 7, 600, 5000]) {
    const { paid, held } = occupancy(capacity, capacity - 1, 1)
    expect(paid + held).toBe(seatCount(capacity))
  }
})

test('the pace ignores returned tickets and spreads a gap over its seconds', () => {
  const samples = [
    { second: 100, sold: 0 },
    { second: 101, sold: 30 },
    { second: 102, sold: 28 },
    { second: 104, sold: 48 },
  ]
  expect(perSecond(samples, 104).slice(-4)).toEqual([30, 0, 10, 10])
  expect(perSecond([], 104)).toHaveLength(WINDOW)
})

test('every seat has its own name, and dots never touch', () => {
  for (const capacity of [1, 2, 10, 60, 347, 600]) {
    const names = Array.from({ length: capacity }, (_, i) => seatName(i + 1, capacity))
    expect(new Set(names).size).toBe(capacity)
    expect(names.every((name) => /^[A-Z][1-9]\d*$/.test(name))).toBe(true)
    expect(rowsOf(capacity).flat()).toHaveLength(capacity)
    const [seats, radius] = [arrange(capacity), seatRadius(capacity)]
    for (const [i, a] of seats.entries()) {
      for (const b of seats.slice(i + 1)) {
        expect(Math.hypot(a.x - b.x, a.y - b.y)).toBeGreaterThan(2 * radius)
      }
    }
  }
})
