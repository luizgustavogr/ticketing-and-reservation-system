/** Segundos que faltam, sem nunca ficar negativo. */
export function segundosRestantes(expiraEm: string, agora: number): number {
  const falta = Math.ceil((Date.parse(expiraEm) - agora) / 1000)
  return Number.isFinite(falta) ? Math.max(0, falta) : 0
}

export function formatarTempo(segundos: number): string {
  return `${Math.floor(segundos / 60)}:${String(segundos % 60).padStart(2, '0')}`
}

/** Diferença entre o relógio do servidor e o daqui, pelo cabeçalho Date. */
export function diferencaDoRelogio(cabecalhoDate: string | null, agora: number): number {
  const servidor = Date.parse(cabecalhoDate ?? '')
  return Number.isNaN(servidor) ? 0 : servidor - agora
}
