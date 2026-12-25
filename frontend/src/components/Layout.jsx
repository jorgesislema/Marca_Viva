// Layout responsive (P10): menu lateral en PC, inferior en celular.
// Interruptores visibles de tema e idioma. Sin textos fijos.

import { Component, useEffect, useRef, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { useApp } from '../store.jsx'
import { SelectorMarca } from './SelectorMarca.jsx'
import { CintaSimulado, TarjetaSinMarca } from './ui.jsx'
import { AsistenteContenido } from '../screens/AsistenteMarca.jsx'

const RUTAS = [
  { clave: 'nav_inicio', ruta: '/', icono: '🏠' },
  { clave: 'nav_marcas', ruta: '/marcas', icono: '🏷️' },
  { clave: 'nav_tendencias', ruta: '/tendencias', icono: '📈' },
  { clave: 'nav_estudio', ruta: '/estudio', icono: '🎬' },
  { clave: 'nav_proyectos', ruta: '/proyectos', icono: '📁' },
  { clave: 'nav_publicaciones', ruta: '/publicaciones', icono: '✍️' },
  { clave: 'nav_comentarios', ruta: '/comentarios', icono: '💬' },
  { clave: 'nav_chat', ruta: '/chat', icono: '🖼️' },
  { clave: 'nav_biblioteca', ruta: '/biblioteca', icono: '🗂️' },
  { clave: 'nav_calendario', ruta: '/calendario', icono: '📅' },
  { clave: 'nav_redes', ruta: '/redes', icono: '🔗' },
  { clave: 'nav_ajustes', ruta: '/ajustes', icono: '⚙️' },
]

function SelectorTemaIdioma() {
  const { tema, setTema, idioma, setIdioma, es } = useApp()
  return (
    <div className="flex items-center gap-2 flex-wrap">
      <select
        aria-label={es('idioma')}
        value={idioma}
        onChange={(e) => setIdioma(e.target.value)}
        className="min-h-[44px] rounded-xl border border-borde bg-tarjeta px-2 text-sm text-texto"
      >
        <option value="es">ES</option>
        <option value="en">EN</option>
      </select>
      <select
        aria-label={es('tema_sistema')}
        value={tema}
        onChange={(e) => setTema(e.target.value)}
        className="min-h-[44px] rounded-xl border border-borde bg-tarjeta px-2 text-sm text-texto"
      >
        <option value="claro">{es('tema_claro')}</option>
        <option value="oscuro">{es('tema_oscuro')}</option>
        <option value="sistema">{es('tema_sistema')}</option>
      </select>
      <CintaSimulado />
    </div>
  )
}

function Enlaces({ enMovil = false }) {
  const { t } = useApp()
  return (
    <>
      {RUTAS.map((r) => (
        <NavLink
          key={r.ruta}
          to={r.ruta}
          end={r.ruta === '/'}
          aria-label={t[r.clave] || r.clave}
          className={({ isActive }) =>
            `flex items-center gap-3 rounded-xl px-3 py-2 text-sm font-medium transition-colors ${
              isActive ? 'bg-primario/10 text-primario' : 'text-texto-suave hover:bg-tarjeta'
            } ${enMovil ? 'flex-col gap-1 py-1 text-[11px]' : ''}`
          }
        >
          <span aria-hidden="true" className={enMovil ? 'text-lg' : ''}>{r.icono}</span>
          <span className={enMovil ? '' : 'hidden md:inline'}>{t[r.clave] || r.clave}</span>
        </NavLink>
      ))}
    </>
  )
}

// Limite de error: si una pantalla o el panel del asistente falla al pintar,
// muestra una tarjeta con Reintentar en vez de dejar la app en negro.
class LimiteError extends Component {
  constructor(props) {
    super(props)
    this.state = { error: false, intento: 0 }
  }
  static getDerivedStateFromError() { return { error: true } }
  componentDidCatch(error) { console.error(error) }
  render() {
    if (this.state.error) {
      return (
        <div className="bg-error/10 border border-error/30 text-error rounded-xl px-4 py-3 text-sm space-y-2">
          <p>{this.props.mensaje}</p>
          <button
            onClick={() => this.setState((s) => ({ error: false, intento: s.intento + 1 }))}
            className="min-h-[44px] px-4 rounded-xl bg-primario text-white font-medium"
          >
            {this.props.reintentar}
          </button>
        </div>
      )
    }
    return <div key={this.state.intento}>{this.props.children}</div>
  }
}

function AsistenteFlotante() {
  const { es } = useApp()
  const [abierto, setAbierto] = useState(false)
  const [montado, setMontado] = useState(false)
  const panelRef = useRef(null)

  // Se minimiza al hacer clic fuera del panel o con Escape (no se ocupa).
  useEffect(() => {
    if (!abierto) return
    const alBajar = (ev) => {
      if (panelRef.current && !panelRef.current.contains(ev.target)) setAbierto(false)
    }
    const alTecla = (ev) => {
      if (ev.key === 'Escape') setAbierto(false)
    }
    document.addEventListener('mousedown', alBajar)
    document.addEventListener('keydown', alTecla)
    return () => {
      document.removeEventListener('mousedown', alBajar)
      document.removeEventListener('keydown', alTecla)
    }
  }, [abierto])

  const abrir = () => { setMontado(true); setAbierto(true) }

  return (
    <>
      {montado && (
        <div
          ref={panelRef}
          className={`fixed z-50 left-3 right-3 bottom-24 md:left-auto md:right-6 md:bottom-6 sm:w-[400px] max-h-[82vh] overflow-y-auto rounded-2xl border border-borde bg-fondo shadow-2xl ${abierto ? '' : 'hidden'}`}
        >
          <div className="sticky top-0 z-10 flex items-center justify-between gap-2 bg-menu border-b border-borde px-4 py-1 rounded-t-2xl">
            <span className="font-medium text-texto text-sm">{es('asistente_titulo')}</span>
            <button
              aria-label={es('asistente_flotante_minimizar')}
              onClick={() => setAbierto(false)}
              className="min-h-[44px] min-w-[44px] rounded-xl hover:bg-tarjeta text-texto text-xl leading-none"
            >
              –
            </button>
          </div>
          <div className="p-3">
            <LimiteError mensaje={es('error_generico')} reintentar={es('guia_probar_otra')}>
              <AsistenteContenido />
            </LimiteError>
          </div>
        </div>
      )}
      {!abierto && (
        <button
          onClick={abrir}
          aria-label={es('asistente_flotante_abrir')}
          aria-expanded={abierto}
          className="fixed z-50 right-4 bottom-24 md:right-6 md:bottom-6 w-14 h-14 rounded-full bg-primario text-white text-2xl shadow-lg flex items-center justify-center hover:opacity-90 focus-visible:outline-2 focus-visible:outline-offset-2"
        >
          <span aria-hidden="true">💬</span>
        </button>
      )}
    </>
  )
}

export function Layout() {
  const { t, es, marca } = useApp()
  const ubicacion = useLocation()
  // P20 T1: sin marca, toda pantalla (salvo Ajustes y el propio Asistente,
  // donde se crea la marca) muestra la tarjeta "Primero crea tu marca".
  const sinMarcaBloqueada =
    !marca && ubicacion.pathname !== '/ajustes' && ubicacion.pathname !== '/asistente'
  return (
    <div className="min-h-screen bg-fondo text-texto">
      {/* Menu lateral (PC) y superior */}
      <aside className="hidden md:flex md:flex-col fixed inset-y-0 left-0 w-60 bg-menu border-r border-borde p-4 gap-2">
        <div className="flex items-center gap-2 mb-3">
          <span className="text-2xl" aria-hidden="true">☕</span>
          <span className="font-bold text-lg text-primario">{t.app_nombre}</span>
        </div>
        {/* Selector de marca activa: toda la app sabe en que proyecto trabaja. */}
        <div className="mb-3">
          <SelectorMarca />
        </div>
        <nav className="flex flex-col gap-1 flex-1">
          <Enlaces />
        </nav>
        <SelectorTemaIdioma />
      </aside>

      <div className="md:pl-60">
        {/* Barra superior en movil */}
        <header className="md:hidden sticky top-0 z-20 bg-menu border-b border-borde px-4 py-2 flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <span className="font-bold text-primario">{t.app_nombre}</span>
            <SelectorTemaIdioma />
          </div>
          <SelectorMarca />
        </header>

        <main className="p-4 md:p-6 pb-24 md:pb-6 max-w-6xl mx-auto">
          <LimiteError mensaje={es('error_generico')} reintentar={es('guia_probar_otra')}>
            {sinMarcaBloqueada ? <TarjetaSinMarca /> : <Outlet />}
          </LimiteError>
        </main>

        {/* Menu inferior (celular) */}
        <nav className="md:hidden fixed bottom-0 inset-x-0 z-20 bg-menu border-t border-borde px-2 py-1 flex justify-around">
          {RUTAS.slice(0, 6).map((r) => (
            <NavLink
              key={r.ruta}
              to={r.ruta}
              end={r.ruta === '/'}
              aria-label={t[r.clave] || r.clave}
              className={({ isActive }) =>
                `flex flex-col items-center gap-0.5 px-2 py-1 text-[11px] rounded-lg ${
                  isActive ? 'text-primario' : 'text-texto-suave'
                }`
              }
            >
              <span aria-hidden="true" className="text-lg">{r.icono}</span>
              <span>{t[r.clave] || r.clave}</span>
            </NavLink>
          ))}
        </nav>
      </div>

      {/* Asistente flotante: ayuda en cualquier pantalla; se minimiza solo. */}
      <AsistenteFlotante />
    </div>
  )
}
