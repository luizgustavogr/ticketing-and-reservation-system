import { Link, NavLink, Route, Routes, useParams } from 'react-router-dom'
import { TelaEvento } from './telas/TelaEvento'
import { TelaEventos } from './telas/TelaEventos'
import { TelaPainel } from './telas/TelaPainel'
import { MyTickets } from './telas/MyTickets'
import { TelaPedido } from './telas/TelaPedido'

function NaoEncontrada() {
  return (
    <section className="aviso-pagina">
      <h1>Página não encontrada</h1>
      <p>O endereço pode ter sido digitado errado.</p>
      <Link className="botao" to="/">
        Ver eventos
      </Link>
    </section>
  )
}

/** Valida o id e recria a tela quando ele muda, para não misturar estados. */
function ComId({ Tela }: { Tela: (props: { id: number }) => React.ReactNode }) {
  const { id = '' } = useParams()
  return /^[1-9]\d{0,8}$/.test(id) ? <Tela key={id} id={Number(id)} /> : <NaoEncontrada />
}

export function App() {
  return (
    <>
      <a className="pular" href="#conteudo">
        Pular para o conteúdo
      </a>
      <header className="topo">
        <Link className="marca" to="/">
          Tickets <span>Manager</span>
        </Link>
        <nav aria-label="Principal">
          <NavLink to="/" end>
            Eventos
          </NavLink>
          <NavLink to="/ao-vivo">Ao vivo</NavLink>
          <NavLink to="/meus-ingressos">Meus ingressos</NavLink>
        </nav>
      </header>
      <main id="conteudo" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<TelaEventos />} />
          <Route path="/eventos/:id" element={<ComId Tela={TelaEvento} />} />
          <Route path="/pedidos/:id" element={<ComId Tela={TelaPedido} />} />
          <Route path="/ao-vivo" element={<TelaPainel id={null} />} />
          <Route path="/ao-vivo/:id" element={<ComId Tela={TelaPainel} />} />
          <Route path="/meus-ingressos" element={<MyTickets />} />
          <Route path="*" element={<NaoEncontrada />} />
        </Routes>
      </main>
    </>
  )
}
