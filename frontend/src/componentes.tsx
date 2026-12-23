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

/** Rolo de ingressos: a capacidade dividida por situação. */
export function Rolo(props: {
  capacidade: number
  confirmados: number
  reservados: number
  disponiveis: number
}) {
  const partes = [
    { classe: 'confirmados', nome: 'Confirmados', valor: props.confirmados },
    { classe: 'reservados', nome: 'Reservados', valor: props.reservados },
    { classe: 'disponiveis', nome: 'Disponíveis', valor: props.disponiveis },
  ]
  return (
    <div className="rolo">
      <div className="rolo-fita" aria-hidden="true">
        {partes.map((p) => (
          <span
            key={p.classe}
            className={`rolo-parte ${p.classe}`}
            style={{ width: `${(100 * p.valor) / props.capacidade}%` }}
          />
        ))}
      </div>
      <dl className="rolo-legenda">
        {partes.map((p) => (
          <div key={p.classe}>
            <dt>
              <span className={`amostra ${p.classe}`} aria-hidden="true" />
              {p.nome}
            </dt>
            <dd>{numero(p.valor)}</dd>
          </div>
        ))}
      </dl>
    </div>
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
