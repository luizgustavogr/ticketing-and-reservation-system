/** Places the audience in arcs in front of the stage, front row first. */
export type Seat = { x: number; y: number; row: number; number: number }
export const HALL = { width: 1000, height: 520 }
const MAX_SEATS = 600

const ARC = 0.88 // part of the half circle taken by the seats

/** Small events show one dot per ticket. In large ones, each dot is worth several. */
export const seatCount = (capacity: number) => Math.min(capacity, MAX_SEATS)

export function arrange(count: number): Seat[] {
  if (count <= 0) return []
  const rows = Math.max(1, Math.round(Math.sqrt(count / 3.6)))
  const [inner, outer] = [150, 480]
  const radii = Array.from({ length: rows }, (_, i) =>
    rows === 1 ? 300 : inner + ((outer - inner) * i) / (rows - 1),
  )
  const total = radii.reduce((sum, radius) => sum + radius, 0)
  const seats: Seat[] = []
  let covered = 0
  radii.forEach((radius, row) => {
    covered += radius
    // Rounding the running total, not each row, makes the rows add up to the count.
    const inRow = Math.round((count * covered) / total) - seats.length
    for (let i = 0; i < inRow; i++) {
      const angle = Math.PI * (0.06 + (ARC * (i + 0.5)) / inRow)
      seats.push({
        x: HALL.width / 2 - radius * Math.cos(angle),
        y: 20 + radius * Math.sin(angle),
        row,
        number: i + 1,
      })
    }
  })
  return seats
}

/** The largest dot that touches neither the next seat nor the next row. */
export function seatRadius(count: number): number {
  const seats = arrange(count)
  let gap = 52
  for (let i = 1; i < seats.length; i++) {
    const [a, b] = [seats[i - 1]!, seats[i]!]
    if (a.row === b.row) gap = Math.min(gap, Math.hypot(a.x - b.x, a.y - b.y))
  }
  const rows = (seats.at(-1)?.row ?? 0) + 1
  return 0.43 * Math.min(gap, rows > 1 ? 330 / (rows - 1) : gap)
}

/** Seats are numbered from 1, front row first, as the API does. */
export function rowsOf(capacity: number): number[][] {
  const rows: number[][] = []
  arrange(capacity).forEach((seat, i) => (rows[seat.row] ??= []).push(i + 1))
  return rows
}

export const rowLetter = (row: number) => String.fromCharCode(65 + row)

export function seatName(seat: number, capacity: number): string {
  const place = arrange(capacity)[seat - 1]
  return place ? `${rowLetter(place.row)}${place.number}` : `${seat}`
}

/** How many seats each situation takes, from the stage outwards. */
export function occupancy(capacity: number, confirmed: number, reserved: number) {
  const seats = seatCount(capacity)
  const paid = Math.round((seats * confirmed) / capacity)
  return { paid, held: Math.round((seats * (confirmed + reserved)) / capacity) - paid }
}
