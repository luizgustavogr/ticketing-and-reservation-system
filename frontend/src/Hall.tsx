import { memo, useMemo } from 'react'
import { numero } from './componentes'
import { usePace } from './pace'
import { arrange, HALL, occupancy, seatCount } from './seats'
import type { Resumo } from './tipos'
import { VenueMap } from './VenueMap'

const KINDS = { p: 'seat paid', h: 'seat held', f: 'seat' }

/** One letter per dot, as a string, so that nothing is drawn again when nothing changed. */
function dotKinds(summary: Resumo): string {
  const capacity = summary.capacidade ?? 0
  const count = seatCount(capacity)
  if (summary.seated) {
    const dots = Array<string>(count).fill('f')
    for (const seat of summary.seats_held) dots[seat - 1] = 'h'
    for (const seat of summary.seats_paid) dots[seat - 1] = 'p'
    return dots.join('')
  }
  const { paid, held } = occupancy(capacity, summary.confirmados, summary.reservados)
  return 'p'.repeat(paid) + 'h'.repeat(held) + 'f'.repeat(Math.max(0, count - paid - held))
}

const Dots = memo(function Dots({ kinds }: { kinds: string }) {
  const count = kinds.length
  const seats = useMemo(() => arrange(count), [count])
  const radius = Math.min(13, 190 / Math.sqrt(count))
  return seats.map((seat, i) => (
    <circle
      key={i}
      className={KINDS[kinds[i] as keyof typeof KINDS]}
      cx={seat.x}
      cy={seat.y}
      r={radius}
    />
  ))
})

/** The audience: the seats people chose or, without seats, filling up from the stage. The legend carries the exact numbers. */
export function Hall({ summary }: { summary: Resumo }) {
  const { confirmados, reservados, disponiveis, category, sections } = summary
  const capacidade = summary.capacidade ?? 0
  const count = seatCount(capacidade)
  const legend = [
    { kind: 'paid', name: 'Confirmed', value: confirmados },
    { kind: 'held', name: 'Reserved, paying', value: reservados },
    ...(disponiveis === null ? [] : [{ kind: 'free', name: 'Available', value: disponiveis }]),
  ]
  return (
    <figure className="hall">
      {category && category !== 'online' && <VenueMap category={category} sections={sections} />}
      {!category && (
      <svg viewBox={`0 0 ${HALL.width} ${HALL.height}`} aria-hidden="true">
        <path className="stage" d="M385 0 H615 L590 74 Q500 98 410 74 Z" />
        <text className="stage-name" x={HALL.width / 2} y={50}>
          stage
        </text>
        <Dots kinds={dotKinds(summary)} />
      </svg>
      )}
      <figcaption>
        <dl className="legend">
          {legend.map((item) => (
            <div key={item.kind}>
              <dt>
                <span className={`swatch ${item.kind}`} aria-hidden="true" />
                {item.name}
              </dt>
              <dd>{numero(item.value)}</dd>
            </div>
          ))}
        </dl>
        {category && category !== 'online' && (
          <p className="note">Each part shows how much of it is taken.</p>
        )}
        {!category && count < capacidade && (
          <p className="note">Each dot is worth about {numero(Math.round(capacidade / count))} tickets.</p>
        )}
      </figcaption>
    </figure>
  )
}

export function Pace({ summary }: { summary: Resumo | null }) {
  const bars = usePace(summary ? summary.confirmados + summary.reservados : undefined)
  const peak = Math.max(...bars)
  return (
    <section className="pace">
      <h2>Sales pace</h2>
      <p>
        <strong>{numero(Math.round(bars.at(-1)!))}</strong> per second
        {peak > 0 && <span className="note"> · peak of {numero(Math.round(peak))}</span>}
      </p>
      <div className="bars" aria-hidden="true">
        {bars.map((value, i) => (
          <span key={i} title={`${bars.length - 1 - i} s ago: ${numero(Math.round(value))} per second`}>
            <i style={{ height: `${peak ? (100 * value) / peak : 0}%` }} />
          </span>
        ))}
      </div>
      <p className="note">Last minute, since this screen was opened.</p>
    </section>
  )
}
