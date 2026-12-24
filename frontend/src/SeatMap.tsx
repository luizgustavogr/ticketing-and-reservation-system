import { useEffect, useRef, type MouseEvent } from 'react'
import { rowLetter, rowsOf, type Layout, type Seat } from './seats'

type Choice = {
  layout: Layout
  taken: Set<number>
  chosen: number | null
  disabled: boolean
  onChoose: (seat: number) => void
}

const nameOf = (seat: Seat) => `${rowLetter(seat.row)}${seat.number}`

/**
 * The hall or one section of it, one dot per seat. For mouse and touch only: the fields in SeatFields offer the
 * same choice to keyboards and screen readers, without hundreds of stops along the way.
 */
export function SeatMap({ layout, taken, chosen, disabled, onChoose }: Choice) {
  const { seats, radius, width, height, front } = layout
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    // On small screens the map is wider than the screen: start at the middle.
    const element = box.current
    if (element) element.scrollLeft = (element.scrollWidth - element.clientWidth) / 2
  }, [layout])

  function choose(event: MouseEvent) {
    const seat = Number((event.target as Element).getAttribute('data-seat'))
    if (seat && !disabled && !taken.has(seat)) onChoose(seat)
  }

  return (
    <figure className="seat-map" aria-hidden="true">
      <div className="seat-scroll" ref={box}>
        <svg
          viewBox={`-20 0 ${width + 40} ${height + 10}`}
          style={{ '--dots': (width + 40) / (2 * radius) } as React.CSSProperties}
          onClick={choose}
        >
          <path
            className={front === 'field' ? 'map-stage map-field' : 'map-stage'}
            d="M-115 0 H115 L90 74 Q0 98 -90 74 Z"
            transform={`translate(${width / 2} 0)`}
          />
          <text className="map-stage-name" x={width / 2} y={50}>
            {front}
          </text>
          {seats.map((seat, i) => {
            const id = i + 1
            const mine = id === chosen
            return (
              <circle
                key={id}
                data-seat={id}
                className={mine ? 'pick mine' : taken.has(id) ? 'pick taken' : 'pick'}
                cx={seat.x}
                cy={seat.y}
                r={mine ? radius * 1.25 : radius}
              >
                <title>{`${nameOf(seat)}${taken.has(id) && !mine ? ', taken' : ''}`}</title>
              </circle>
            )
          })}
        </svg>
      </div>
      <figcaption>
        <span className="key">Free</span>
        <span className="key taken">Taken</span>
        <span className="key mine">Yours</span>
      </figcaption>
    </figure>
  )
}

export function SeatFields({ layout, taken, chosen, disabled, onChoose }: Choice) {
  const { seats } = layout
  const rows = rowsOf(seats)
  const row = chosen === null ? null : seats[chosen - 1]!.row
  // Your own seat stays in the list even if the map says it is taken: it may be by you.
  const free = rows.map((ids) => ids.filter((id) => id === chosen || !taken.has(id)))

  function chooseRow(index: number) {
    const [ids, all] = [free[index]!, rows[index]!]
    const middle = (all[0]! + all.at(-1)!) / 2
    onChoose(ids.reduce((a, b) => (Math.abs(b - middle) < Math.abs(a - middle) ? b : a)))
  }

  return (
    <div className="seat-fields">
      <p>
        <label htmlFor="row">Row</label>
        <select
          id="row"
          required
          disabled={disabled}
          value={row ?? ''}
          onChange={(e) => chooseRow(Number(e.target.value))}
        >
          <option value="" disabled>
            Choose
          </option>
          {free.map((ids, i) => (
            <option key={i} value={i} disabled={!ids.length}>
              {rowLetter(i)}: {ids.length || 'none'} free
            </option>
          ))}
        </select>
      </p>
      <p>
        <label htmlFor="seat">Seat</label>
        <select
          id="seat"
          required
          disabled={disabled || row === null}
          value={chosen ?? ''}
          onChange={(e) => onChoose(Number(e.target.value))}
        >
          <option value="" disabled>
            Choose
          </option>
          {row !== null &&
            free[row]!.map((id) => (
              <option key={id} value={id}>
                {seats[id - 1]!.number}
              </option>
            ))}
        </select>
      </p>
    </div>
  )
}
