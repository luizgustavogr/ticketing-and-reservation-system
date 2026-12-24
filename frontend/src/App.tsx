import { Link, NavLink, Route, Routes, useParams } from 'react-router-dom'
import { TelaEvento } from './telas/TelaEvento'
import { TelaEventos } from './telas/TelaEventos'
import { TelaPainel } from './telas/TelaPainel'
import { MyTickets } from './telas/MyTickets'
import { TelaPedido } from './telas/TelaPedido'

function NaoEncontrada() {
  return (
    <section className="aviso-pagina">
      <h1>Page not found</h1>
      <p>The address may have been mistyped.</p>
      <Link className="botao" to="/">
        See events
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
        Skip to content
      </a>
      <header className="topo">
        <Link className="marca" to="/">
          Tickets <span>Manager</span>
        </Link>
        <nav aria-label="Main">
          <NavLink to="/" end>
            Events
          </NavLink>
          <NavLink to="/live">Live</NavLink>
          <NavLink to="/my-tickets">My tickets</NavLink>
        </nav>
      </header>
      <main id="conteudo" tabIndex={-1}>
        <Routes>
          <Route path="/" element={<TelaEventos />} />
          <Route path="/events/:id" element={<ComId Tela={TelaEvento} />} />
          <Route path="/orders/:id" element={<ComId Tela={TelaPedido} />} />
          <Route path="/live" element={<TelaPainel id={null} />} />
          <Route path="/live/:id" element={<ComId Tela={TelaPainel} />} />
          <Route path="/my-tickets" element={<MyTickets />} />
          <Route path="*" element={<NaoEncontrada />} />
        </Routes>
      </main>
    </>
  )
}
