// Calendario: vista mensual usable. Eventos reales de la marca (crear,
// ver por dia y borrar) mas los paquetes programados existentes.

import { useEffect, useMemo, useState } from 'react'
import { get, post, del } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, AvisoError, EstadoVacio, Esqueleto, Entrada } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'

function iso(d) {
  const m = `${d.getMonth() + 1}`.padStart(2, '0')
  const dia = `${d.getDate()}`.padStart(2, '0')
  return `${d.getFullYear()}-${m}-${dia}`
}

export default function Calendario() {
  const { es, marca, idioma } = useApp()
  const [eventos, setEventos] = useState([])
  const [paquetes, setPaquetes] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [mes, setMes] = useState(() => {
    const hoy = new Date()
    return new Date(hoy.getFullYear(), hoy.getMonth(), 1)
  })
  const [titulo, setTitulo] = useState('')
  const [fecha, setFecha] = useState(() => iso(new Date()))
  const [plataforma, setPlataforma] = useState('')
  const [nota, setNota] = useState('')
  const DIAS = es('dias_semana') || []

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    Promise.all([
      get(`/api/marcas/${marca.id}/calendario/eventos`).catch(() => []),
      get(`/api/marcas/${marca.id}/paquetes`).catch(() => []),
    ])
      .then(([ev, pq]) => { setEventos(ev || []); setPaquetes(pq || []) })
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  const porDia = useMemo(() => {
    const mapa = {}
    for (const e of eventos) {
      if (!mapa[e.fecha]) mapa[e.fecha] = []
      mapa[e.fecha].push(e)
    }
    return mapa
  }, [eventos])

  const celdas = useMemo(() => {
    const anio = mes.getFullYear()
    const mesIdx = mes.getMonth()
    const primero = new Date(anio, mesIdx, 1)
    // Semana desde lunes: getDay() 0=domingo -> desplazamiento lunes=0.
    const desplaza = (primero.getDay() + 6) % 7
    const diasMes = new Date(anio, mesIdx + 1, 0).getDate()
    const lista = []
    for (let i = 0; i < desplaza; i++) lista.push(null)
    for (let d = 1; d <= diasMes; d++) lista.push(new Date(anio, mesIdx, d))
    return lista
  }, [mes])

  const nombreMes = new Intl.DateTimeFormat(idioma === 'en' ? 'en-US' : 'es-ES', {
    month: 'long', year: 'numeric',
  }).format(mes)

  const moverMes = (delta) => setMes(new Date(mes.getFullYear(), mes.getMonth() + delta, 1))

  const crear = async () => {
    if (!marca || !titulo.trim() || !fecha) return
    setError('')
    try {
      await post(`/api/marcas/${marca.id}/calendario/eventos`, {
        titulo: titulo.trim(), fecha, plataforma: plataforma.trim(), nota: nota.trim(),
      })
      setTitulo('')
      setNota('')
      cargar()
    } catch (e) {
      setError(e.message || es('error_generico'))
    }
  }

  const borrar = async (id) => {
    if (!marca) return
    try {
      await del(`/api/marcas/${marca.id}/calendario/eventos/${id}`)
      cargar()
    } catch (e) {
      setError(e.message || es('error_generico'))
    }
  }

  const hoyIso = iso(new Date())

  return (
    <div className="space-y-6">
      <SelectorMarca />
      <AvisoError mensaje={error} alReintentar={() => { setError(''); cargar() }} />

      <Tarjeta>
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <Boton variante="fantasma" onClick={() => moverMes(-1)} aria-label={es('calendario_anterior')}>‹</Boton>
          <Titulo>{nombreMes}</Titulo>
          <Boton variante="fantasma" onClick={() => moverMes(1)} aria-label={es('calendario_siguiente')}>›</Boton>
        </div>
        {cargando && <div className="mt-4"><Esqueleto lineas={4} /></div>}
        {!cargando && (
          <>
            <div className="grid grid-cols-7 gap-1 mt-4">
              {DIAS.map((d) => (
                <p key={d} className="text-[11px] font-medium text-texto-suave text-center py-1">{d}</p>
              ))}
              {celdas.map((f, i) => {
                if (!f) return <div key={`v-${i}`} />
                const clave = iso(f)
                const delDia = porDia[clave] || []
                return (
                  <button
                    key={clave}
                    onClick={() => setFecha(clave)}
                    className={`border rounded-xl p-1.5 min-h-[64px] text-left align-top ${
                      clave === hoyIso ? 'border-primario bg-primario/10' : 'border-borde hover:bg-tarjeta'
                    } ${fecha === clave ? 'ring-2 ring-acento' : ''}`}
                  >
                    <span className="block text-xs font-medium text-texto">{f.getDate()}</span>
                    {delDia.slice(0, 2).map((e) => (
                      <span key={e.id} className="block text-[10px] text-primario truncate">{e.titulo}</span>
                    ))}
                    {delDia.length > 2 && <span className="block text-[10px] text-texto-suave">+{delDia.length - 2}</span>}
                  </button>
                )
              })}
            </div>
            {eventos.length === 0 && <EstadoVacio mensaje={es('calendario_vacio')} />}
          </>
        )}
      </Tarjeta>

      <Tarjeta className="space-y-3">
        <Titulo>{es('calendario_nuevo')}</Titulo>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <Entrada etiqueta={es('calendario_titulo')}>
            <input value={titulo} onChange={(e) => setTitulo(e.target.value)}
              className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto" />
          </Entrada>
          <Entrada etiqueta={es('calendario_fecha')}>
            <input type="date" value={fecha} onChange={(e) => setFecha(e.target.value)}
              className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto" />
          </Entrada>
          <Entrada etiqueta={es('calendario_plataforma')}>
            <input value={plataforma} onChange={(e) => setPlataforma(e.target.value)}
              placeholder="instagram, tiktok..." className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto" />
          </Entrada>
          <Entrada etiqueta={es('calendario_nota')}>
            <input value={nota} onChange={(e) => setNota(e.target.value)}
              className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto" />
          </Entrada>
        </div>
        <Boton variante="exito" onClick={crear} disabled={!titulo.trim() || !fecha}>
          {es('calendario_agregar')}
        </Boton>
      </Tarjeta>

      {eventos.length > 0 && (
        <Tarjeta>
          <Titulo>{es('calendario_proximos')}</Titulo>
          <ul className="mt-3 space-y-1">
            {eventos.map((e) => (
              <li key={e.id} className="flex items-center justify-between gap-2 border border-borde rounded-xl px-3 py-2 text-sm">
                <span className="text-texto">
                  <span className="font-medium">{e.titulo}</span>{' '}
                  <span className="text-texto-suave">{e.fecha}{e.plataforma ? ` · ${e.plataforma}` : ''}</span>
                </span>
                <button aria-label={es('calendario_borrar')} onClick={() => borrar(e.id)}
                  className="text-error min-h-[44px] px-2">✕</button>
              </li>
            ))}
          </ul>
        </Tarjeta>
      )}

      {!cargando && paquetes.length > 0 && (
        <Tarjeta>
          <p className="text-sm text-texto-suave">
            {paquetes.length} {es('accion_exportar').toLowerCase()}
          </p>
          <ul className="mt-2 space-y-1">
            {paquetes.map((p) => (
              <li key={p.id} className="text-sm text-texto">
                #{p.id} · {p.hora_sugerida || '—'} · {p.plataforma || ''}
              </li>
            ))}
          </ul>
        </Tarjeta>
      )}
    </div>
  )
}
