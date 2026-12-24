// Espelha docs/api.md.
export type Status = 'em_espera' | 'reservado' | 'confirmado' | 'recusado' | 'expirado' | 'desistiu'

export type Category = 'talk' | 'sports' | 'music' | 'online'

export type Section = {
  id: number
  code: string
  name: string
  price_cents: number
  /** Both null when there is no limit. */
  capacity: number | null
  available: number | null
  /** Null without numbered seats. */
  per_row: number | null
  taken: number
  waiting: number
}

export type Evento = {
  id: number
  nome: string
  /** Null in older events, which have no sections. */
  category: Category | null
  /** Both null when there is no limit. */
  capacidade: number | null
  disponiveis: number | null
  seated: boolean
  price_from: number | null
  /** Not in the list of events. */
  sections?: Section[]
  em_espera: number
}

export type Pedido = {
  pedido_id: number
  evento_id: number
  status: Status
  expira_em: string | null
  section_id: number | null
  seat: number | null
  posicao: number | null
}

export type Resumo = {
  evento_id: number
  nome: string
  category: Category | null
  capacidade: number | null
  disponiveis: number | null
  seated: boolean
  sections: Section[]
  /** Only when following a section. */
  section_id?: number
  seats_taken?: number[]
  seats_paid: number[]
  seats_held: number[]
  reservados: number
  confirmados: number
  recusados: number
  expirados: number
  em_espera: number
  desistencias: number
  ultimos: { pedido_id: number; status: Status }[]
}

export const NOME_DO_STATUS: Record<Status, string> = {
  em_espera: 'On the waitlist',
  reservado: 'Reserved',
  confirmado: 'Confirmed',
  recusado: 'Declined',
  expirado: 'Expired',
  desistiu: 'Left the waitlist',
}

export const ehFinal = (status: Status) => status !== 'em_espera' && status !== 'reservado'

export const holdsTicket = (status: Status) => status === 'reservado' || status === 'confirmado'
