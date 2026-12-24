import type { Category, Section } from './tipos'

/**
 * Where each section is drawn, seen from above, in a 1000 x 720 box.
 * The codes come from app/venues.py.
 */
export type Shape = { path: string; label: [number, number]; rows: string[] }
export const VENUE = { width: 1000, height: 720 }

export const CATEGORIES: Record<Category, { name: string; place: string; front: string }> = {
  talk: { name: 'Talks', place: 'auditorium', front: 'screen' },
  sports: { name: 'Sports', place: 'stadium', front: 'field' },
  music: { name: 'Music', place: 'concert hall', front: 'stage' },
  online: { name: 'Online', place: 'online event', front: '' },
}

const point = (cx: number, cy: number, rx: number, ry: number, degrees: number) => {
  const angle = (degrees * Math.PI) / 180
  return [cx + rx * Math.cos(angle), cy + ry * Math.sin(angle)] as const
}
const text = (p: readonly [number, number]) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`

/** Part of a ring between two ellipses, with its rows. Angles in degrees, clockwise. */
function ringPart(
  center: [number, number],
  inner: [number, number],
  outer: [number, number],
  from: number,
  to: number,
  rows: number,
): Shape {
  const at = (share: number, angle: number) =>
    point(
      ...center,
      inner[0] + (outer[0] - inner[0]) * share,
      inner[1] + (outer[1] - inner[1]) * share,
      angle,
    )
  const arc = (share: number, a: number, b: number) => {
    const rx = inner[0] + (outer[0] - inner[0]) * share
    const ry = inner[1] + (outer[1] - inner[1]) * share
    return `A${rx.toFixed(1)} ${ry.toFixed(1)} 0 0 ${b > a ? 1 : 0} ${text(at(share, b))}`
  }
  const margin = (to - from) * 0.06
  return {
    path: `M${text(at(0, from))} ${arc(0, from, to)} L${text(at(1, to))} ${arc(1, to, from)} Z`,
    label: [...at(0.5, (from + to) / 2)],
    rows: Array.from({ length: rows }, (_, i) => {
      const share = (i + 0.5) / rows
      return `M${text(at(share, from + margin))} ${arc(share, from + margin, to - margin)}`
    }),
  }
}

function stadium(code: string): Shape {
  const upper = code.startsWith('2')
  const middle = -90 + 30 * (Number(code.slice(1)) - 1)
  return ringPart(
    [500, 360],
    upper ? [386, 272] : [272, 182],
    upper ? [492, 352] : [374, 262],
    middle - 14.2,
    middle + 14.2,
    upper ? 6 : 5,
  )
}

const rectangle = (x: number, y: number, width: number, height: number, rows: number): Shape => ({
  path: `M${x} ${y} h${width} v${height} h${-width} Z`,
  label: [x + width / 2, y + height / 2],
  rows: Array.from({ length: rows }, (_, i) => {
    const line = x + ((i + 0.5) * width) / rows
    return `M${line.toFixed(1)} ${y + 14} V${y + height - 14}`
  }),
})

const CONCERT: Record<string, Shape> = {
  'front-floor': { path: 'M265 225 H735 V355 H265 Z', label: [500, 290], rows: [] },
  floor: { path: 'M265 370 H735 V560 Q500 610 265 560 Z', label: [500, 475], rows: [] },
  'box-left': rectangle(80, 225, 150, 335, 6),
  'box-right': rectangle(770, 225, 150, 335, 6),
  'box-center': {
    path: 'M190 590 Q500 655 810 590 V665 Q500 735 190 665 Z',
    label: [500, 662],
    rows: [608, 626, 644, 662].map((y) => `M206 ${y} Q500 ${y + 64} 794 ${y}`),
  },
}

const AUDITORIUM: Record<string, [number, number, number]> = {
  front: [430, 512, 3],
  middle: [530, 654, 5],
  back: [672, 846, 7],
}

export function shapeOf(category: Category, code: string): Shape | undefined {
  if (category === 'sports') return /^[12]\d\d$/.test(code) ? stadium(code) : undefined
  if (category === 'music') return CONCERT[code]
  const rows = category === 'talk' ? AUDITORIUM[code] : undefined
  // Rows of a talk curve around the speaker, far above the drawing.
  if (!rows) return undefined
  const [near, far, count] = rows
  return ringPart([500, -150], [near, near], [far, far], 90 + 31, 90 - 31, count)
}

/** Distinct prices, cheapest first: each one gets its own tone on the map. */
export const tiersOf = (sections: Section[]) =>
  [...new Set(sections.map((s) => s.price_cents))].sort((a, b) => a - b)
