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
export function rowsOf(seats: Seat[]): number[][] {
  const rows: number[][] = []
  seats.forEach((seat, i) => (rows[seat.row] ??= []).push(i + 1))
  return rows
}

export const rowLetter = (row: number) => String.fromCharCode(65 + row)

/** Row and number of a seat, in a section or in an event without sections. */
export function seatPlace(seat: number, capacity: number | null, perRow?: number | null) {
  if (perRow) return { row: Math.floor((seat - 1) / perRow), number: ((seat - 1) % perRow) + 1 }
  return arrange(capacity ?? 0)[seat - 1]
}

export function seatName(seat: number, capacity: number | null, perRow?: number | null): string {
  const place = seatPlace(seat, capacity, perRow)
  return place ? `${rowLetter(place.row)}${place.number}` : `${seat}`
}

/** What the map and the fields need to know about a group of seats. */
export type Layout = { seats: Seat[]; radius: number; width: number; height: number; front: string }

export const hallLayout = (capacity: number): Layout => ({
  seats: arrange(capacity),
  radius: seatRadius(capacity),
  width: HALL.width,
  height: HALL.height,
  front: 'stage',
})

/** One section: straight rows that bend slightly around what everyone came to see. */
export function blockLayout(capacity: number, perRow: number, front: string): Layout {
  const gap = Math.min(62, 960 / perRow)
  const width = Math.max(760, perRow * gap)
  const bend = 26
  const seats = Array.from({ length: capacity }, (_, i) => {
    const [row, column] = [Math.floor(i / perRow), i % perRow]
    const side = (column - (perRow - 1) / 2) / (perRow / 2)
    return {
      x: width / 2 + (column - (perRow - 1) / 2) * gap,
      y: 140 + row * gap + bend * (1 - side * side),
      row,
      number: column + 1,
    }
  })
  const rows = Math.ceil(capacity / perRow)
  return { seats, radius: gap * 0.4, width, height: 140 + bend + rows * gap, front }
}

/** How many seats each situation takes, from the stage outwards. */
export function occupancy(capacity: number, confirmed: number, reserved: number) {
  const seats = seatCount(capacity)
  const paid = Math.round((seats * confirmed) / capacity)
  return { paid, held: Math.round((seats * (confirmed + reserved)) / capacity) - paid }
}
