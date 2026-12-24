import { useMemo, type MouseEvent } from 'react'
import { numero, price } from './componentes'
import type { Category, Section } from './tipos'
import { shapeOf, tiersOf, VENUE } from './venues'

const range = (count: number) => Array.from({ length: count }, (_, i) => i)

function Field() {
  return (
    <g className="field">
      <rect x={300} y={235} width={400} height={250} rx={6} fill="#2f8a4c" />
      {range(5).map((i) => (
        <rect key={i} x={300 + i * 80} y={235} width={40} height={250} fill="#379a57" />
      ))}
      <g className="field-lines">
        <path d="M316 251 H684 V469 H316 Z M500 251 V469" />
        <path d="M316 304 H370 V416 H316 M684 304 H630 V416 H684" />
        <path d="M316 334 H338 V386 H316 M684 334 H662 V386 H684" />
        <path d="M370 340 A32 32 0 0 1 370 380 M630 340 A32 32 0 0 0 630 380" />
        <path d="M316 343 H306 V377 H316 M684 343 H694 V377 H684" />
        <circle cx={500} cy={360} r={36} />
      </g>
      {[500, 352, 648].map((x) => (
        <circle key={x} cx={x} cy={360} r={3.5} fill="#fff" />
      ))}
    </g>
  )
}

function Stage() {
  return (
    <g>
      {[330, 415, 500, 585, 670].map((x, i) => (
        <path
          key={x}
          className="beam"
          d={`M${x} 26 L${x + (i - 2) * 45 - 48} 215 H${x + (i - 2) * 45 + 48} Z`}
        />
      ))}
      <path className="venue-solid" d="M290 40 H710 V150 H555 V200 H445 V150 H290 Z" />
      <path className="truss" d="M280 26 H720 M280 12 H720 M280 12 V26 M720 12 V26" />
      {[330, 415, 500, 585, 670].map((x) => (
        <circle key={x} className="lamp" cx={x} cy={26} r={8} />
      ))}
      {[232, 726].map((x) => (
        <g key={x}>
          <rect className="venue-solid" x={x} y={60} width={42} height={92} rx={5} />
          {[84, 124].map((y) => (
            <circle key={y} className="venue-hole" cx={x + 21} cy={y} r={12} />
          ))}
        </g>
      ))}
      <text className="venue-front" x={500} y={118}>
        stage
      </text>
    </g>
  )
}

function Lectern() {
  return (
    <g>
      <path className="venue-solid" d="M230 24 H770 V46 H230 Z" />
      <text className="venue-note" x={500} y={80}>
        screen
      </text>
      <path className="venue-solid" d="M270 105 H730 L690 215 Q500 262 310 215 Z" />
      <path className="venue-hole" d="M610 140 h52 l-8 34 h-36 Z" />
      <circle className="venue-hole" cx={636} cy={124} r={11} />
      <text className="venue-front" x={450} y={184}>
        stage
      </text>
    </g>
  )
}

const FRONTS: Partial<Record<Category, () => React.ReactNode>> = {
  sports: Field,
  music: Stage,
  talk: Lectern,
}

/** People standing: a loose grid, the same every time. */
function Crowd({ code }: { code: string }) {
  const [top, count] = code === 'floor' ? [388, 9] : [242, 6]
  return range(count * 24).map((i) => {
    const [row, column] = [Math.floor(i / 24), i % 24]
    return (
      <circle
        key={i}
        className="person"
        cx={280 + column * 19 + ((i * 7) % 5) + (row % 2) * 6}
        cy={top + row * 19.5 + ((i * 11) % 7)}
        r={4.5}
      />
    )
  })
}

type Props = {
  category: Category
  sections: Section[]
  chosen?: number | null
  /** Without it, the map only shows how full each section is. */
  onChoose?: (id: number) => void
}

/**
 * The place seen from above. For mouse and touch only: SectionField offers the same
 * choice to keyboards and screen readers.
 */
export function VenueMap({ category, sections, chosen, onChoose }: Props) {
  const tiers = tiersOf(sections)
  const Front = FRONTS[category]
  const codes = sections.map((s) => s.code).join()
  const shapes = useMemo(
    () => new Map(codes.split(',').map((code) => [code, shapeOf(category, code)])),
    [category, codes],
  )

  function choose(event: MouseEvent) {
    const id = (event.target as Element).closest('[data-section]')?.getAttribute('data-section')
    if (id) onChoose?.(Number(id))
  }

  return (
    <figure className={onChoose ? 'venue' : 'venue venue-live'} aria-hidden="true">
      <svg viewBox={`0 0 ${VENUE.width} ${VENUE.height}`} onClick={choose}>
        {Front && <Front />}
        {sections.map((s) => {
          const shape = shapes.get(s.code)
          if (!shape) return null
          const full = s.available === 0
          const share = s.capacity ? s.taken / s.capacity : 0
          const narrow = s.code === 'box-left' || s.code === 'box-right'
          const [x, y] = shape.label
          const wide = category !== 'sports'
          const detail = onChoose
            ? full
              ? 'sold out'
              : price(s.price_cents)
            : `${Math.floor(share * 100)}%`
          const kind = s.id === chosen ? 'chosen' : full && onChoose ? 'full' : ''
          return (
            <g
              key={s.id}
              data-section={s.id}
              className={`area ${kind}`}
              style={
                { '--tier': tiers.indexOf(s.price_cents), '--share': share } as React.CSSProperties
              }
            >
              <title>
                {`${s.name}: ${onChoose ? `${price(s.price_cents)}, ` : ''}${numero(s.available ?? 0)} of ${numero(s.capacity ?? 0)} available`}
              </title>
              <path className="area-shape" d={shape.path} />
              {shape.rows.map((d) => (
                <path key={d} className="area-row" d={d} />
              ))}
              {category === 'music' && s.per_row === null && <Crowd code={s.code} />}
              {wide ? (
                <>
                  <rect className="area-plate" x={x - (narrow ? 72 : 88)} y={y - 29} width={narrow ? 144 : 176} height={60} rx={10} />
                  <text className="area-name" x={x} y={y - 4}>
                    {s.name}
                  </text>
                  <text className="area-price" x={x} y={y + 20}>
                    {detail}
                  </text>
                </>
              ) : (
                <>
                  <rect className="area-plate" x={x - 27} y={y - 17} width={54} height={34} rx={8} />
                  <text className="area-name" x={x} y={y + 8}>
                    {onChoose ? s.code : detail}
                  </text>
                </>
              )}
            </g>
          )
        })}
      </svg>
      {onChoose && (
        <figcaption>
          {tiers.map((cents, i) => (
            <span key={cents} className="tier" style={{ '--tier': i } as React.CSSProperties}>
              {price(cents)}
            </span>
          ))}
          {sections.some((s) => s.available === 0) && <span className="tier full">Sold out</span>}
        </figcaption>
      )}
    </figure>
  )
}

export function SectionField({
  sections,
  chosen,
  disabled,
  onChoose,
}: {
  sections: Section[]
  chosen: number | null
  disabled: boolean
  onChoose: (id: number) => void
}) {
  return (
    <>
      <label htmlFor="section">Section</label>
      <select
        id="section"
        required
        disabled={disabled}
        value={chosen ?? ''}
        onChange={(e) => onChoose(Number(e.target.value))}
      >
        <option value="" disabled>
          Choose on the map or here
        </option>
        {sections.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}, {price(s.price_cents)}:{' '}
            {s.available === 0 ? 'sold out, join the waitlist' : `${numero(s.available ?? 0)} left`}
          </option>
        ))}
      </select>
    </>
  )
}
