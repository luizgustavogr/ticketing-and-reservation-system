import { useEffect, useRef, useState } from 'react'

export type Conexao = 'conectando' | 'aberta' | 'reconectando' | 'encerrada'

/** Recebe o estado por SSE. Fecha sozinho quando `terminou` devolve verdadeiro. */
export function useAoVivo<T>(url: string | null, evento: string, terminou?: (dados: T) => boolean) {
  const [estado, setEstado] = useState<{ url: string | null; dados: T | null; conexao: Conexao }>({
    url,
    dados: null,
    conexao: 'conectando',
  })
  const terminouAtual = useRef(terminou)
  terminouAtual.current = terminou

  useEffect(() => {
    if (url === null) return
    let fonte: EventSource
    let espera: ReturnType<typeof setTimeout> | undefined
    const mudar = (parte: { dados?: T; conexao: Conexao }) =>
      setEstado((anterior) => ({
        ...(anterior.url === url ? anterior : { dados: null }),
        url,
        ...parte,
      }))

    const conectar = () => {
      fonte = new EventSource(url)
      fonte.onopen = () => mudar({ conexao: 'aberta' })
      fonte.addEventListener(evento, (mensagem) => {
        const dados = JSON.parse((mensagem as MessageEvent<string>).data) as T
        const fim = terminouAtual.current?.(dados) ?? false
        if (fim) fonte.close()
        mudar({ dados, conexao: fim ? 'encerrada' : 'aberta' })
      })
      fonte.onerror = () => {
        mudar({ conexao: 'reconectando' })
        // O navegador reconecta sozinho se a conexão cair, mas desiste de vez
        // se o servidor responder com erro (502, por exemplo).
        if (fonte.readyState === EventSource.CLOSED) {
          clearTimeout(espera)
          espera = setTimeout(conectar, 3000)
        }
      }
    }
    conectar()
    return () => {
      clearTimeout(espera)
      fonte.close()
    }
  }, [url, evento])

  // Ao trocar de endereço, não mostra os dados do anterior nem por um instante.
  return estado.url === url
    ? { dados: estado.dados, conexao: estado.conexao }
    : { dados: null, conexao: 'conectando' as Conexao }
}

/** Repete uma tarefa sem sobrepor execuções. Pode pausar com a aba oculta. */
export function useRepetir(
  tarefa: (signal: AbortSignal) => Promise<void>,
  intervalo: number,
  pausarOculta: boolean,
  /** Runs again right away when this changes. */
  motivo?: unknown,
) {
  const atual = useRef(tarefa)
  atual.current = tarefa
  useEffect(() => {
    const controle = new AbortController()
    let espera: ReturnType<typeof setTimeout> | undefined
    let rodando = false
    const rodar = async () => {
      clearTimeout(espera)
      if (rodando || controle.signal.aborted || (pausarOculta && document.hidden)) return
      rodando = true
      await atual.current(controle.signal).catch(() => {})
      rodando = false
      if (!controle.signal.aborted) espera = setTimeout(rodar, intervalo)
    }
    const aoMudarVisibilidade = () => {
      if (!document.hidden) void rodar()
    }
    void rodar()
    if (pausarOculta) document.addEventListener('visibilitychange', aoMudarVisibilidade)
    return () => {
      controle.abort()
      clearTimeout(espera)
      document.removeEventListener('visibilitychange', aoMudarVisibilidade)
    }
  }, [intervalo, pausarOculta, motivo])
}

export function useAgora(ativo: boolean): number {
  const [agora, setAgora] = useState(Date.now)
  useEffect(() => {
    if (!ativo) return
    setAgora(Date.now())
    const relogio = setInterval(() => setAgora(Date.now()), 250)
    return () => clearInterval(relogio)
  }, [ativo])
  return agora
}

export function useTitulo(titulo: string) {
  useEffect(() => {
    document.title = `${titulo} | Tickets Manager`
  }, [titulo])
}
