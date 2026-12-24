import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { buscarEvento, buscarPedido, desistir, ErroDaApi } from '../api'
import { AvisoDePagina, numero, price, SinalDaConexao } from '../componentes'
import { formatarTempo, segundosRestantes } from '../contagem'
import { Barcode, Line } from '../Ticket'
import { useAgora, useAoVivo, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
import { rowLetter, seatPlace } from '../seats'
import { chaveDoPedido } from '../tentativas'
import { ehFinal, holdsTicket, NOME_DO_STATUS, type Evento, type Pedido, type Status } from '../tipos'

const EXPLICACAO: Record<Status, string> = {
  em_espera: 'When a ticket comes back and it is your turn, it will be reserved for you.',
  reservado: 'The ticket is set aside for you. Your payment is being processed.',
  confirmado: 'Payment approved. The ticket is yours.',
  recusado: 'The payment was declined and the ticket went back on sale.',
  expirado: 'Time ran out before the payment finished. If you were charged, you will be refunded.',
  desistiu: 'You left the waitlist and were not charged.',
}

export function TelaPedido({ id }: { id: number }) {
  const [inicial, setInicial] = useState<Pedido | null>(null)
  const [event, setEvent] = useState<Evento | null>(null)
  const [diferenca, setDiferenca] = useState(0)
  const [naoExiste, setNaoExiste] = useState(false)
  const [desistido, setDesistido] = useState<Pedido | null>(null)
  const [saindo, setSaindo] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const { dados, conexao } = useAoVivo<Pedido>(
    naoExiste || desistido ? null : `/api/pedidos/${id}/ao-vivo`,
    'pedido',
    (p) => ehFinal(p.status),
  )

  useEffect(() => {
    const controle = new AbortController()
    buscarPedido(id, controle.signal)
      .then((resposta) => {
        setInicial(resposta.pedido)
        setDiferenca(resposta.diferenca)
      })
      .catch((falha: unknown) => {
        if (falha instanceof ErroDaApi && falha.status === 404) setNaoExiste(true)
      })
    return () => controle.abort()
  }, [id])

  const pedido = desistido ?? dados ?? inicial
  const status = pedido?.status
  const eventId = pedido?.evento_id
  useEffect(() => {
    if (eventId === undefined) return
    const control = new AbortController()
    // Name, drawing and seat: without them, everything else still works.
    buscarEvento(eventId, control.signal)
      .then(setEvent)
      .catch(() => {})
    return () => control.abort()
  }, [eventId])

  const eventName = event?.nome ?? ''
  const section = event?.sections?.find((s) => s.id === pedido?.section_id)
  const seat =
    event && pedido?.seat && holdsTicket(pedido.status)
      ? seatPlace(pedido.seat, event.capacidade, section?.per_row)
      : undefined
  const agora = useAgora(status === 'reservado')
  const titulo = status ? NOME_DO_STATUS[status] : 'Loading…'
  useTitulo(`${titulo}: order ${id}`)

  if (naoExiste) {
    return <AvisoDePagina titulo="Order not found" texto="Check the order number." />
  }

  const chave = chaveDoPedido(id)
  const restantes =
    status === 'reservado' && pedido?.expira_em
      ? segundosRestantes(pedido.expira_em, agora + diferenca)
      : null

  async function sair() {
    if (!chave) return
    setSaindo(true)
    setErro(null)
    try {
      setDesistido(await desistir(id, chave))
    } catch (falha) {
      setErro(
        falha instanceof ErroDaApi && falha.status === 409
          ? 'You are no longer on the waitlist: your order has changed.'
          : 'Could not leave the waitlist. Try again.',
      )
    }
    setSaindo(false)
  }

  return (
    <article
      className={`ingresso pedido pedido-${status ?? 'carregando'}`}
      style={posterColors(eventName)}
    >
      <div className="ingresso-corpo">
        <p className="ticket-event">{eventName || `Order ${id}`}</p>
        {eventName && <PosterArt name={eventName} category={event?.category} />}
      </div>
      <div className="ticket-state">
        <div role="status">
          <h1>{titulo}</h1>
          {status && <p>{EXPLICACAO[status]}</p>}
        </div>
        {status === 'em_espera' && pedido?.posicao != null && (
          <p className="estoque">
            <strong>#{numero(pedido.posicao)}</strong>
            <Line position={pedido.posicao} />
            <span>{pedido.posicao === 1 ? 'You are next in line' : 'Your place in line'}</span>
          </p>
        )}
        {restantes !== null && (
          <p className="estoque">
            <strong role="timer">{formatarTempo(restantes)}</strong>
            <span>{restantes > 0 ? 'until your reservation expires' : 'Time is up, waiting for confirmation'}</span>
          </p>
        )}
        {status && !ehFinal(status) && <SinalDaConexao conexao={conexao} />}
      </div>
      <div className="ingresso-canhoto">
        {section && (
          <p className="ticket-section">
            <strong>{section.name}</strong> {price(section.price_cents)}
          </p>
        )}
        {seat && (
          <p className="ticket-seat">
            <span>
              Row <strong>{rowLetter(seat.row)}</strong>
            </span>
            <span>
              Seat <strong>{seat.number}</strong>
            </span>
          </p>
        )}
        <Barcode order={id} valid={status === 'confirmado'} />
        <p className="pedido-numero">Order {id}</p>
        <p role="alert" className="aviso">
          {erro}
        </p>
        {status === 'em_espera' && chave && (
          <button className="botao botao-contorno" onClick={sair} disabled={saindo}>
            {saindo ? 'Leaving…' : 'Leave the waitlist'}
          </button>
        )}
        {status === 'em_espera' && !chave && (
          <p className="nota">You can only leave from the browser tab where you ordered.</p>
        )}
        {status && ehFinal(status) && status !== 'confirmado' && pedido && (
          <Link className="botao" to={`/events/${pedido.evento_id}`}>
            Try again
          </Link>
        )}
        {pedido && (
          <Link className="ligacao" to={`/live/${pedido.evento_id}`}>
            Watch the sale live
          </Link>
        )}
        <Link className="ligacao" to="/">
          See other events
        </Link>
      </div>
    </article>
  )
}
