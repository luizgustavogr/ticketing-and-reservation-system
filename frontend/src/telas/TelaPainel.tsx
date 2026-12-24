import { useState } from 'react'
import { Link } from 'react-router-dom'
import { listarEventos } from '../api'
import { numero, SinalDaConexao } from '../componentes'
import { useAoVivo, useRepetir, useTitulo } from '../ganchos'
import { Hall, Pace } from '../Hall'
import { NOME_DO_STATUS, type Resumo } from '../tipos'

/** Sem id, acompanha o evento mais novo e troca sozinho quando surge outro. */
function PainelDoMaisNovo() {
  const [id, setId] = useState<number | null>(null)
  useRepetir(
    async (signal) => {
      const [novo] = await listarEventos(1, signal)
      if (novo) setId(novo.id)
    },
    2000,
    false,
  )
  return id === null ? (
    <p className="vazio">Waiting for the first event…</p>
  ) : (
    <Painel key={id} id={id} seguindo />
  )
}

export function TelaPainel({ id }: { id: number | null }) {
  useTitulo('Live panel')
  return id === null ? <PainelDoMaisNovo /> : <Painel id={id} />
}

function Painel({ id, seguindo = false }: { id: number; seguindo?: boolean }) {
  const { dados: r, conexao } = useAoVivo<Resumo>(`/api/eventos/${id}/ao-vivo`, 'resumo')
  const contadores = r && [
    { nome: 'On the waitlist', valor: r.em_espera },
    { nome: 'Declined payments', valor: r.recusados },
    { nome: 'Expired reservations', valor: r.expirados },
    { nome: 'Left the waitlist', valor: r.desistencias },
  ]
  return (
    <section className="painel">
      <header className="painel-topo">
        <div>
          <h1>{r?.nome ?? `Event ${id}`}</h1>
          <p>
            Event {id}
            {seguindo ? ', the newest' : ''}
          </p>
        </div>
        <SinalDaConexao conexao={conexao} />
      </header>

      <div className="letreiro">
        <strong>{r ? numero(r.disponiveis ?? r.confirmados + r.reservados) : '–'}</strong>
        <span>
          {r?.disponiveis === null
            ? 'people joining online'
            : r?.disponiveis === 0
              ? 'Sold out. Total'
              : 'available'}
          {r && r.capacidade !== null && ` of ${numero(r.capacidade)}`}
        </span>
      </div>

      {r && <Hall summary={r} />}

      <div className="painel-base">
        <Pace summary={r} />
        {contadores && (
          <dl className="contadores">
            {contadores.map((c) => (
              <div key={c.nome}>
                <dt>{c.nome}</dt>
                <dd>{numero(c.valor)}</dd>
              </div>
            ))}
          </dl>
        )}
        <div className="ultimos">
          <h2>Latest orders</h2>
          {r?.ultimos.length ? (
            <ol>
              {r.ultimos.map((p) => (
                <li key={p.pedido_id}>
                  <span>Order {p.pedido_id}</span>
                  <span className={`marca-status ${p.status}`}>{NOME_DO_STATUS[p.status]}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="vazio">No orders yet.</p>
          )}
        </div>
      </div>
      <Link className="botao" to={`/events/${id}`}>
        Buy a ticket for this event
      </Link>
    </section>
  )
}
