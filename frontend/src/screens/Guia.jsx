// Guia (P19): de la idea al paquete, paso a paso. Una sola pantalla dentro
// del proyecto: barra de pasos, un boton grande por paso, Editar y otra
// version. Nada avanza ni gasta sin "Aprobar y seguir". Sin textos fijos.

import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { get, post, patch, del } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto } from '../components/ui.jsx'

export default function Guia() {
  const { es, marca } = useApp()
  const { proyectoId } = useParams()
  const [estado, setEstado] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [idea, setIdea] = useState('')
  const [respuesta, setRespuesta] = useState('')
  const [pregunta, setPregunta] = useState(null)
  const [plan, setPlan] = useState(null)
  const [editando, setEditando] = useState(null)
  const [borradores, setBorradores] = useState({})
  const [generando, setGenerando] = useState({})
  const [cantidadPlan, setCantidadPlan] = useState(6)
  const [aviso, setAviso] = useState('')

  const cargar = () => {
    setCargando(true)
    get(`/api/proyectos/${proyectoId}/guia`)
      .then((g) => {
        setEstado(g)
        setIdea(g.datos?.idea || '')
        if (g.datos?.plan) {
          setPlan(g.datos.plan)
          setCantidadPlan(g.datos.plan.cantidad || 6)
        }
      })
      .catch((e) => setError(e.message || es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [proyectoId])

  const paso = estado?.paso_actual || 1
  const total = estado?.pasos?.length || 8
  const pasoClave = estado?.pasos?.[paso - 1] || 'guia_idea'

  const enviarIdea = async () => {
    setError('')
    try {
      const r = await post(`/api/proyectos/${proyectoId}/guia/idea`, { texto: idea })
      setPregunta(r.pregunta ? { ...r } : null)
      setRespuesta('')
      if (r.resumen) setAviso(es('guia_resumen'))
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const responder = async (valorPersonalizado) => {
    if (!pregunta) return
    const valor = typeof valorPersonalizado === 'string' ? valorPersonalizado : respuesta
    try {
      const r = await post(`/api/proyectos/${proyectoId}/guia/respuesta`, {
        clave: pregunta.clave, valor,
      })
      setPregunta(r.pregunta ? { ...r } : null)
      setRespuesta('')
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const armarPlan = async () => {
    try {
      const r = await post(`/api/proyectos/${proyectoId}/guia/plan`, {
        resumen: estado?.datos?.resumen || [],
        cantidad: Number(cantidadPlan) || undefined,
      })
      setPlan(r)
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const crearLista = async (aprobadoForzado = false) => {
    // Guarda: un evento de clic jamas debe colarse como aprobado_gasto.
    const aprobado = aprobadoForzado === true
    const iaOk = aprobado || (() => {
      try { return localStorage.getItem(`mv_ia_ok_${proyectoId}`) === '1' } catch { return false }
    })()
    try {
      const r = await post(`/api/proyectos/${proyectoId}/lista`, {
        plan: { ...(plan || {}), cantidad: Number(cantidadPlan) || (plan?.cantidad || 6) },
        aprobado_gasto: iaOk,
      })
      setAviso(['simulado', 'plantillas'].includes(r.escenas_modo) ? es('escenas_modo_prueba') : es('guia_lista'))
      cargar()
    } catch (e) {
      if (String(e.message || '').includes('IA_REAL_SIN_APROBAR') && window.confirm(es('asistente_ia_confirmar'))) {
        try { localStorage.setItem(`mv_ia_ok_${proyectoId}`, '1') } catch { /* sin storage */ }
        return crearLista(true)
      }
      setError(e.message || es('error_generico'))
    }
  }

  const aprobarLista = async () => {
    const lista = estado?.lista
    if (!lista) return
    try {
      await post(`/api/proyectos/${proyectoId}/lista/aprobar`, { version: lista.version })
      setAviso(es('guia_aprobar_lista'))
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const empezarEditar = (f) => {
    setBorradores((prev) => ({
      ...prev,
      [f.id]: { que_pasa: f.que_pasa || '', prompt_imagen: f.prompt_imagen || '' },
    }))
    setEditando(f.id)
  }

  const guardarFila = async (id) => {
    try {
      await patch(`/api/proyectos/${proyectoId}/lista/${id}`, borradores[id] || {})
      setEditando(null)
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const moverFila = async (id, direccion) => {
    try {
      await post(`/api/proyectos/${proyectoId}/lista/${id}/mover`, { direccion })
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const rehacerFila = async (id) => {
    try {
      await post(`/api/proyectos/${proyectoId}/lista/${id}/rehacer`)
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const borrarFila = async (id) => {
    if (!window.confirm(es('guia_confirmar_borrar_fila'))) return
    try {
      await del(`/api/proyectos/${proyectoId}/lista/${id}`)
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const agregarFila = async () => {
    try {
      await post(`/api/proyectos/${proyectoId}/lista/filas`, {})
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const generarParte = async (n) => {
    setGenerando((prev) => ({ ...prev, [n]: true }))
    setError('')
    try {
      await post(`/api/proyectos/${proyectoId}/partes/${n}/generar`, { aprobado_gasto: false })
      setAviso(es('guia_parte_generada'))
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) } finally {
      setGenerando((prev) => ({ ...prev, [n]: false }))
    }
  }

  const aprobarParte = async (n) => {
    try {
      await post(`/api/proyectos/${proyectoId}/partes/${n}/aprobar`)
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const aprobarBaratas = async () => {
    try {
      await post(`/api/proyectos/${proyectoId}/partes/baratas/aprobar`)
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  const pausar = async () => {
    try { await post(`/api/proyectos/${proyectoId}/pausar`); cargar() } catch (e) { setError(e.message || es('error_generico')) }
  }
  const reanudar = async () => {
    try { await post(`/api/proyectos/${proyectoId}/reanudar`); cargar() } catch (e) { setError(e.message || es('error_generico')) }
  }
  const volverA = async (destino) => {
    try { await post(`/api/proyectos/${proyectoId}/guia/retroceder`, { paso: destino }); cargar() } catch (e) { setError(e.message || es('error_generico')) }
  }
  const hacerPaquete = async () => {
    try {
      await post(`/api/proyectos/${proyectoId}/paquete`)
      setAviso(es('guia_paquete_hecho'))
      cargar()
    } catch (e) { setError(e.message || es('error_generico')) }
  }

  if (cargando && !estado) return <div className="mt-6"><Esqueleto lineas={6} /></div>
  if (!marca) return <EstadoVacio mensaje={es('guia_no_sin_marca')} />
  if (!estado) return <EstadoVacio mensaje={es('empty_sin_datos')} />

  const filas = estado.filas || []

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <Titulo>{es('guia_titulo')}</Titulo>
        <div className="flex gap-2">
          <Boton variante="fantasma" onClick={() => volverA(paso - 1)} disabled={paso <= 1}>{es('proyectos_anterior')}</Boton>
          <Boton variante="fantasma" onClick={pausar}>{es('guia_pausar')}</Boton>
          <Boton variante="fantasma" onClick={reanudar}>{es('guia_reanudar')}</Boton>
        </div>
      </div>
      {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 text-sm">{aviso}</div>}
      <AvisoError mensaje={error} />

      {/* Barra de pasos */}
      <div className="flex gap-1 overflow-x-auto pb-1">
        {estado.pasos.map((pk, i) => (
          <Insignia key={pk} color={i + 1 === paso ? 'primario' : i + 1 < paso ? 'exito' : 'secundario'}>
            {es(pk)}
          </Insignia>
        ))}
      </div>

      {/* Paso 1: Idea */}
      {paso === 1 && (
        <Tarjeta>
          <Titulo>{es('guia_idea')}</Titulo>
          <textarea
            value={idea}
            onChange={(e) => setIdea(e.target.value)}
            rows={5}
            className="w-full mt-3 rounded-xl border border-borde bg-fondo px-3 py-2 text-sm text-texto"
            placeholder={es('guia_idea_label')}
          />
          <Boton onClick={enviarIdea} className="mt-3">{es('guia_idea_btn')}</Boton>
          {pregunta && (
            <div className="mt-4 border border-borde rounded-xl p-3 space-y-2">
              <p className="text-sm font-medium text-texto">{es(pregunta.pregunta)}</p>
              <div className="flex flex-wrap gap-2">
                {(pregunta.sugerencias || []).map((s) => (
                  <button key={s} onClick={() => responder(es(s))}
                    className="min-h-[44px] px-3 rounded-xl border border-borde text-sm text-texto hover:bg-tarjeta">
                    {es(s)}
                  </button>
                ))}
                <button onClick={() => responder(es('guia_no_se'))}
                  className="min-h-[44px] px-3 rounded-xl border border-borde text-sm text-texto-suave hover:bg-tarjeta">
                  {es('guia_no_se')}
                </button>
              </div>
              <input
                value={respuesta}
                onChange={(e) => setRespuesta(e.target.value)}
                className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
              />
              <Boton onClick={() => responder()} disabled={!respuesta}>{es('guia_respuesta_btn')}</Boton>
            </div>
          )}
          {estado.datos?.resumen && (
            <div className="mt-4 border border-borde rounded-xl p-3">
              <p className="text-sm font-medium text-texto">{es('guia_resumen')}</p>
              {estado.datos.resumen.map((linea, i) => (
                <p key={i} className="text-sm text-texto-suave">{linea}</p>
              ))}
              {!pregunta && (
                <Boton onClick={armarPlan} className="mt-3">{es('guia_aprobar_seguir')}</Boton>
              )}
            </div>
          )}
        </Tarjeta>
      )}

      {/* Paso 2: Plan */}
      {paso === 2 && (
        <Tarjeta>
          <Titulo>{es('guia_plan')}</Titulo>
          <div className="flex items-center gap-2 mt-3">
            <label className="text-sm text-texto">{es('guia_plan_cantidad')}</label>
            <input
              type="number" min="1" max="20" value={cantidadPlan}
              onChange={(e) => setCantidadPlan(Number(e.target.value))}
              className="w-24 min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
            />
          </div>
          {plan && (
            <div className="text-sm text-texto-suave mt-2 space-y-1">
              <p>{es('guia_plan_duracion')}: {plan.duracion}s · {es('proyectos_formato')}: {(plan.formatos || []).join(', ')}</p>
              <p>{es('guia_costo_imagenes')}: ${plan.costo_imagenes ?? 0} ({es('modo_prueba_corto')})</p>
              <p>{es('guia_costo_video_ia')}: ${plan.costo_video_ia ?? 0} ({plan.video_ia ? es('proyectos_costo_video') : es('proyectos_costo_solo_imagenes')})</p>
            </div>
          )}
          <div className="flex gap-2 mt-4 flex-wrap">
            <Boton variante="fantasma" onClick={() => volverA(1)}>{es('proyectos_anterior')}</Boton>
            {!plan && <Boton onClick={armarPlan}>{es('guia_aprobar_seguir')}</Boton>}
            {plan && <Boton onClick={() => crearLista()}>{es('guia_aprobar_seguir')}</Boton>}
          </div>
        </Tarjeta>
      )}

      {/* Paso 3: Lista de prompts */}
      {paso === 3 && (
        <Tarjeta>
          <Titulo>{es('guia_lista')}</Titulo>
          {filas.length === 0 ? (
            <Boton onClick={() => crearLista()} className="mt-3">{es('guia_aprobar_seguir')}</Boton>
          ) : (
            <>
              <div className="mt-3 space-y-2">
                {filas.map((f) => (
                  <div key={f.id} className="border border-borde rounded-xl p-2 text-sm space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <p className="font-medium text-texto">{es('guia_lista_fila').replace('{n}', f.numero)}</p>
                      {f.marcada_revisor && <Insignia color="error">{es('guia_revision')}</Insignia>}
                    </div>
                    {editando === f.id ? (
                      <div className="space-y-1">
                        <input
                          value={borradores[f.id]?.que_pasa || ''}
                          onChange={(e) => setBorradores((prev) => ({ ...prev, [f.id]: { ...prev[f.id], que_pasa: e.target.value } }))}
                          placeholder={es('guia_que_pasa')}
                          className="w-full rounded-lg border border-borde bg-fondo px-2 py-1 text-xs text-texto"
                        />
                        <textarea
                          value={borradores[f.id]?.prompt_imagen || ''}
                          onChange={(e) => setBorradores((prev) => ({ ...prev, [f.id]: { ...prev[f.id], prompt_imagen: e.target.value } }))}
                          placeholder={es('guia_prompt')}
                          rows={2}
                          className="w-full rounded-lg border border-borde bg-fondo px-2 py-1 text-xs text-texto"
                        />
                        <div className="flex gap-2">
                          <Boton variante="exito" className="text-xs px-3 py-1" onClick={() => guardarFila(f.id)}>{es('estudio_guardar')}</Boton>
                          <Boton variante="fantasma" className="text-xs px-3 py-1" onClick={() => setEditando(null)}>{es('accion_cancelar')}</Boton>
                        </div>
                      </div>
                    ) : (
                      <>
                        <p className="text-xs text-texto-suave">{f.que_pasa}</p>
                        <p className="text-xs text-texto-suave">{f.prompt_imagen}</p>
                        <div className="flex gap-2 flex-wrap">
                          <Boton variante="fantasma" className="text-xs px-3 py-1" onClick={() => empezarEditar(f)}>{es('guia_editar')}</Boton>
                          <Boton variante="fantasma" className="text-xs px-3 py-1" onClick={() => rehacerFila(f.id)}>{es('guia_otra_version')}</Boton>
                          <Boton variante="fantasma" className="text-xs px-3 py-1" onClick={() => moverFila(f.id, 'subir')}>{es('guia_subir')}</Boton>
                          <Boton variante="fantasma" className="text-xs px-3 py-1" onClick={() => moverFila(f.id, 'bajar')}>{es('guia_bajar')}</Boton>
                          <Boton variante="peligro" className="text-xs px-3 py-1" onClick={() => borrarFila(f.id)}>{es('proyectos_borrar')}</Boton>
                        </div>
                      </>
                    )}
                  </div>
                ))}
              </div>
              <div className="flex gap-2 mt-4 flex-wrap">
                <Boton variante="fantasma" onClick={() => volverA(2)}>{es('proyectos_anterior')}</Boton>
                <Boton variante="fantasma" onClick={agregarFila}>{es('guia_agregar_parte')}</Boton>
                <Boton variante="exito" onClick={aprobarLista}>{es('guia_aprobar_lista')}</Boton>
                <Boton variante="fantasma" onClick={aprobarBaratas}>{es('guia_aprobar_baratas')}</Boton>
              </div>
            </>
          )}
        </Tarjeta>
      )}

      {/* Pasos 4-7: generar y aprobar cada parte */}
      {paso >= 4 && paso <= 7 && filas.length > 0 && (
        <Tarjeta>
          <Titulo>{es(pasoClave)}</Titulo>
          {filas.length > 0 && (
            <div className="mt-3 space-y-1">
              <p className="text-sm text-texto-suave">
                {es('guia_progreso')
                  .replace('{hechas}', String(filas.filter((f) => f.estado === 'aprobado').length))
                  .replace('{total}', String(filas.length))}
              </p>
              <div className="h-2 rounded-full bg-borde overflow-hidden" role="progressbar"
                aria-valuemin={0} aria-valuemax={100}
                aria-valuenow={Math.round((filas.filter((f) => f.estado === 'aprobado').length / filas.length) * 100)}>
                <div className="h-full bg-primario transition-all"
                  style={{ width: `${Math.round((filas.filter((f) => f.estado === 'aprobado').length / filas.length) * 100)}%` }} />
              </div>
            </div>
          )}
          {estado.lista && !estado.lista.congelada && (
            <Boton variante="exito" onClick={aprobarLista} className="mt-3">{es('guia_aprobar_lista')}</Boton>
          )}
          <div className="mt-3 space-y-2">
            {filas.map((f) => (
              <div key={f.id} className="border border-borde rounded-xl p-2 text-sm space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <p className="font-medium text-texto">{es('guia_lista_fila').replace('{n}', f.numero)}</p>
                  <Insignia color={f.estado === 'aprobado' ? 'exito' : 'secundario'}>{es('guia_estado')}: {f.estado}</Insignia>
                </div>
                <p className="text-xs text-texto-suave">{f.prompt_imagen}</p>
                <p className="text-xs text-texto-suave">{es('guia_costo')}: ${f.costo}</p>
                {f.resultado_ruta && (
                  <img src={`/api/archivo?ruta=${encodeURIComponent(f.resultado_ruta)}`}
                    alt={es('guia_lista_fila').replace('{n}', f.numero)}
                    className="rounded-lg w-full h-40 object-cover" />
                )}
                {f.puntajes && Object.keys(f.puntajes).length > 0 && (
                  <div className="flex gap-1 flex-wrap">
                    {Object.entries(f.puntajes).map(([k, v]) => (
                      <Insignia key={k} color={v >= 0.75 ? 'exito' : 'error'}>{k}: {v}</Insignia>
                    ))}
                  </div>
                )}
                {f.continuidad != null && (
                  <p className="text-xs text-texto-suave">{es('guia_continuidad')}: {f.continuidad}</p>
                )}
                {f.continuidad_detalle && Object.keys(f.continuidad_detalle).length > 0 && (
                  <p className="text-[11px] text-texto-suave">
                    {Object.entries(f.continuidad_detalle).map(([k, v]) => `${k}: ${v}`).join(' · ')}
                  </p>
                )}
                {generando[f.numero] && (
                  <div className="space-y-1">
                    <progress className="w-full accent-primario" aria-label={es('guia_generando')} />
                    <p className="text-xs text-texto-suave">{es('guia_generando')}</p>
                  </div>
                )}
                {editando === f.id ? (
                  <div className="space-y-1">
                    <textarea
                      value={borradores[f.id]?.prompt_imagen || ''}
                      onChange={(e) => setBorradores((prev) => ({ ...prev, [f.id]: { ...prev[f.id], prompt_imagen: e.target.value } }))}
                      rows={2}
                      className="w-full rounded-lg border border-borde bg-fondo px-2 py-1 text-xs text-texto"
                    />
                    <div className="flex gap-2">
                      <Boton variante="exito" className="text-xs px-3 py-1" onClick={() => guardarFila(f.id)}>{es('estudio_guardar')}</Boton>
                      <Boton variante="fantasma" className="text-xs px-3 py-1" onClick={() => setEditando(null)}>{es('accion_cancelar')}</Boton>
                    </div>
                  </div>
                ) : (
                  <div className="flex gap-2 flex-wrap">
                    <Boton variante="fantasma" disabled={!!generando[f.numero]} className="text-xs px-3 py-1" onClick={() => generarParte(f.numero)}>{es('guia_generar')}</Boton>
                    {f.resultado_ruta && (
                      <Boton variante="fantasma" disabled={!!generando[f.numero]} className="text-xs px-3 py-1" onClick={() => generarParte(f.numero)}>{es('guia_probar_otra')}</Boton>
                    )}
                    <Boton variante="fantasma" className="text-xs px-3 py-1" onClick={() => empezarEditar(f)}>{es('guia_editar')}</Boton>
                    <Boton variante="exito" className="text-xs px-3 py-1" disabled={!f.resultado_ruta} onClick={() => aprobarParte(f.numero)}>{es('guia_aprobar_parte')}</Boton>
                  </div>
                )}
              </div>
            ))}
          </div>
          <div className="flex gap-2 mt-4 flex-wrap">
            <Boton variante="fantasma" onClick={() => volverA(3)}>{es('proyectos_anterior')}</Boton>
            <Boton variante="fantasma" onClick={aprobarBaratas}>{es('guia_aprobar_baratas')}</Boton>
          </div>
        </Tarjeta>
      )}

      {/* Paso 8: Paquete */}
      {paso === 8 && (
        <Tarjeta>
          <Titulo>{es('guia_paquete')}</Titulo>
          <p className="text-sm text-texto-suave mt-2">{es('guia_paquete_hecho')}</p>
          <div className="flex gap-2 mt-4 flex-wrap">
            <Boton variante="fantasma" onClick={() => volverA(7)}>{es('proyectos_anterior')}</Boton>
            <Boton onClick={hacerPaquete}>{es('guia_exportar')}</Boton>
          </div>
        </Tarjeta>
      )}
    </div>
  )
}