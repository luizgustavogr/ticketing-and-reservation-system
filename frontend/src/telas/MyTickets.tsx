import { useState } from 'react'
import { Link } from 'react-router-dom'
import { buscarEvento, buscarPedido } from '../api'
import { useRepetir, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
import { seatName } from '../seats'
import { myOrders } from '../tentativas'
import { holdsTicket, NOME_DO_STATUS, type Evento, type Pedido } from '../tipos'

const LIMIT = 20
type Ticket = { order: Pedido; event: Evento }

function placeText(order: Pedido, event: Evento) {
  const section = event.sections?.find((s) => s.id === order.section_id)
  const seat =
    order.seat && holdsTicket(order.status)
      ? `, seat ${seatName(order.seat, event.capacidade, section?.per_row)}`
      : ''
  return `${section ? `, ${section.name}` : ''}${seat}`
}

export function MyTickets() {
  const [ids] = useState(() => myOrders().slice(0, LIMIT))
  const [tickets, setTickets] = useState<Ticket[] | null>(ids.length ? null : [])
  const [failed, setFailed] = useState(false)
  useTitulo('My tickets')

  useRepetir(
    async (signal) => {
      if (!ids.length) return
      // One order that no longer exists must not hide the others.
      const answers = await Promise.allSettled(
        ids.map(async (id) => {
          const { pedido } = await buscarPedido(id, signal)
          return { order: pedido, event: await buscarEvento(pedido.evento_id, signal) }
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
      <h1>My tickets</h1>
      <p className="nota">Orders made in this browser tab. There is no login yet.</p>
      <p role="status" className={failed ? 'aviso' : 'so-leitor'}>
        {failed && 'Could not load your orders. Trying again in a few seconds.'}
      </p>
      {tickets === null && !failed && <p className="vazio">Loading your orders…</p>}
      {tickets?.length === 0 && (
        <div className="aviso-pagina">
          <p>You have not ordered any tickets here yet.</p>
          <Link className="botao" to="/">
            See events
          </Link>
        </div>
      )}
      {!!tickets?.length && (
        <ul className="stubs">
          {tickets.map(({ order, event }) => (
            <li key={order.pedido_id} className="stub" style={posterColors(event.nome)}>
              <div className="stub-art">
                <PosterArt name={event.nome} category={event.category} />
              </div>
              <div>
                <h2>
                  <Link to={`/orders/${order.pedido_id}`}>{event.nome}</Link>
                </h2>
                <p>
                  Order {order.pedido_id}
                  {placeText(order, event)}:{' '}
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
