// App de MarcaViva (P10): rutas y cinta de modo simulado.

import { Routes, Route } from 'react-router-dom'
import { Layout } from './components/Layout.jsx'
import { useApp } from './store.jsx'
import Inicio from './screens/Inicio.jsx'
import Marcas from './screens/Marcas.jsx'
import Tendencias from './screens/Tendencias.jsx'
import Estudio from './screens/Estudio.jsx'
import Proyectos from './screens/Proyectos.jsx'
import Guia from './screens/Guia.jsx'
import Publicaciones from './screens/Publicaciones.jsx'
import Comentarios from './screens/Comentarios.jsx'
import Biblioteca from './screens/Biblioteca.jsx'
import Calendario from './screens/Calendario.jsx'
import Redes from './screens/Redes.jsx'
import Ajustes from './screens/Ajustes.jsx'
import Chat from './screens/Chat.jsx'
import AsistenteMarca from './screens/AsistenteMarca.jsx'

export default function App() {
  const { tema } = useApp()
  return (
    <div className={tema}>
      <Routes>
        <Route element={<Layout />}>
          <Route path="/" element={<Inicio />} />
          <Route path="/marcas" element={<Marcas />} />
          <Route path="/tendencias" element={<Tendencias />} />
          <Route path="/estudio" element={<Estudio />} />
          <Route path="/proyectos" element={<Proyectos />} />
          <Route path="/proyectos/:proyectoId/guia" element={<Guia />} />
          <Route path="/publicaciones" element={<Publicaciones />} />
          <Route path="/comentarios" element={<Comentarios />} />
          <Route path="/biblioteca" element={<Biblioteca />} />
          <Route path="/calendario" element={<Calendario />} />
          <Route path="/redes" element={<Redes />} />
          <Route path="/ajustes" element={<Ajustes />} />
          <Route path="/chat" element={<Chat />} />
          <Route path="/asistente" element={<AsistenteMarca />} />
        </Route>
      </Routes>
    </div>
  )
}
