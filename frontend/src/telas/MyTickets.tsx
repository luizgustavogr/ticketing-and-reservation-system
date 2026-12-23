import { useState } from 'react'
import { Link } from 'react-router-dom'
import { buscarEvento, buscarPedido } from '../api'
import { useRepetir, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
import { myOrders } from '../tentativas'
import { NOME_DO_STATUS, type Pedido } from '../tipos'

const LIMIT = 20
type Ticket = { order: Pedido; name: string }

export function MyTickets() {
  const [ids] = useState(() => myOrders().slice(0, LIMIT))
  const [tickets, setTickets] = useState<Ticket[] | null>(ids.length ? null : [])
  const [failed, setFailed] = useState(false)
  useTitulo('Meus ingressos')

  useRepetir(
    async (signal) => {
      if (!ids.length) return
      // One order that no longer exists must not hide the others.
      const answers = await Promise.allSettled(
        ids.map(async (id) => {
          const { pedido } = await buscarPedido(id, signal)
          return { order: pedido, name: (await buscarEvento(pedido.evento_id, signal)).nome }
        }),
      )
      if (signal.aborted) return
      const found = answers.flatMap((a) => (a.status === 'fulfilled' ? [a.value] : []))
      setFailed(!found.length)
      if (found.length) setTickets(found)
    },
    5000,
    true,
  )

  return (
    <section>
      <h1>Meus ingressos</h1>
      <p className="nota">Os pedidos feitos nesta aba do navegador. Ainda não há login.</p>
      <p role="status" className={failed ? 'aviso' : 'so-leitor'}>
        {failed && 'Não foi possível buscar seus pedidos. Uma nova tentativa será feita em segundos.'}
      </p>
      {tickets === null && !failed && <p className="vazio">Buscando seus pedidos…</p>}
      {tickets?.length === 0 && (
        <div className="aviso-pagina">
          <p>Você ainda não pediu nenhum ingresso aqui.</p>
          <Link className="botao" to="/">
            Ver eventos
          </Link>
        </div>
      )}
      {!!tickets?.length && (
        <ul className="stubs">
          {tickets.map(({ order, name }) => (
            <li key={order.pedido_id} className="stub" style={posterColors(name)}>
              <div className="stub-art">
                <PosterArt name={name} />
              </div>
              <div>
                <h2>
                  <Link to={`/pedidos/${order.pedido_id}`}>{name}</Link>
                </h2>
                <p>
                  Pedido {order.pedido_id}:{' '}
                  <span className={`marca-status ${order.status}`}>{NOME_DO_STATUS[order.status]}</span>
                </p>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
