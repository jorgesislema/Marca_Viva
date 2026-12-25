// Estudio (P10): secuencia de tomas, puntajes del validador, Puerta 2.

import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'
import { InsigniaOriginalidad } from '../components/InsigniaOriginalidad.jsx'

export default function Estudio() {
  const { es, marca } = useApp()
  const nav = useNavigate()
  const [params] = useSearchParams()
  const [secuencia, setSecuencia] = useState(null)
  const [video, setVideo] = useState(null)
  const [tomas, setTomas] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  // P17 Tarea 2: guion editable de tomas (texto s-s, duracion, accion, encuadre).
  const [editando, setEditando] = useState(null)
  const [borradores, setBorradores] = useState({})
  const [guardando, setGuardando] = useState(false)
  // P18: proyectos y adaptacion del Estudio al tipo.
  const [proyectos, setProyectos] = useState([])
  const [proyectoId, setProyectoId] = useState(Number(params.get('proyecto')) || 0)
  const [piezasSet, setPiezasSet] = useState([])

  const proyecto = proyectos.find((p) => p.id === proyectoId) || proyectos[0] || null
  const tipo = proyecto ? proyecto.tipo : 'video'
  const esSet = tipo === 'set_publicitario'
  const esSecuencia = tipo === 'secuencia_animacion'

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    Promise.all([
      get(`/api/marcas/${marca.id}/piezas?tipo=secuencia`),
      get(`/api/marcas/${marca.id}/puertas/2`),
      get(`/api/marcas/${marca.id}/piezas?tipo=video`),
      get(`/api/marcas/${marca.id}/proyectos`),
      get(`/api/marcas/${marca.id}/piezas?tipo=imagen`),
    ])
      .then(([piezas, puerta2, videos, proys, imagenes]) => {
        setProyectos(proys || [])
        // P18: el Estudio muestra SOLO las piezas del proyecto elegido.
        const enProyecto = (arr) => (proyectoId ? (arr || []).filter((x) => x.proyecto_id === proyectoId) : (arr || []))
        const piezasP = enProyecto(piezas)
        const videosP = enProyecto(videos)
        const seq = piezasP.find((p) => p.estado === 'esperando_puerta_2') || piezasP[0] || null
        setSecuencia(seq)
        const vid = videosP.find((v) => v.estado === 'esperando_puerta_3') || videosP[0] || null
        setVideo(vid)
        setPiezasSet(enProyecto(imagenes))
        if (seq) {
          return get(`/api/marcas/${marca.id}/piezas/${seq.id}/tomas`).then((ts) => {
            setTomas(ts)
            setBorradores(Object.fromEntries(ts.map((t) => [
              t.id,
              { texto: t.texto || '', duracion: t.duracion || 3, accion: t.accion || '', encuadre: t.encuadre || '' },
            ])))
          })
        }
        setTomas([])
        setBorradores({})
      })
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca, proyectoId])

  const cambiar = (id, campo, valor) => {
    setBorradores((prev) => ({ ...prev, [id]: { ...prev[id], [campo]: valor } }))
  }

  const guardarToma = async (id) => {
    if (!marca || !secuencia) return
    setGuardando(true)
    try {
      await fetch(`/api/marcas/${marca.id}/piezas/${secuencia.id}/tomas/${id}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(borradores[id] || {}),
      })
      setEditando(null)
      cargar()
    } catch {
      setError(es('error_generico'))
    } finally {
      setGuardando(false)
    }
  }

  const generar = async () => {
    if (!marca) return
    setCargando(true)
    setError('')
    try {
      await post(`/api/marcas/${marca.id}/orquestador`, { tipo: 'producir', idioma: 'es' })
      await cargar()
    } catch {
      setError(es('error_generico'))
      setCargando(false)
    }
  }

  const aprobarToma = async (tomaId) => {
    if (!marca || !secuencia) return
    try {
      await post(`/api/marcas/${marca.id}/piezas/${secuencia.id}/tomas/${tomaId}/aprobar`, { decision: 'aprobado' })
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const aprobarSecuencia = async () => {
    if (!marca || !secuencia) return
    try {
      const r = await post(`/api/marcas/${marca.id}/puertas/2/aprobar`, {
        items: [{ objeto_tipo: 'pieza', objeto_id: secuencia.id }],
        usuario: 'cliente',
      })
      setAviso(r.resumen || '')
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const animar = async (modo) => {
    if (!marca || !secuencia) return
    try {
      const r = await post(`/api/marcas/${marca.id}/piezas/${secuencia.id}/animar`, {
        modo, aprobado_para_gasto: false,
      })
      setAviso(r.resumen || '')
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <SelectorMarca />
        <div className="flex items-center gap-2 flex-wrap">
          {proyectos.length > 0 && (
            <select
              aria-label={es('proyectos_titulo')}
              value={proyecto ? proyecto.id : 0}
              onChange={(e) => setProyectoId(Number(e.target.value))}
              className="min-h-[44px] rounded-xl border border-borde bg-tarjeta px-2 text-sm text-texto"
            >
              {proyectos.map((p) => (
                <option key={p.id} value={p.id}>{p.nombre} ({p.tipo})</option>
              ))}
            </select>
          )}
          {!esSet && <Boton onClick={generar}>{es('estudio_generar')}</Boton>}
        </div>
      </div>

      <Tarjeta>
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <Titulo>{esSet ? es('proyectos_tipo_set') : es('estudio_tomas')}</Titulo>
          {secuencia && !esSet && <InsigniaOriginalidad piezaId={secuencia.id} marcaId={marca?.id || 0} />}
        </div>
        {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 mt-3 text-sm">{aviso}</div>}
        <AvisoError mensaje={error} />

        {cargando && <div className="mt-4"><Esqueleto lineas={4} /></div>}

        {/* P18: set publicitario -> cuadricula de piezas sin tomas ni continuidad. */}
        {!cargando && esSet && (
          <div className="mt-4">
            <p className="text-sm text-texto-suave mb-3">{es('proyectos_tipo_set_desc')}</p>
            {piezasSet.length === 0 ? (
              <EstadoVacio mensaje={es('empty_sin_datos')} />
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {piezasSet.map((pz) => (
                  <div key={pz.id} className="border border-borde rounded-xl overflow-hidden">
                    <div className="aspect-square bg-borde flex items-center justify-center">
                      {pz.ruta ? (
                        <img src={`/api/archivo?ruta=${encodeURIComponent(pz.ruta)}`} alt={pz.nombre || ''} className="w-full h-full object-cover" />
                      ) : (
                        <span className="text-texto-suave">{pz.tipo}</span>
                      )}
                    </div>
                    <div className="p-3 flex items-center justify-between gap-2">
                      <p className="text-sm font-medium text-texto">{pz.nombre || pz.tipo}</p>
                      <InsigniaOriginalidad piezaId={pz.id} marcaId={marca?.id || 0} />
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {!cargando && !esSet && !secuencia && (
          <div className="mt-4">
            <EstadoVacio
              mensaje={es('vacio_crear_proyecto')}
              accion={<Boton onClick={() => nav('/proyectos')}>{es('proyectos_nuevo')}</Boton>}
            />
          </div>
        )}

        {!cargando && !esSet && secuencia && (
          <>
            <div className="mt-4 border border-borde rounded-xl p-3 space-y-2">
              <p className="text-sm font-medium text-texto">{es('estudio_guion')}</p>
              {tomas.map((to) => (
                <div key={to.id} className="border border-borde rounded-xl p-2 text-sm space-y-1">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-texto font-medium">
                      {es('estudio_toma').replace('{n}', to.numero)}
                      {to.continuidad != null && (
                        <span className="text-texto-suave ml-2">
                          {es('estudio_continuidad')}: {to.continuidad}
                        </span>
                      )}
                      {to.continuidad_detalle && Object.keys(to.continuidad_detalle).length > 0 && (
                        <span className="text-texto-suave ml-2 text-xs">
                          {Object.entries(to.continuidad_detalle).map(([k, v]) => `${k}: ${v}`).join(' · ')}
                        </span>
                      )}
                    </p>
                    {editando === to.id ? (
                      <Boton onClick={() => guardarToma(to.id)} disabled={guardando} variante="exito">
                        {es('estudio_guardar')}
                      </Boton>
                    ) : (
                      <Boton onClick={() => setEditando(to.id)} variante="fantasma">
                        {es('estudio_editar')}
                      </Boton>
                    )}
                  </div>
                  {editando === to.id ? (
                    <div className="space-y-1">
                      <input
                        value={borradores[to.id]?.accion || ''}
                        onChange={(e) => cambiar(to.id, 'accion', e.target.value)}
                        placeholder={es('estudio_accion')}
                        className="w-full rounded-lg border border-borde bg-fondo px-2 py-1 text-sm text-texto"
                      />
                      <textarea
                        value={borradores[to.id]?.texto || ''}
                        onChange={(e) => cambiar(to.id, 'texto', e.target.value)}
                        rows={2}
                        placeholder={es('estudio_texto')}
                        className="w-full rounded-lg border border-borde bg-fondo px-2 py-1 text-sm text-texto"
                      />
                      <div className="flex gap-2 items-center">
                        <input
                          value={borradores[to.id]?.duracion || ''}
                          onChange={(e) => cambiar(to.id, 'duracion', Number(e.target.value))}
                          type="number" min="1" max="10"
                          className="w-20 rounded-lg border border-borde bg-fondo px-2 py-1 text-sm text-texto"
                        />
                        <span className="text-texto-suave text-xs">{es('estudio_segundos')}</span>
                        <input
                          value={borradores[to.id]?.encuadre || ''}
                          onChange={(e) => cambiar(to.id, 'encuadre', e.target.value)}
                          placeholder={es('estudio_encuadre')}
                          className="flex-1 rounded-lg border border-borde bg-fondo px-2 py-1 text-sm text-texto"
                        />
                      </div>
                    </div>
                  ) : (
                    <p className="text-texto-suave text-xs">
                      {(borradores[to.id]?.texto || to.texto || '').slice(0, 90)}
                    </p>
                  )}
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-4">
              {tomas.map((to) => (
                <div key={to.id} className="border border-borde rounded-xl overflow-hidden">
                  <div className="aspect-video bg-borde flex items-center justify-center">
                    {to.keyframe_ruta ? (
                      <img src={`/api/archivo?ruta=${encodeURIComponent(to.keyframe_ruta)}`} alt={es('estudio_toma').replace('{n}', to.numero)} className="w-full h-full object-cover" />
                    ) : (
                      <span className="text-texto-suave">{es('estudio_toma').replace('{n}', to.numero)}</span>
                    )}
                  </div>
                  <div className="p-3">
                    <div className="flex items-center justify-between">
                      <p className="text-sm font-medium text-texto">{to.encuadre}</p>
                      <Insignia color={to.estado === 'aprobada' ? 'exito' : to.estado === 'escalada' ? 'aviso' : 'secundario'}>
                        {to.estado}
                      </Insignia>
                    </div>
                    {to.puntajes && Object.keys(to.puntajes).length > 0 && (
                      <div className="flex gap-2 mt-2 flex-wrap">
                        {Object.entries(to.puntajes).map(([k, v]) => (
                          <Insignia key={k} color={v >= to.umbral ? 'exito' : 'error'}>{k}: {v}</Insignia>
                        ))}
                      </div>
                    )}
                    {to.estado !== 'aprobada' && (
                      <Boton variante="exito" className="mt-3 w-full" onClick={() => aprobarToma(to.id)}>
                        {es('estudio_aprobar')}
                      </Boton>
                    )}
                  </div>
                </div>
              ))}
            </div>

            {!cargando && video && video.ruta && (
              <div className="mt-5 border border-borde rounded-xl overflow-hidden">
                <div className="aspect-video bg-borde">
                  <video
                    controls
                    src={`/api/archivo?ruta=${encodeURIComponent(video.ruta)}`}
                    className="w-full h-full object-contain"
                  />
                </div>
                <div className="p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-medium text-texto">{es('estudio_video')}</p>
                    <InsigniaOriginalidad piezaId={video.id} marcaId={marca?.id || 0} />
                  </div>
                  <p className="text-xs text-texto-suave">{es('estudio_video_aviso')}</p>
                </div>
              </div>
            )}

            <div className="flex gap-2 mt-5 flex-wrap">
              <Boton variante="secundario" onClick={aprobarSecuencia}>{es('accion_aprobar')} secuencia</Boton>
              <Boton onClick={() => animar('gratis')}>{es('estudio_animar_gratis')}</Boton>
              {!esSecuencia && (
                <Boton variante="fantasma" onClick={() => animar('ia')} title={es('estudio_costo_ia')}>
                  {es('estudio_animar_ia')}
                </Boton>
              )}
            </div>
          </>
        )}
      </Tarjeta>
    </div>
  )
}
