import { hash } from './look'

/** Decorative: the order number is written right below it. */
export function Barcode({ order, valid }: { order: number; valid: boolean }) {
  let x = 0
  const bars = []
  for (let i = 0; i < 40; i++) {
    const roll = hash(`${order}:${i}`)
    const width = 1 + (roll % 4)
    bars.push(<rect key={i} x={x} y={0} width={width} height={40} />)
    x += width + 1 + ((roll >>> 4) % 3)
  }
  return (
    <svg
      className={valid ? 'barcode' : 'barcode barcode-void'}
      viewBox={`0 0 ${x} 40`}
      preserveAspectRatio="none"
      aria-hidden="true"
    >
      {bars}
    </svg>
  )
}

const VISIBLE = 14

/** People ahead of you, one dot each. The exact position is written next to it. */
export function Line({ position }: { position: number }) {
  const ahead = Math.min(position - 1, VISIBLE)
  return (
    <span className="line" aria-hidden="true">
      {position - 1 > VISIBLE && <b>+{position - 1 - VISIBLE}</b>}
      {Array.from({ length: ahead }, (_, i) => (
        <i key={i} />
      ))}
      <i className="you" />
    </span>
  )
}
