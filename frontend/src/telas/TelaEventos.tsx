import { useState } from 'react'
import { Link } from 'react-router-dom'
import { listarEventos } from '../api'
import { Meter, numero } from '../componentes'
import { useRepetir, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
import type { Evento } from '../tipos'

const FILTERS = [
  { name: 'Todos', keep: () => true },
  { name: 'À venda', keep: (e: Evento) => e.disponiveis > 0 },
  { name: 'Lista de espera', keep: (e: Evento) => e.disponiveis === 0 },
]

/** The newest still on sale. The API lists the newest first. */
export const pickFeatured = (events: Evento[]): Evento | undefined =>
  events.find((e) => e.disponiveis > 0) ?? events[0]

function state(e: Evento) {
  if (e.disponiveis === 0) {
    return e.em_espera ? `${numero(e.em_espera)} na lista de espera` : 'Lista de espera aberta'
  }
  const left = `${numero(e.disponiveis)} de ${numero(e.capacidade)}`
  return e.disponiveis <= e.capacidade * 0.1 ? `Últimos ingressos: ${left}` : `${left} disponíveis`
}

function Featured({ event }: { event: Evento }) {
  const soldOut = event.disponiveis === 0
  return (
    <section className="featured" style={posterColors(event.nome)} aria-labelledby="featured">
      <div className="featured-text">
        <p className="kicker">{soldOut ? 'Esgotado, com lista de espera' : 'Acabou de entrar em cartaz'}</p>
        <h2 id="featured">{event.nome}</h2>
        <p className="featured-count">
          <strong>{numero(event.disponiveis)}</strong>
          <span>
            {event.disponiveis === 1 ? 'ingresso' : 'ingressos'}
            <br />
            de {numero(event.capacidade)}
          </span>
        </p>
        <div className="actions">
          <Link className="botao" to={`/eventos/${event.id}`}>
            {soldOut ? 'Entrar na espera' : 'Garantir ingresso'}
          </Link>
          <Link to={`/ao-vivo/${event.id}`}>Ver a venda ao vivo</Link>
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
  useTitulo('Eventos')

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
  const wanted = search.trim().toLocaleLowerCase('pt-BR')
  const shown = eventos?.filter(
    (e) => FILTERS[filter]!.keep(e) && e.nome.toLocaleLowerCase('pt-BR').includes(wanted),
  )

  return (
    <>
      {featured && <Featured event={featured} />}
      <div className="list-top">
        <h1>Em cartaz</h1>
        {!!eventos?.length && (
          <div className="filters">
            <div role="group" aria-label="Mostrar">
              {FILTERS.map((f, i) => (
                <button key={f.name} aria-pressed={i === filter} onClick={() => setFilter(i)}>
                  {f.name}
                </button>
              ))}
            </div>
            <input
              type="search"
              aria-label="Buscar evento"
              placeholder="Buscar evento"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        )}
      </div>
      <p role="status" className={falhou ? 'aviso' : 'so-leitor'}>
        {falhou && 'Não foi possível atualizar a lista. Uma nova tentativa será feita em segundos.'}
      </p>
      {eventos === null && !falhou && <p className="vazio">Carregando eventos…</p>}
      {eventos?.length === 0 && (
        <p className="vazio">Nenhum evento cadastrado. Crie um pela API ou rode um teste de carga.</p>
      )}
      {!!eventos?.length && !shown?.length && (
        <p className="vazio">Nenhum evento encontrado com essa busca.</p>
      )}
      {!!shown?.length && (
        <ul className="wall">
          {shown.map((e) => (
            <li key={e.id} style={posterColors(e.nome)}>
              <div className="poster">
                <h2>
                  <Link to={`/eventos/${e.id}`}>{e.nome}</Link>
                </h2>
                <PosterArt name={e.nome} />
                {e.disponiveis === 0 && <span className="strip">Esgotado</span>}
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
