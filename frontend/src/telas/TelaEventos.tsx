import { useState } from 'react'
import { Link } from 'react-router-dom'
import { listarEventos } from '../api'
import { Meter, numero } from '../componentes'
import { useRepetir, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
import type { Evento } from '../tipos'

const FILTERS = [
  { name: 'All', keep: () => true },
  { name: 'On sale', keep: (e: Evento) => e.disponiveis > 0 },
  { name: 'Waitlist', keep: (e: Evento) => e.disponiveis === 0 },
]

/** The newest still on sale. The API lists the newest first. */
export const pickFeatured = (events: Evento[]): Evento | undefined =>
  events.find((e) => e.disponiveis > 0) ?? events[0]

function state(e: Evento) {
  if (e.disponiveis === 0) {
    return e.em_espera ? `${numero(e.em_espera)} on the waitlist` : 'Waitlist open'
  }
  const left = `${numero(e.disponiveis)} of ${numero(e.capacidade)}`
  return e.disponiveis <= e.capacidade * 0.1 ? `Last tickets: ${left}` : `${left} available${e.seated ? ', choose your seat' : ''}`
}

function Featured({ event }: { event: Evento }) {
  const soldOut = event.disponiveis === 0
  return (
    <section className="featured" style={posterColors(event.nome)} aria-labelledby="featured">
      <div className="featured-text">
        <p className="kicker">{soldOut ? 'Sold out, waitlist open' : 'Just announced'}</p>
        <h2 id="featured">{event.nome}</h2>
        <p className="featured-count">
          <strong>{numero(event.disponiveis)}</strong>
          <span>
            {event.disponiveis === 1 ? 'ticket' : 'tickets'}
            <br />
            of {numero(event.capacidade)}
          </span>
        </p>
        <div className="actions">
          <Link className="botao" to={`/events/${event.id}`}>
            {soldOut ? 'Join the waitlist' : 'Get your ticket'}
          </Link>
          <Link to={`/live/${event.id}`}>Watch the sale live</Link>
        </div>
      </div>
      <PosterArt name={event.nome} />
    </section>
  )
}

export function TelaEventos() {
  const [eventos, setEventos] = useState<Evento[] | null>(null)
  const [falhou, setFalhou] = useState(false)
  const [search, setSearch] = useState('')
  const [filter, setFilter] = useState(0)
  useTitulo('Events')

  useRepetir(
    async (signal) => {
      try {
        setEventos(await listarEventos(20, signal))
        setFalhou(false)
      } catch {
        if (!signal.aborted) setFalhou(true)
      }
    },
    5000,
    true,
  )

  const featured = eventos && pickFeatured(eventos)
  const wanted = search.trim().toLowerCase()
  const shown = eventos?.filter(
    (e) => FILTERS[filter]!.keep(e) && e.nome.toLowerCase().includes(wanted),
  )

  return (
    <>
      {featured && <Featured event={featured} />}
      <div className="list-top">
        <h1>Now showing</h1>
        {!!eventos?.length && (
          <div className="filters">
            <div role="group" aria-label="Show">
              {FILTERS.map((f, i) => (
                <button key={f.name} aria-pressed={i === filter} onClick={() => setFilter(i)}>
                  {f.name}
                </button>
              ))}
            </div>
            <input
              type="search"
              aria-label="Search events"
              placeholder="Search events"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        )}
      </div>
      <p role="status" className={falhou ? 'aviso' : 'so-leitor'}>
        {falhou && 'Could not update the list. Trying again in a few seconds.'}
      </p>
      {eventos === null && !falhou && <p className="vazio">Loading events…</p>}
      {eventos?.length === 0 && (
        <p className="vazio">No events yet. Create one through the API or run a load test.</p>
      )}
      {!!eventos?.length && !shown?.length && (
        <p className="vazio">No events match your search.</p>
      )}
      {!!shown?.length && (
        <ul className="wall">
          {shown.map((e) => (
            <li key={e.id} style={posterColors(e.nome)}>
              <div className="poster">
                <h2>
                  <Link to={`/events/${e.id}`}>{e.nome}</Link>
                </h2>
                <PosterArt name={e.nome} />
                {e.disponiveis === 0 && <span className="strip">Sold out</span>}
              </div>
              <Meter capacity={e.capacidade} available={e.disponiveis} />
              <p className="poster-state">{state(e)}</p>
            </li>
          ))}
        </ul>
      )}
    </>
  )
}
