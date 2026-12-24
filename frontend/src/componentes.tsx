import { Link } from 'react-router-dom'
import type { Conexao } from './ganchos'

const formato = new Intl.NumberFormat('en-US')
export const numero = (valor: number) => formato.format(valor)

export const price = (cents: number) =>
  `$${(cents / 100).toLocaleString('en-US', { minimumFractionDigits: cents % 100 ? 2 : 0 })}`

export function SinalDaConexao({ conexao }: { conexao: Conexao }) {
  const texto = {
    conectando: 'Connecting…',
    aberta: 'Live',
    reconectando: 'Connection lost. Reconnecting…',
    encerrada: 'Updates ended',
  }[conexao]
  return (
    <p className={`conexao conexao-${conexao}`} role="status">
      {texto}
    </p>
  )
}

/** How much of the event is taken. The numbers are always written next to it. */
export function Meter({
  capacity,
  available,
}: {
  capacity: number | null
  available: number | null
}) {
  if (capacity === null || available === null) return null
  return (
    <span className="meter" aria-hidden="true">
      <i style={{ width: `${(100 * (capacity - available)) / capacity}%` }} />
    </span>
  )
}

export function AvisoDePagina({ titulo, texto }: { titulo: string; texto: string }) {
  return (
    <section className="aviso-pagina">
      <h1>{titulo}</h1>
      <p>{texto}</p>
      <Link className="botao" to="/">
        See events
      </Link>
    </section>
  )
}
