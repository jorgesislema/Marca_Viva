// Proyectos (P18): lista de proyectos y asistente "Nuevo proyecto" (6 pasos).
// Sin textos fijos: todo sale del i18n (ES/EN).

import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post, del } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto, Entrada } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'

const TIPOS = ['video', 'secuencia_animacion', 'set_publicitario']

function tipoClave(tipo) {
  return { video: 'proyectos_tipo_video', secuencia_animacion: 'proyectos_tipo_secuencia', set_publicitario: 'proyectos_tipo_set' }[tipo] || 'proyectos_tipo_video'
}
function tipoDesc(tipo) {
  return { video: 'proyectos_tipo_video_desc', secuencia_animacion: 'proyectos_tipo_secuencia_desc', set_publicitario: 'proyectos_tipo_set_desc' }[tipo] || 'proyectos_tipo_video_desc'
}
function estadoClave(estado) {
  return {
    borrador: 'proyectos_estado_borrador', en_produccion: 'proyectos_estado_en_produccion',
    esperando_aprobacion: 'proyectos_estado_esperando_aprobacion', listo: 'proyectos_estado_listo',
    exportado: 'proyectos_estado_exportado', archivado: 'proyectos_estado_archivado',
  }[estado] || 'proyectos_estado_borrador'
}

function nombreLimpio(nombre) {
  return (nombre || '')
    .normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
    .slice(0, 60) || 'proyecto'
}

const PLATAFORMAS = ['youtube', 'shorts', 'instagram', 'tiktok', 'facebook']
const FORMATOS = { video: ['16:9', '9:16'], secuencia_animacion: ['16:9', '9:16'], set_publicitario: ['1:1', '9:16', '16:9'] }

