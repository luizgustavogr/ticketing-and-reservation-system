import { useEffect, useRef, useState } from 'react'

export const WINDOW = 60 // seconds shown on the chart
export type Sample = { second: number; sold: number }

/** Tickets taken in each of the last seconds. Returned tickets do not count as negative. */
export function perSecond(samples: Sample[], now: number): number[] {
  const bars = Array<number>(WINDOW).fill(0)
  for (let i = 1; i < samples.length; i++) {
    const [before, after] = [samples[i - 1]!, samples[i]!]
    const gap = after.second - before.second
    // After a dropped connection, spreads the sales over the seconds nobody saw.
    for (let s = before.second + 1; s <= after.second; s++) {
      const position = WINDOW - 1 - (now - s)
      if (position >= 0) bars[position] = Math.max(0, after.sold - before.sold) / gap
    }
  }
  return bars
}

export function usePace(sold: number | undefined): number[] {
  const latest = useRef(sold)
  latest.current = sold
  const samples = useRef<Sample[]>([])
  const [bars, setBars] = useState<number[]>(() => perSecond([], 0))
  useEffect(() => {
    const clock = setInterval(() => {
      if (latest.current === undefined) return
      const second = Math.floor(Date.now() / 1000)
      if (samples.current.at(-1)?.second === second) return
      samples.current = [...samples.current, { second, sold: latest.current }].slice(-WINDOW - 1)
      setBars(perSecond(samples.current, second))
    }, 1000)
    return () => clearInterval(clock)
  }, [])
  return bars
}
