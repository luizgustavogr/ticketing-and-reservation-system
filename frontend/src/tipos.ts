// Espelha docs/api.md.
export type Status = 'em_espera' | 'reservado' | 'confirmado' | 'recusado' | 'expirado' | 'desistiu'

export type Evento = {
  id: number
  nome: string
  capacidade: number
  disponiveis: number
  seated: boolean
  em_espera: number
}

export type Pedido = {
  pedido_id: number
  evento_id: number
  status: Status
  expira_em: string | null
  seat: number | null
  posicao: number | null
}

export type Resumo = {
  evento_id: number
  nome: string
  capacidade: number
  disponiveis: number
  seated: boolean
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