function AsistenteNuevo({ alCrear }) {
  const { es, marca } = useApp()
  const navigate = useNavigate()
  const [paso, setPaso] = useState(1)
  const [tipo, setTipo] = useState('video')
  const [nombre, setNombre] = useState('')
  const [idea, setIdea] = useState('')
  const [plataformas, setPlataformas] = useState(['youtube'])
  const [formato, setFormato] = useState('16:9')
  const [cantidad, setCantidad] = useState(6)
  const [error, setError] = useState('')
  const [creando, setCreando] = useState(false)
  const [creditosInfo, setCreditosInfo] = useState(null)

  // Paso 6: creditos reales del gobernador (con respaldo 0/5 si falla).
  useEffect(() => {
    if (paso !== 6 || !marca) return
    get(`/api/marcas/${marca.id}/gobernador`)
      .then((g) => setCreditosInfo({
        usados: g?.creditos_usados ?? g?.usados ?? 0,
        max: g?.creditos_max_totales ?? g?.max ?? 5,
      }))
      .catch(() => setCreditosInfo({ usados: 0, max: 5 }))
  }, [paso, marca])

  const fecha = new Date().toISOString().slice(0, 10)
  const rutaPreview = `storage/proyectos/${marca?.id || '<marca>'}/${fecha}_${nombreLimpio(nombre)}/`
  const esSet = tipo === 'set_publicitario'

  const siguiente = () => setPaso((p) => Math.min(6, p + 1))
  const anterior = () => setPaso((p) => Math.max(1, p - 1))

  const crear = async () => {
    if (!marca) { setError(es('error_generico')); return }
    setCreando(true)
    setError('')
    try {
      const p = await post(`/api/marcas/${marca.id}/proyectos`, {
        nombre, tipo, plataformas, cantidad, formato, idea,
      })
      alCrear(p)
      navigate(`/estudio?proyecto=${p.id}`)
    } catch (e) {
      const msg = String(e.message || '')
      setError(msg.includes('espacio') || msg.includes('carpeta') ? es('proyectos_carpeta_error') : msg)
    } finally {
      setCreando(false)
    }
  }

  const togglePlataforma = (p) => {
    setPlataformas((prev) => (prev.includes(p) ? prev.filter((x) => x !== p) : [...prev, p]))
  }

  return (
    <Tarjeta>
      <div className="flex items-center justify-between mb-4">
        <Titulo>{es('proyectos_nuevo')}</Titulo>
        <Insignia>{es('proyectos_paso').replace('{n}', paso)}</Insignia>
      </div>
      <AvisoError mensaje={error} />

      {/* Paso 1: tipo */}
      {paso === 1 && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          {TIPOS.map((t) => (
            <button
              key={t}
              onClick={() => { setTipo(t); setCantidad(t === 'set_publicitario' ? 3 : 6) }}
              className={`text-left rounded-2xl border p-4 min-h-[44px] transition-colors ${tipo === t ? 'border-primario bg-primario/10' : 'border-borde hover:bg-tarjeta'}`}
            >
              <p className="font-medium text-texto">{es(tipoClave(t))}</p>
              <p className="text-xs text-texto-suave mt-1">{es(tipoDesc(t))}</p>
              <p className="text-[11px] text-texto-suave mt-2">
                {t === 'video' ? es('proyectos_costo_video') : es('proyectos_costo_solo_imagenes')}
              </p>
            </button>
          ))}
        </div>
      )}

      {/* Paso 2: marca y nombre */}
      {paso === 2 && (
        <div className="space-y-4">
          <Entrada etiqueta={es('proyectos_marca')}>
            <SelectorMarca />
          </Entrada>
          <Entrada etiqueta={es('proyectos_nombre')}>
            <input
              value={nombre}
              onChange={(e) => setNombre(e.target.value)}
              className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
              placeholder={es('proyectos_nombre')}
            />
          </Entrada>
          {nombre && <p className="text-xs text-texto-suave">{es('proyectos_ruta')}: {rutaPreview}</p>}
        </div>
      )}

      {/* Paso 3: idea */}
      {paso === 3 && (
        <div className="space-y-2">
          <Entrada etiqueta={es('proyectos_idea')}>
            <textarea
              value={idea}
              onChange={(e) => setIdea(e.target.value)}
              rows={4}
              className="w-full rounded-xl border border-borde bg-fondo px-3 py-2 text-sm text-texto"
              placeholder={es('proyectos_idea')}
            />
          </Entrada>
        </div>
      )}

      {/* Paso 4: donde se publica */}
      {paso === 4 && (
        <div className="space-y-4">
          <Entrada etiqueta={es('proyectos_plataformas')}>
            <div className="flex flex-wrap gap-2">
              {PLATAFORMAS.map((p) => (
                <button
                  key={p}
                  onClick={() => togglePlataforma(p)}
                  className={`min-h-[44px] px-3 rounded-xl border text-sm ${plataformas.includes(p) ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}
                >
                  {p}
                </button>
              ))}
            </div>
          </Entrada>
          <Entrada etiqueta={es('proyectos_formato')}>
            <select
              value={formato}
              onChange={(e) => setFormato(e.target.value)}
              className="min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
            >
              {(FORMATOS[tipo] || ['16:9']).map((f) => <option key={f} value={f}>{f}</option>)}
            </select>
          </Entrada>
        </div>
      )}

      {/* Paso 5: cantidad */}
      {paso === 5 && (
        <Entrada etiqueta={esSet ? es('proyectos_piezas') : es('proyectos_tomas')}>
          <input
            type="number"
            min={esSet ? 1 : 4}
            max={esSet ? 20 : 10}
            value={cantidad}
            onChange={(e) => setCantidad(Number(e.target.value))}
            className="w-28 min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
          />
        </Entrada>
      )}

      {/* Paso 6: costo y confirmar */}
      {paso === 6 && (
        <div className="space-y-4">
          <p className="text-sm text-texto-suave">{es('proyectos_costo')}: $0 ({es('modo_prueba_corto')})</p>
          <p className="text-xs text-texto-suave">{es('proyectos_credit_video')
            .replace('{x}', String(creditosInfo?.usados ?? 0))
            .replace('{max}', String(creditosInfo?.max ?? 5))}</p>
          <Boton onClick={crear} disabled={creando || !nombre || !marca} variante="exito">
            {creando ? '...' : es('proyectos_crear')}
          </Boton>
        </div>
      )}

      <div className="flex justify-between mt-6">
        {paso > 1 && <Boton variante="fantasma" onClick={anterior}>{es('proyectos_anterior')}</Boton>}
        {paso < 6 && <Boton onClick={siguiente} disabled={paso === 2 && !nombre}>{es('proyectos_siguiente')}</Boton>}
      </div>
    </Tarjeta>
  )
}

export default function Proyectos() {
  const { es, marca } = useApp()
  const [proyectos, setProyectos] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [nuevo, setNuevo] = useState(false)
  const [confirmarBorrar, setConfirmarBorrar] = useState(null)
  const [textoBorrar, setTextoBorrar] = useState('')
  const [aviso, setAviso] = useState('')
  const [duplicarDe, setDuplicarDe] = useState(null)
  const [tipoDuplicar, setTipoDuplicar] = useState('secuencia_animacion')
  const [ultimoBorrado, setUltimoBorrado] = useState(null)

  const cargar = () => {
    if (!marca) { setCargando(false); return }
    setCargando(true)
    get(`/api/marcas/${marca.id}/proyectos`)
      .then(setProyectos)
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  const abrirCarpeta = async (id) => {
    try {
      await post(`/api/proyectos/${id}/abrir-carpeta`)
      setAviso(es('proyectos_abrir_carpeta_ok'))
    } catch {
      setError(es('error_generico'))
    }
  }

  const archivar = async (id) => {
    try {
      await post(`/api/proyectos/${id}/archivar`)
      setAviso(es('proyectos_archivado'))
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const borrar = async (id) => {
    if (textoBorrar !== confirmarBorrar?.nombre) return
    try {
      await del(`/api/proyectos/${id}?nombre=${encodeURIComponent(textoBorrar)}`)
      setAviso(es('proyectos_borrar_ok'))
      setUltimoBorrado(id)
      setConfirmarBorrar(null)
      setTextoBorrar('')
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const duplicar = async () => {
    if (!duplicarDe) return
    try {
      await post(`/api/proyectos/${duplicarDe.id}/duplicar`, { tipo: tipoDuplicar })
      setAviso(es('proyectos_crear_ok'))
      setDuplicarDe(null)
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const restaurar = async () => {
    if (!ultimoBorrado) return
    try {
      await post(`/api/proyectos/${ultimoBorrado}/restaurar`)
      setAviso(es('proyectos_restaurado_ok'))
      setUltimoBorrado(null)
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const avancePct = (estado) => ({
    borrador: 0, en_produccion: 50, esperando_aprobacion: 75,
    listo: 100, exportado: 100, archivado: 0,
  }[estado] ?? 0)

  const estadoColor = (estado) => ({ aprobado: 'exito', archivado: 'secundario' }[estado] || 'primario')

  if (nuevo) {
    return <AsistenteNuevo alCrear={() => { setNuevo(false); cargar() }} />
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <Titulo>{es('proyectos_titulo')}</Titulo>
        <Boton onClick={() => setNuevo(true)}>{es('proyectos_nuevo')}</Boton>
      </div>
      {aviso && (
        <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 text-sm flex items-center gap-3 flex-wrap">
          <span>{aviso}</span>
          {ultimoBorrado && (
            <Boton variante="fantasma" className="text-xs px-3 py-1" onClick={restaurar}>
              {es('proyectos_deshacer')}
            </Boton>
          )}
        </div>
      )}
      <AvisoError mensaje={error} />

      {cargando && <Esqueleto lineas={4} />}
      {!cargando && proyectos.length === 0 && <EstadoVacio mensaje={es('proyectos_vacio')} />}

      {!cargando && proyectos.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {proyectos.map((p) => (
            <Tarjeta key={p.id} className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <p className="font-medium text-texto">{p.nombre}</p>
                <Insignia color={estadoColor(p.estado)}>{es(estadoClave(p.estado))}</Insignia>
              </div>
              <p className="text-xs text-texto-suave">{es(tipoClave(p.tipo))} · {p.cantidad}{p.formato ? ` · ${p.formato}` : ''}</p>
              <p className="text-xs text-texto-suave">
                {marca?.nombre || ''} · {es('proyectos_avance')}: {avancePct(p.estado)}% · {es('proyectos_gasto')}: ${p.gasto_dinero} / {p.gasto_creditos}
              </p>
              {p.carpeta_ruta && <p className="text-[11px] text-texto-suave break-all">{p.carpeta_ruta}</p>}
              <div className="flex gap-2 flex-wrap">
                <Boton variante="exito" className="text-xs px-3 py-1.5" onClick={() => window.location.href = `/estudio?proyecto=${p.id}`}>{es('proyectos_abrir')}</Boton>
                <Boton variante="secundario" className="text-xs px-3 py-1.5" onClick={() => window.location.href = `/proyectos/${p.id}/guia`}>{es('nav_guia')}</Boton>
                <Boton variante="fantasma" className="text-xs px-3 py-1.5" onClick={() => abrirCarpeta(p.id)}>{es('proyectos_carpeta')}</Boton>
                <Boton variante="fantasma" className="text-xs px-3 py-1.5" onClick={() => { setDuplicarDe(p); setTipoDuplicar(p.tipo === 'video' ? 'secuencia_animacion' : 'video') }}>{es('proyectos_duplicar')}</Boton>
                {p.estado !== 'archivado' && (
                  <Boton variante="fantasma" className="text-xs px-3 py-1.5" onClick={() => archivar(p.id)}>{es('proyectos_archivar')}</Boton>
                )}
                <Boton variante="peligro" className="text-xs px-3 py-1.5" onClick={() => setConfirmarBorrar(p)}>{es('proyectos_borrar')}</Boton>
              </div>
            </Tarjeta>
          ))}
        </div>
      )}

      {duplicarDe && (
        <Tarjeta>
          <p className="text-sm text-texto">{es('proyectos_duplicar_titulo')}: {duplicarDe.nombre}</p>
          <select
            aria-label={es('proyectos_duplicar_titulo')}
            value={tipoDuplicar}
            onChange={(e) => setTipoDuplicar(e.target.value)}
            className="min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto mt-2 w-full"
          >
            {TIPOS.filter((t) => t !== duplicarDe.tipo).map((t) => (
              <option key={t} value={t}>{es(tipoClave(t))}</option>
            ))}
          </select>
          <div className="flex gap-2 mt-3">
            <Boton variante="exito" onClick={duplicar}>{es('proyectos_duplicar')}</Boton>
            <Boton variante="fantasma" onClick={() => setDuplicarDe(null)}>{es('accion_cancelar')}</Boton>
          </div>
        </Tarjeta>
      )}

      {confirmarBorrar && (
        <Tarjeta>
          <p className="text-sm text-texto">{es('proyectos_confirmar_borrar')}</p>
          <input
            value={textoBorrar}
            onChange={(e) => setTextoBorrar(e.target.value)}
            className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto mt-2"
          />
          <div className="flex gap-2 mt-3">
            <Boton variante="peligro" disabled={textoBorrar !== confirmarBorrar.nombre} onClick={() => borrar(confirmarBorrar.id)}>{es('proyectos_borrar')}</Boton>
            <Boton variante="fantasma" onClick={() => { setConfirmarBorrar(null); setTextoBorrar('') }}>{es('accion_cancelar')}</Boton>
          </div>
        </Tarjeta>
      )}
    </div>
  )
}