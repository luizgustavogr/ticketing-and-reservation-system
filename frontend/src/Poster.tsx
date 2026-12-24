import type { CSSProperties, ReactNode } from 'react'
import { lookOf, type Look } from './look'
import type { Category } from './tipos'

/** Colors of the event as CSS variables, for any block that wears them. */
export function posterColors(name: string): CSSProperties {
  const { ground, ink, shape, accent } = lookOf(name).palette
  return {
    '--ground': ground,
    '--poster-ink': ink,
    '--shape': shape,
    '--accent': accent,
  } as CSSProperties
}

const range = (count: number) => Array.from({ length: count }, (_, i) => i)

/** All drawings fill a 300 x 220 box and grow from its bottom edge. */
const DRAWINGS: Record<Look['motif'], (seed: number) => ReactNode> = {
  waves: (seed) => {
    const x = 200 + (seed % 40)
    return range(7).map((i) => (
      <circle
        key={i}
        cx={x}
        cy={220}
        r={200 - i * 28}
        fill={i % 2 ? 'var(--ground)' : i === 4 ? 'var(--accent)' : 'var(--shape)'}
      />
    ))
  },
  spotlight: (seed) => {
    const x = 70 + (seed % 160)
    return (
      <>
        <path d={`M${300 - x} 12 L${x - 85} 200 H${x + 85} Z`} fill="var(--shape)" />
        <circle cx={300 - x} cy={18} r={16} fill="var(--accent)" />
        <ellipse cx={x} cy={200} rx={85} ry={20} fill="var(--accent)" />
        <path
          d={`M${x} 200 V110 M${x - 22} 204 L${x} 188 L${x + 22} 204`}
          stroke="var(--ground)"
          strokeWidth={7}
          fill="none"
        />
        <rect x={x - 11} y={78} width={22} height={40} rx={11} fill="var(--ground)" />
      </>
    )
  },
  pitch: () => (
    <>
      <path d="M40 30 H260 L330 220 H-30 Z" fill="var(--shape)" />
      <g stroke="var(--ground)" strokeWidth={6} fill="none">
        <path d="M12 106 H288" />
        <ellipse cx={150} cy={106} rx={52} ry={26} />
        <path d="M78 220 L92 172 H208 L222 220" />
      </g>
      <circle cx={150} cy={106} r={13} fill="var(--accent)" />
    </>
  ),
  sun: (seed) => (
    <>
      {range(18).map((i) => (
        <path
          key={i}
          d="M150 220 L132 15 H168 Z"
          transform={`rotate(${i * 20 + (seed % 20)} 150 220)`}
          fill="var(--shape)"
        />
      ))}
      <circle cx={150} cy={220} r={92} fill="var(--accent)" />
      <circle cx={150} cy={220} r={58} fill="var(--ground)" />
    </>
  ),
  reel: (seed) => (
    <>
      <circle cx={150} cy={130} r={122} fill="var(--shape)" />
      <g transform={`rotate(${seed % 72} 150 130)`}>
        {range(5).map((i) => (
          <circle
            key={i}
            cx={150}
            cy={62}
            r={29}
            transform={`rotate(${i * 72} 150 130)`}
            fill={i ? 'var(--ground)' : 'var(--accent)'}
          />
        ))}
      </g>
      <circle cx={150} cy={130} r={14} fill="var(--ground)" />
    </>
  ),
  screen: (seed) => (
    <>
      <rect x={55} y={62} width={190} height={118} rx={9} fill="var(--accent)" />
      <rect x={65} y={72} width={170} height={98} rx={3} fill="var(--shape)" />
      <path d="M126 180 H174 L186 220 H114 Z" fill="var(--accent)" />
      <path
        d="M132 94 L176 121 L132 148 Z"
        fill="var(--ground)"
        transform={`rotate(${(seed % 3) * 4 - 4} 150 121)`}
      />
    </>
  ),
  tiles: (seed) =>
    range(12).map((i) => {
      const turn = ((seed >>> i) % 4) * 90
      const [x, y] = [(i % 4) * 75, Math.floor(i / 4) * 75 - 5]
      return (
        <path
          key={i}
          d="M0 0 H75 A75 75 0 0 1 0 75 Z"
          transform={`translate(${x} ${y}) rotate(${turn} 37.5 37.5)`}
          fill={(seed >>> (i + 6)) % 3 ? 'var(--shape)' : 'var(--accent)'}
        />
      )
    }),
}

/** Only the drawing: it adds nothing for screen readers. */
export function PosterArt({ name, category }: { name: string; category?: Category | null }) {
  const { motif, seed } = lookOf(name, category)
  return (
    <svg
      className="poster-art"
      viewBox="0 0 300 220"
      preserveAspectRatio="xMidYMax slice"
      aria-hidden="true"
    >
      {DRAWINGS[motif](seed)}
    </svg>
  )
}
