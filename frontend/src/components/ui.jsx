// Componentes UI reutilizables (P10): botones tactiles >=44px, tarjetas,
// esqueletos de carga y estados vacios amables. Sin textos fijos.

import { useEffect, useState } from 'react'
import { useApp } from '../store.jsx'
import { useNavigate } from 'react-router-dom'

export function Boton({ children, variante = 'primario', icono, ariaLabel, className = '', ...props }) {
  const base = 'inline-flex items-center justify-center gap-2 min-h-[44px] px-4 rounded-xl font-medium transition-all focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-acento disabled:opacity-50 disabled:cursor-not-allowed'
  const estilos = {
    primario: 'bg-primario text-white hover:opacity-90 shadow-sm',
    secundario: 'bg-secundario text-white hover:opacity-90 shadow-sm',
    fantasma: 'bg-transparent text-texto border border-borde hover:bg-tarjeta',
    acento: 'bg-acento text-texto hover:opacity-90 shadow-sm',
    exito: 'bg-exito text-white hover:opacity-90 shadow-sm',
    peligro: 'bg-error text-white hover:opacity-90 shadow-sm',
  }
  return (
    <button className={`${base} ${estilos[variante] || estilos.primario} ${className}`} aria-label={ariaLabel} {...props}>
      {icono && <span aria-hidden="true">{icono}</span>}
      {children}
    </button>
  )
}

export function Tarjeta({ children, className = '' }) {
  return <div className={`bg-tarjeta rounded-2xl border border-borde p-5 shadow-sm animar ${className}`}>{children}</div>
}

export function Titulo({ children }) {
  return <h2 className="text-lg font-semibold text-texto">{children}</h2>
}

export function Esqueleto({ lineas = 3 }) {
  return (
    <div className="space-y-3" aria-hidden="true">
      {Array.from({ length: lineas }).map((_, i) => (
        <div key={i} className="h-4 rounded bg-borde animate-pulse" style={{ width: `${100 - i * 15}%` }} />
      ))}
    </div>
  )
}

export function EstadoVacio({ mensaje, accion }) {
  return (
    <div className="text-center py-10">
      <div className="text-4xl mb-3" aria-hidden="true">🌱</div>
      <p className="text-texto-suave mb-4">{mensaje}</p>
      {accion}
    </div>
  )
}

export function Insignia({ children, color = 'secundario' }) {
  const colores = {
    primario: 'bg-primario/10 text-primario',
    secundario: 'bg-secundario/10 text-secundario',
    acento: 'bg-acento/10 text-acento',
    apoyo: 'bg-apoyo/10 text-apoyo',
    exito: 'bg-exito/10 text-exito',
    aviso: 'bg-aviso/10 text-aviso',
    error: 'bg-error/10 text-error',
  }
  return <span className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${colores[color] || colores.secundario}`}>{children}</span>
}

export function Interruptor({ marcado, alCambiar, etiqueta }) {
  return (
    <label className="flex items-center gap-2 cursor-pointer min-h-[44px]">
      <input
        type="checkbox"
        checked={marcado}
        onChange={(e) => alCambiar(e.target.checked)}
        className="w-5 h-5 accent-secundario"
      />
      <span className="text-sm text-texto">{etiqueta}</span>
    </label>
  )
}

export function Entrada({ etiqueta, children }) {
  return (
    <label className="block">
      <span className="block text-sm font-medium text-texto mb-1">{etiqueta}</span>
      {children}
    </label>
  )
}

export function AvisoError({ mensaje, alReintentar }) {
  const { es } = useApp()
  if (!mensaje) return null
  return (
    <div className="bg-error/10 border border-error/30 text-error rounded-xl px-4 py-3 text-sm space-y-2">
      <p>{mensaje}</p>
      <Boton
        variante="fantasma"
        className="text-xs px-3 py-1"
        onClick={alReintentar || (() => window.location.reload())}
      >
        {es('reintentar')}
      </Boton>
    </div>
  )
}

// P20 T1: tarjeta unica cuando no hay marca (todas las pantallas salvo
// Ajustes y el propio Asistente). Nunca una pantalla vacia en silencio.
export function TarjetaSinMarca() {
  const { es } = useApp()
  const nav = useNavigate()
  return (
    <div className="flex justify-center py-16 px-2">
      <Tarjeta className="max-w-md w-full text-center space-y-3">
        <h2 className="text-2xl font-semibold text-texto">{es('sin_marca_titulo')}</h2>
        <p className="text-texto-suave">{es('sin_marca_texto')}</p>
        <Boton className="w-full min-h-[52px] text-base" onClick={() => nav('/asistente')}>
          {es('sin_marca_boton')}
        </Boton>
      </Tarjeta>
    </div>
  )
}

export function CintaSimulado() {
  const { es } = useApp()
  const [simulado, setSimulado] = useState(null)

  // La cinta refleja el modo REAL del servidor (antes era fija y siempre
  // decia "simulado" aunque el backend ya estuviera en modo real).
  useEffect(() => {
    let vivo = true
    fetch('/api/salud')
      .then((r) => (r.ok ? r.json() : null))
      .then((s) => { if (vivo && s) setSimulado(s.modo_simulado !== false) })
      .catch(() => { if (vivo) setSimulado(true) })
    return () => { vivo = false }
  }, [])

  if (simulado === null) return null
  if (!simulado) {
    return (
      <span
        role="status"
        title={es('modo_real')}
        className="inline-flex items-center gap-1 rounded-full bg-exito/10 text-exito border border-exito/30 text-[11px] font-semibold px-2.5 py-1 whitespace-nowrap"
      >
        <span aria-hidden="true" className="w-1.5 h-1.5 rounded-full bg-exito" />
        {es('modo_real')}
      </span>
    )
  }
  return (
    <span
      role="status"
      title={es('modo_prueba')}
      className="inline-flex items-center gap-1 rounded-full bg-acento/15 text-acento border border-acento/30 text-[11px] font-semibold px-2.5 py-1 whitespace-nowrap"
    >
      <span aria-hidden="true" className="w-1.5 h-1.5 rounded-full bg-acento" />
      {es('modo_prueba_corto')}
    </span>
  )
}
