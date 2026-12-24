import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { buscarEvento, ErroDaApi, pedirIngresso } from '../api'
import { AvisoDePagina, Meter, numero, SinalDaConexao } from '../componentes'
import { useAoVivo, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
import { SeatFields, SeatMap } from '../SeatMap'
import { seatName } from '../seats'
import { gravar, ler, tentativaPendente, type Acao } from '../tentativas'
import type { Evento, Resumo } from '../tipos'

export function TelaEvento({ id }: { id: number }) {
  const navegar = useNavigate()
  const { dados: resumo, conexao } = useAoVivo<Resumo>(`/api/eventos/${id}/ao-vivo`, 'resumo')
  const [evento, setEvento] = useState<Evento | null>(null)
  const [naoExiste, setNaoExiste] = useState(false)

  // Uma tentativa sem resposta sobrevive à página recarregada. Ela pode ter
  // funcionado, então a tela insiste nela antes de oferecer outra coisa.
  const [incerta, setIncerta] = useState<Acao | null>(
    () => (['compras', 'espera'] as const).find((a) => tentativaPendente(a, id)) ?? null,
  )
  const [comprador, setComprador] = useState(
    () => (incerta && tentativaPendente(incerta, id)?.comprador) || ler('comprador') || '',
  )
  const [seat, setSeat] = useState<number | null>(
    () => (incerta && tentativaPendente(incerta, id)?.seat) || null,
  )
  const [aviso, setAviso] = useState<string | null>(
    incerta && 'Your last try got no answer.',
  )
  const [respostaDaApi, setRespostaDaApi] = useState<Acao | null>(null)
  const [enviando, setEnviando] = useState(false)

  useEffect(() => {
    const controle = new AbortController()
    buscarEvento(id, controle.signal)
      .then(setEvento)
      .catch((erro: unknown) => {
        if (erro instanceof ErroDaApi && erro.status === 404) setNaoExiste(true)
      })
    return () => controle.abort()
  }, [id])

  const atual = resumo ?? evento
  const disponiveis = atual?.disponiveis
  // A resposta da API vale mais que o número na tela, até o número mudar.
  useEffect(() => setRespostaDaApi(null), [disponiveis])
  useTitulo(atual?.nome ?? `Event ${id}`)

  const taken = useMemo(
    () => new Set(resumo && [...resumo.seats_paid, ...resumo.seats_held]),
    [resumo],
  )
  // Someone was faster. Without an answer to the last try, though, it may be your own order.
  const lost = seat !== null && taken.has(seat) && !enviando && !incerta
  useEffect(() => {
    if (!lost) return
    setAviso(`Seat ${seatName(seat, atual!.capacidade)} has just been taken. Choose another one.`)
    setSeat(null)
  }, [lost])

  if (naoExiste) {
    return <AvisoDePagina titulo="Event not found" texto="It may have been removed." />
  }

  const acao: Acao = incerta ?? respostaDaApi ?? (disponiveis === 0 ? 'espera' : 'compras')
  const esgotado = disponiveis === 0
  const picking = !!atual?.seated && acao === 'compras'

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const nome = comprador.trim()
    if (!nome || enviando || (picking && seat === null)) return
    gravar('comprador', nome)
    setEnviando(true)
    setAviso(null)
    const resultado = await pedirIngresso(acao, id, nome, picking ? seat : null)
    if (resultado.tipo === 'pedido') return navegar(`/orders/${resultado.pedido.pedido_id}`)
    setEnviando(false)
    setIncerta(resultado.tipo === 'incerto' ? acao : null)
    switch (resultado.tipo) {
      case 'esgotado':
        setRespostaDaApi('espera')
        return setAviso('Tickets sold out before your order. You were not charged.')
      case 'seat-taken':
        setSeat(null)
        return setAviso('Someone got that seat first. You were not charged. Choose another one.')
      case 'ha-ingressos':
        setRespostaDaApi('compras')
        return setAviso('A ticket has just come back. You can buy it now.')
      default:
        return setAviso(resultado.mensagem)
    }
  }

  const rotulo = enviando
    ? 'Sending…'
    : incerta
      ? 'Try again'
      : acao === 'compras'
        ? picking && seat
          ? `Buy seat ${seatName(seat, atual.capacidade)}`
          : 'Buy ticket'
        : 'Join the waitlist'

  const choice = atual && {
    capacity: atual.capacidade,
    taken,
    chosen: seat,
    disabled: enviando,
    onChoose: (next: number) => {
      setSeat(next)
      if (!incerta) setAviso(null)
    },
  }

  return (
    <article className="event" style={posterColors(atual?.nome ?? '')}>
      <div className="event-poster">
        <h1>{atual?.nome ?? 'Loading…'}</h1>
        {atual && !picking && <PosterArt name={atual.nome} />}
        {picking &&
          (resumo ? <SeatMap {...choice!} /> : <p className="map-wait">Loading the seat map…</p>)}
        {esgotado && <span className="strip">Sold out</span>}
      </div>

      <form className="event-buy" onSubmit={enviar}>
        <SinalDaConexao conexao={conexao} />
        <p className="estoque">
          <strong>{disponiveis === undefined ? '–' : numero(disponiveis)}</strong>
          <span>
            {disponiveis === 1 ? 'ticket available' : 'tickets available'}
            {atual && ` of ${numero(atual.capacidade)}`}
          </span>
        </p>
        {atual && <Meter capacity={atual.capacidade} available={atual.disponiveis} />}
        <h2>{acao === 'compras' ? 'Your ticket' : 'Waitlist'}</h2>
        {picking && <SeatFields {...choice!} disabled={enviando || !resumo} />}
        {atual && !atual.seated && acao === 'compras' && (
          <p>General admission, without numbered seats.</p>
        )}
        {acao === 'espera' && (
          <p>
            {!!atual?.em_espera && `${numero(atual.em_espera)} ahead of you right now. `}
            If a ticket comes back and it is your turn, it is reserved and the (simulated) payment
            is made automatically. You can leave while you wait.
            {atual?.seated && ' You get the best seat free at that moment.'}
          </p>
        )}
        <label htmlFor="comprador">Buyer name</label>
        <input
          id="comprador"
          value={comprador}
          onChange={(e) => setComprador(e.target.value)}
          required
          maxLength={100}
          autoComplete="name"
          disabled={enviando}
        />
        <p role="alert" className="aviso">
          {aviso}
        </p>
        {incerta && !enviando && (
          <p className="nota">
            Trying again is safe: if the first order worked, you get the same ticket. Changing the
            name{picking && ' or the seat'} starts another order.
          </p>
        )}
        <button className="botao" disabled={enviando || !atual}>
          {rotulo}
        </button>
        {acao === 'compras' && (
          <p className="nota">
            {picking && 'Choosing a seat does not hold it: whoever buys first gets it. '}
            The ticket stays reserved for you during the (simulated) payment. You are never asked
            for card details.
          </p>
        )}
        <Link className="ligacao" to={`/live/${id}`}>
          Watch the sale live
        </Link>
      </form>
    </article>
  )
}
