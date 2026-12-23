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
    <p className="vazio">Aguardando o primeiro evento…</p>
  ) : (
    <Painel key={id} id={id} seguindo />
  )
}

export function TelaPainel({ id }: { id: number | null }) {
  useTitulo('Painel ao vivo')
  return id === null ? <PainelDoMaisNovo /> : <Painel id={id} />
}

function Painel({ id, seguindo = false }: { id: number; seguindo?: boolean }) {
  const { dados: r, conexao } = useAoVivo<Resumo>(`/api/eventos/${id}/ao-vivo`, 'resumo')
  const contadores = r && [
    { nome: 'Na lista de espera', valor: r.em_espera },
    { nome: 'Pagamentos recusados', valor: r.recusados },
    { nome: 'Reservas expiradas', valor: r.expirados },
    { nome: 'Desistências', valor: r.desistencias },
  ]
  return (
    <section className="painel">
      <header className="painel-topo">
        <div>
          <h1>{r?.nome ?? `Evento ${id}`}</h1>
          <p>
            Evento {id}
            {seguindo ? ', o mais novo' : ''}
          </p>
        </div>
        <SinalDaConexao conexao={conexao} />
      </header>

      <div className="letreiro">
        <strong>{r ? numero(r.disponiveis) : '–'}</strong>
        <span>
          {r?.disponiveis === 0 ? 'Esgotado. Total' : 'disponíveis'}
          {r && ` de ${numero(r.capacidade)}`}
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
          <h2>Últimos pedidos</h2>
          {r?.ultimos.length ? (
            <ol>
              {r.ultimos.map((p) => (
                <li key={p.pedido_id}>
                  <span>Pedido {p.pedido_id}</span>
                  <span className={`marca-status ${p.status}`}>{NOME_DO_STATUS[p.status]}</span>
                </li>
              ))}
            </ol>
          ) : (
            <p className="vazio">Nenhum pedido ainda.</p>
          )}
        </div>
      </div>
      <Link className="botao" to={`/eventos/${id}`}>
        Comprar neste evento
      </Link>
    </section>
  )
}
