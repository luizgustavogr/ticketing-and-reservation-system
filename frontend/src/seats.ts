/** Places the audience in arcs in front of the stage, front row first. */
export type Seat = { x: number; y: number }
export const HALL = { width: 1000, height: 520 }
const MAX_SEATS = 600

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
  for (const radius of radii) {
    covered += radius
    // Rounding the running total, not each row, makes the rows add up to the count.
    const inRow = Math.round((count * covered) / total) - seats.length
    for (let i = 0; i < inRow; i++) {
      const angle = Math.PI * (0.06 + (0.88 * (i + 0.5)) / inRow)
      seats.push({
        x: HALL.width / 2 - radius * Math.cos(angle),
        y: 20 + radius * Math.sin(angle),
      })
    }
  }
  return seats
}

/** How many seats each situation takes, from the stage outwards. */
export function occupancy(capacity: number, confirmed: number, reserved: number) {
  const seats = seatCount(capacity)
  const paid = Math.round((seats * confirmed) / capacity)
  return { paid, held: Math.round((seats * (confirmed + reserved)) / capacity) - paid }
}
