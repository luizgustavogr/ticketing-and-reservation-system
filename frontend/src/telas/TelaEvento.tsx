import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { buscarEvento, ErroDaApi, pedirIngresso } from '../api'
import { AvisoDePagina, Meter, numero, price, SinalDaConexao } from '../componentes'
import { useAoVivo, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
import { SeatFields, SeatMap } from '../SeatMap'
import { blockLayout, hallLayout, seatName } from '../seats'
import { gravar, ler, tentativaPendente, type Acao } from '../tentativas'
import type { Evento, Resumo } from '../tipos'
import { SectionField, VenueMap } from '../VenueMap'
import { CATEGORIES } from '../venues'

export function TelaEvento({ id }: { id: number }) {
  const navegar = useNavigate()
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
  const [sectionId, setSectionId] = useState<number | null>(
    () => (incerta && tentativaPendente(incerta, id)?.section) || null,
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

  // The seats of one section come together with everything else, in a single connection:
  // the browser allows only a few per site, shared by all tabs.
  const following = evento?.sections?.find((s) => s.id === sectionId && s.per_row)
  const { dados: resumo, conexao } = useAoVivo<Resumo>(
    following ? `/api/sections/${following.id}/ao-vivo` : `/api/eventos/${id}/ao-vivo`,
    'resumo',
  )
  // Changing the connection takes a moment. Meanwhile, the last numbers are still good.
  const last = useRef<Resumo | null>(null)
  if (resumo) last.current = resumo

  const atual = resumo ?? last.current ?? evento
  const sections = atual?.sections ?? []
  const only = sections.length === 1 ? sections[0] : undefined
  const section = sections.find((s) => s.id === sectionId) ?? only
  const sectioned = sections.length > 0
  const disponiveis = section ? section.available : atual?.disponiveis
  const capacity = section ? section.capacity : (atual?.capacidade ?? null)
  const perRow = section?.per_row ?? null
  // A resposta da API vale mais que o número na tela, até o número mudar.
  useEffect(() => setRespostaDaApi(null), [disponiveis, sectionId])
  useTitulo(atual?.nome ?? `Event ${id}`)

  const taken = useMemo(
    () =>
      new Set(resumo && (resumo.seats_taken ?? [...resumo.seats_paid, ...resumo.seats_held])),
    [resumo],
  )
  const seatsKnown = !!resumo && (!following || resumo.section_id === following.id)
  // Someone was faster. Without an answer to the last try, though, it may be your own order.
  const lost = seat !== null && taken.has(seat) && !enviando && !incerta
  useEffect(() => {
    if (!lost) return
    setAviso(`Seat ${seatName(seat, capacity, perRow)} has just been taken. Choose another one.`)
    setSeat(null)
  }, [lost])

  const waiting = section ? section.waiting : atual?.em_espera
  const acao: Acao = incerta ?? respostaDaApi ?? (disponiveis === 0 ? 'espera' : 'compras')
  const esgotado = disponiveis === 0
  const picking = (section ? !!perRow : !!atual?.seated) && acao === 'compras'
  const category = atual?.category
  const layout = useMemo(() => {
    if (!picking || !capacity) return null
    const front = category ? CATEGORIES[category].front : ''
    return perRow ? blockLayout(capacity, perRow, front) : hallLayout(capacity)
  }, [picking, capacity, perRow, category])

  if (naoExiste) {
    return <AvisoDePagina titulo="Event not found" texto="It may have been removed." />
  }

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const nome = comprador.trim()
    if (!nome || enviando || (picking && seat === null) || (sectioned && !section)) return
    gravar('comprador', nome)
    setEnviando(true)
    setAviso(null)
    const resultado = await pedirIngresso(acao, id, nome, picking ? seat : null, section?.id ?? null)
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

  const cost = section ? ` for ${price(section.price_cents)}` : ''
  const rotulo = enviando
    ? 'Sending…'
    : incerta
      ? 'Try again'
      : acao === 'compras'
        ? picking && seat
          ? `Buy seat ${seatName(seat, capacity, perRow)}${cost}`
          : `Buy ticket${cost}`
        : 'Join the waitlist'

  function chooseSection(next: number | null) {
    setSectionId(next)
    setSeat(null)
    if (!incerta) setAviso(null)
  }

  const choice = layout && {
    layout,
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
        {section && !only && picking && (
          <p className="map-path">
            <button type="button" onClick={() => chooseSection(null)}>
              Back to the whole {category && CATEGORIES[category].place}
            </button>
            <strong>{section.name}</strong>
          </p>
        )}
        {choice &&
          (seatsKnown ? (
            <SeatMap {...choice} />
          ) : (
            <p className="map-wait">Loading the seat map…</p>
          ))}
        {atual && !choice && (category && !only ? (
          <VenueMap
            category={category}
            sections={sections}
            chosen={section?.id}
            onChoose={enviando ? () => {} : chooseSection}
          />
        ) : (
          <PosterArt name={atual.nome} category={category} />
        ))}
        {esgotado && !sectioned && <span className="strip">Sold out</span>}
      </div>

      <form className="event-buy" onSubmit={enviar}>
        <SinalDaConexao conexao={conexao} />
        <p className="estoque">
          {disponiveis === null && section ? (
            <>
              <strong>{price(section.price_cents)}</strong>
              <span>Watch online, with no limit of places</span>
            </>
          ) : (
            <>
              <strong>{disponiveis == null ? '–' : numero(disponiveis)}</strong>
              <span>
                {disponiveis === 1 ? 'ticket available' : 'tickets available'}
                {capacity !== null && ` of ${numero(capacity)}`}
                {section && ` in ${section.name}`}
              </span>
            </>
          )}
        </p>
        {atual && <Meter capacity={capacity} available={disponiveis ?? null} />}
        <h2>{acao === 'compras' ? 'Your ticket' : 'Waitlist'}</h2>
        {sectioned && !only && (
          <SectionField
            sections={sections}
            chosen={section?.id ?? null}
            disabled={enviando}
            onChoose={chooseSection}
          />
        )}
        {choice && <SeatFields {...choice} disabled={enviando || !seatsKnown} />}
        {section && !perRow && !only && acao === 'compras' && (
          <p>Standing area, without numbered seats.</p>
        )}
        {atual && !sectioned && !atual.seated && acao === 'compras' && (
          <p>General admission, without numbered seats.</p>
        )}
        {acao === 'espera' && (
          <p>
            {!!waiting && `${numero(waiting)} ahead of you right now. `}
            If a ticket comes back and it is your turn, it is reserved and the (simulated) payment
            is made automatically. You can leave while you wait.
            {(perRow || atual?.seated) && ' You get the best seat free at that moment.'}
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
            name{picking ? ' or the seat' : sectioned && ' or the section'} starts another order.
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
