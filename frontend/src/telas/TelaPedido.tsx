import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { buscarEvento, buscarPedido, desistir, ErroDaApi } from '../api'
import { AvisoDePagina, numero, SinalDaConexao } from '../componentes'
import { formatarTempo, segundosRestantes } from '../contagem'
import { Barcode, Line } from '../Ticket'
import { useAgora, useAoVivo, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
import { chaveDoPedido } from '../tentativas'
import { ehFinal, NOME_DO_STATUS, type Pedido, type Status } from '../tipos'

const EXPLICACAO: Record<Status, string> = {
  em_espera: 'Quando um ingresso voltar e for a sua vez, ele será reservado para você.',
  reservado: 'O ingresso está separado para você. O pagamento está sendo processado.',
  confirmado: 'Pagamento aprovado. O ingresso é seu.',
  recusado: 'O pagamento foi negado e o ingresso voltou para a venda.',
  expirado: 'O prazo acabou antes de o pagamento terminar. Se houve cobrança, ela será estornada.',
  desistiu: 'Você saiu da lista de espera e não foi cobrado.',
}

export function TelaPedido({ id }: { id: number }) {
  const [inicial, setInicial] = useState<Pedido | null>(null)
  const [eventName, setEventName] = useState('')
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
    // Only decorates the ticket: without the name, everything else still works.
    buscarEvento(eventId, control.signal)
      .then((event) => setEventName(event.nome))
      .catch(() => {})
    return () => control.abort()
  }, [eventId])

  const agora = useAgora(status === 'reservado')
  const titulo = status ? NOME_DO_STATUS[status] : 'Carregando…'
  useTitulo(`${titulo}: pedido ${id}`)

  if (naoExiste) {
    return <AvisoDePagina titulo="Pedido não encontrado" texto="Confira o número do pedido." />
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
          ? 'Você já saiu da espera: seu pedido mudou de situação.'
          : 'Não foi possível sair da lista. Tente de novo.',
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
        <p className="ticket-event">{eventName || `Pedido ${id}`}</p>
        {eventName && <PosterArt name={eventName} />}
      </div>
      <div className="ticket-state">
        <div role="status">
          <h1>{titulo}</h1>
          {status && <p>{EXPLICACAO[status]}</p>}
        </div>
        {status === 'em_espera' && pedido?.posicao != null && (
          <p className="estoque">
            <strong>{numero(pedido.posicao)}º</strong>
            <Line position={pedido.posicao} />
            <span>{pedido.posicao === 1 ? 'Você é o próximo da fila' : 'Sua posição na fila'}</span>
          </p>
        )}
        {restantes !== null && (
          <p className="estoque">
            <strong role="timer">{formatarTempo(restantes)}</strong>
            <span>{restantes > 0 ? 'até a reserva expirar' : 'Prazo encerrado, aguardando a confirmação'}</span>
          </p>
        )}
        {status && !ehFinal(status) && <SinalDaConexao conexao={conexao} />}
      </div>
      <div className="ingresso-canhoto">
        <Barcode order={id} valid={status === 'confirmado'} />
        <p className="pedido-numero">Pedido {id}</p>
        <p role="alert" className="aviso">
          {erro}
        </p>
        {status === 'em_espera' && chave && (
          <button className="botao botao-contorno" onClick={sair} disabled={saindo}>
            {saindo ? 'Saindo…' : 'Desistir da espera'}
          </button>
        )}
        {status === 'em_espera' && !chave && (
          <p className="nota">Só é possível desistir no navegador em que o pedido foi feito.</p>
        )}
        {status && ehFinal(status) && status !== 'confirmado' && pedido && (
          <Link className="botao" to={`/eventos/${pedido.evento_id}`}>
            Tentar de novo
          </Link>
        )}
        {pedido && (
          <Link className="ligacao" to={`/ao-vivo/${pedido.evento_id}`}>
            Ver a venda ao vivo
          </Link>
        )}
        <Link className="ligacao" to="/">
          Ver outros eventos
        </Link>
      </div>
    </article>
  )
}
