import { useState } from 'react'
import { Link } from 'react-router-dom'
import { listarEventos } from '../api'
import { numero } from '../componentes'
import { useRepetir, useTitulo } from '../ganchos'
import type { Evento } from '../tipos'

export function TelaEventos() {
  const [eventos, setEventos] = useState<Evento[] | null>(null)
  const [falhou, setFalhou] = useState(false)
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

  return (
    <section>
      <h1>Eventos à venda</h1>
      <p role="status" className={falhou ? 'aviso' : 'so-leitor'}>
        {falhou && 'Não foi possível atualizar a lista. Uma nova tentativa será feita em segundos.'}
      </p>
      {eventos === null && !falhou && <p className="vazio">Carregando eventos…</p>}
      {eventos?.length === 0 && (
        <p className="vazio">Nenhum evento cadastrado. Crie um pela API ou rode um teste de carga.</p>
      )}
      {!!eventos?.length && (
        <ul className="quadro">
          {eventos.map((e) => {
            const esgotado = e.disponiveis === 0
            return (
              <li key={e.id} className={esgotado ? 'linha esgotada' : 'linha'}>
                <div className="linha-nome">
                  <Link to={`/eventos/${e.id}`}>{e.nome}</Link>
                  <span className="linha-numero">Evento {e.id}</span>
                </div>
                <p className="linha-estoque">
                  <strong>{numero(e.disponiveis)}</strong> de {numero(e.capacidade)}
                </p>
                <p className="linha-situacao">
                  <span className={esgotado ? 'carimbo' : 'situacao'}>
                    {esgotado ? 'Esgotado' : 'À venda'}
                  </span>
                  {e.em_espera > 0 && <span>{numero(e.em_espera)} na lista de espera</span>}
                </p>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
