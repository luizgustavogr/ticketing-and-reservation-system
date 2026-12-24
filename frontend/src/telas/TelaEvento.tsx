import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { buscarEvento, ErroDaApi, pedirIngresso } from '../api'
import { AvisoDePagina, Meter, numero, SinalDaConexao } from '../componentes'
import { useAoVivo, useTitulo } from '../ganchos'
import { PosterArt, posterColors } from '../Poster'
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
  const [aviso, setAviso] = useState<string | null>(
    incerta && 'Sua última tentativa ficou sem resposta.',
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
  useTitulo(atual?.nome ?? `Evento ${id}`)

  if (naoExiste) {
    return <AvisoDePagina titulo="Evento não encontrado" texto="Ele pode ter sido removido." />
  }

  const acao: Acao = incerta ?? respostaDaApi ?? (disponiveis === 0 ? 'espera' : 'compras')
  const esgotado = disponiveis === 0

  async function enviar(e: FormEvent) {
    e.preventDefault()
    const nome = comprador.trim()
    if (!nome || enviando) return
    gravar('comprador', nome)
    setEnviando(true)
    setAviso(null)
    const resultado = await pedirIngresso(acao, id, nome)
    setEnviando(false)
    setIncerta(resultado.tipo === 'incerto' ? acao : null)
    switch (resultado.tipo) {
      case 'pedido':
        return navegar(`/pedidos/${resultado.pedido.pedido_id}`)
      case 'esgotado':
        setRespostaDaApi('espera')
        return setAviso('Os ingressos acabaram antes do seu pedido. Você não foi cobrado.')
      case 'ha-ingressos':
        setRespostaDaApi('compras')
        return setAviso('Um ingresso acabou de voltar. Você já pode comprar.')
      default:
        return setAviso(resultado.mensagem)
    }
  }

  const rotulo = enviando
    ? 'Enviando…'
    : incerta
      ? 'Tentar de novo'
      : acao === 'compras'
        ? 'Comprar ingresso'
        : 'Entrar na lista de espera'

  return (
    <article className="event" style={posterColors(atual?.nome ?? '')}>
      <div className="event-poster">
        <h1>{atual?.nome ?? 'Carregando…'}</h1>
        {atual && <PosterArt name={atual.nome} />}
        {esgotado && <span className="strip">Esgotado</span>}
      </div>

      <form className="event-buy" onSubmit={enviar}>
        <SinalDaConexao conexao={conexao} />
        <p className="estoque">
          <strong>{disponiveis === undefined ? '–' : numero(disponiveis)}</strong>
          <span>
            {disponiveis === 1 ? 'ingresso disponível' : 'ingressos disponíveis'}
            {atual && ` de ${numero(atual.capacidade)}`}
          </span>
        </p>
        {atual && <Meter capacity={atual.capacidade} available={atual.disponiveis} />}
        <h2>{acao === 'compras' ? 'Seu ingresso' : 'Lista de espera'}</h2>
        {acao === 'espera' && (
          <p>
            {!!atual?.em_espera && `${numero(atual.em_espera)} na sua frente agora. `}
            Se um ingresso voltar e for a sua vez, ele é reservado e o pagamento (simulado) é feito
            automaticamente. Você pode desistir enquanto espera.
          </p>
        )}
        <label htmlFor="comprador">Nome do comprador</label>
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
            Repetir é seguro: se o primeiro pedido funcionou, você recebe o mesmo ingresso. Trocar o
            nome começa outro pedido.
          </p>
        )}
        <button className="botao" disabled={enviando || !atual}>
          {rotulo}
        </button>
        {acao === 'compras' && (
          <p className="nota">
            O ingresso fica reservado para você enquanto o pagamento (simulado) é feito. Nenhum dado
            de cartão é pedido.
          </p>
        )}
        <Link className="ligacao" to={`/ao-vivo/${id}`}>
          Ver a venda ao vivo
        </Link>
      </form>
    </article>
  )
}
