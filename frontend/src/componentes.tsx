import { Link } from 'react-router-dom'
import type { Conexao } from './ganchos'

const formato = new Intl.NumberFormat('pt-BR')
export const numero = (valor: number) => formato.format(valor)

export function SinalDaConexao({ conexao }: { conexao: Conexao }) {
  const texto = {
    conectando: 'Conectando…',
    aberta: 'Ao vivo',
    reconectando: 'Sem conexão. Reconectando…',
    encerrada: 'Atualização encerrada',
  }[conexao]
  return (
    <p className={`conexao conexao-${conexao}`} role="status">
      {texto}
    </p>
  )
}

/** How much of the event is taken. The numbers are always written next to it. */
export function Meter({ capacity, available }: { capacity: number; available: number }) {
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
        Ver eventos
      </Link>
    </section>
  )
}
