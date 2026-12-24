import { memo, useMemo } from 'react'
import { numero } from './componentes'
import { usePace } from './pace'
import { arrange, HALL, occupancy, seatCount } from './seats'
import type { Resumo } from './tipos'

const Dots = memo(function Dots(props: { count: number; paid: number; held: number }) {
  const seats = useMemo(() => arrange(props.count), [props.count])
  const radius = Math.min(13, 190 / Math.sqrt(props.count))
  return seats.map((seat, i) => (
    <circle
      key={i}
      className={i < props.paid ? 'seat paid' : i < props.paid + props.held ? 'seat held' : 'seat'}
      cx={seat.x}
      cy={seat.y}
      r={radius}
    />
  ))
})

/** The audience filling up, from the stage outwards. The legend carries the exact numbers. */
export function Hall({ summary }: { summary: Resumo }) {
  const { capacidade, confirmados, reservados, disponiveis } = summary
  const count = seatCount(capacidade)
  const { paid, held } = occupancy(capacidade, confirmados, reservados)
  const legend = [
    { kind: 'paid', name: 'Confirmados', value: confirmados },
    { kind: 'held', name: 'Reservados, pagando', value: reservados },
    { kind: 'free', name: 'Disponíveis', value: disponiveis },
  ]
  return (
    <figure className="hall">
      <svg viewBox={`0 0 ${HALL.width} ${HALL.height}`} aria-hidden="true">
        <path className="stage" d="M385 0 H615 L590 74 Q500 98 410 74 Z" />
        <text className="stage-name" x={HALL.width / 2} y={50}>
          palco
        </text>
        <Dots count={count} paid={paid} held={held} />
      </svg>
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
        {count < capacidade && (
          <p className="note">Cada ponto vale cerca de {numero(Math.round(capacidade / count))} ingressos.</p>
        )}
      </figcaption>
    </figure>
  )
}

export function Pace({ summary }: { summary: Resumo | null }) {
  const bars = usePace(summary ? summary.capacidade - summary.disponiveis : undefined)
  const peak = Math.max(...bars)
  return (
    <section className="pace">
      <h2>Ritmo da venda</h2>
      <p>
        <strong>{numero(Math.round(bars.at(-1)!))}</strong> por segundo
        {peak > 0 && <span className="note"> · pico de {numero(Math.round(peak))}</span>}
      </p>
      <div className="bars" aria-hidden="true">
        {bars.map((value, i) => (
          <span key={i} title={`há ${bars.length - 1 - i} s: ${numero(Math.round(value))} por segundo`}>
            <i style={{ height: `${peak ? (100 * value) / peak : 0}%` }} />
          </span>
        ))}
      </div>
      <p className="note">Último minuto, desde que esta tela foi aberta.</p>
    </section>
  )
}
