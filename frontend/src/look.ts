import type { Category } from './tipos'

/**
 * Every event gets its own poster, drawn from its name. The same name always gives the
 * same poster, so it works as the visual identity of the event across the whole site.
 */
export type Motif = 'waves' | 'spotlight' | 'pitch' | 'sun' | 'reel' | 'tiles' | 'screen'
export type Palette = { ground: string; ink: string; shape: string; accent: string }
export type Look = { motif: Motif; palette: Palette; seed: number }

const DARK = '#1a0f24'
/** The ink reads on the ground in all of them: at least 4.5:1, checked by a test. */
export const PALETTES: Palette[] = [
  { ground: '#ff6a45', ink: DARK, shape: '#ffd23f', accent: '#1a0f24' },
  { ground: '#2438d6', ink: '#ffffff', shape: '#ff9ecb', accent: '#ffd23f' },
  { ground: '#ffcf33', ink: DARK, shape: '#e4352b', accent: '#1a0f24' },
  { ground: '#0d6b4f', ink: '#ffffff', shape: '#c8f04b', accent: '#ff9ecb' },
  { ground: '#ffa9cf', ink: DARK, shape: '#2438d6', accent: '#ff5a36' },
  { ground: '#4b1b66', ink: '#ffffff', shape: '#ff6b3d', accent: '#ffcf33' },
]

/** Words that suggest a drawing. Without any of them, the name itself picks one. */
const HINTS: [RegExp, Motif][] = [
  [/orchestra|orquestra|show|band|banda|music|m[uú]sica|concert|jazz|rock|samba|dj/i, 'waves'],
  [/stand-?up|theater|theatre|teatro|pe[cç]a|comedy|com[eé]dia|monologue|mon[oó]logo/i, 'spotlight'],
  [/final|championship|campeonato|\bcup\b|copa|match|jogo|football|soccer|futebol|cl[aá]ssico/i, 'pitch'],
  [/festival|summer|ver[aã]o|winter|inverno|carnival|carnaval|party|festa/i, 'sun'],
  [/mostra|cinema|film|curtas|documentary|document[aá]rio/i, 'reel'],
]
const MOTIFS: Motif[] = ['waves', 'spotlight', 'pitch', 'sun', 'reel', 'tiles']

const BY_CATEGORY: Record<Category, Motif> = {
  talk: 'spotlight',
  sports: 'pitch',
  music: 'waves',
  online: 'screen',
}

/** FNV-1a: small, and spreads similar names well. */
export function hash(text: string): number {
  let value = 0x811c9dc5
  for (const char of text) value = Math.imul(value ^ char.codePointAt(0)!, 0x01000193)
  return value >>> 0
}

export function lookOf(name: string, category?: Category | null): Look {
  const seed = hash(name.trim().toLowerCase())
  return {
    seed,
    palette: PALETTES[seed % PALETTES.length]!,
    motif:
      (category && BY_CATEGORY[category]) ??
      HINTS.find(([words]) => words.test(name))?.[1] ?? MOTIFS[(seed >>> 8) % MOTIFS.length]!,
  }
}
