// AsistenteMarca (P15 asistente): chat que llena la marca en 8 pasos.
// Izquierda el chat; derecha el borrador en vivo; barra de avance de pasos.

import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, AvisoError, Esqueleto, Insignia } from '../components/ui.jsx'

const TOTAL = 8

export default function AsistenteMarca() {
  const { es } = useApp()
  const nav = useNavigate()
  const [sesion, setSesion] = useState(null)
  const [texto, setTexto] = useState('')
  const [cargando, setCargando] = useState(true)
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  const [candidatos, setCandidatos] = useState([])
  const [creando, setCreando] = useState(false)
  const finRef = useRef(null)

  const iniciar = async () => {
    try {
      const s = await post('/api/asistente-marca/sesiones', { idioma: 'es' })
      setSesion(s)
    } catch {
      setError(es('error_red'))
    } finally {
      setCargando(false)
    }
  }
  useEffect(() => { iniciar() }, [])

  useEffect(() => {
    if (finRef.current) finRef.current.scrollIntoView({ behavior: 'smooth' })
  }, [sesion?.mensajes])

  const enviar = async (accion = '', textoMensaje = null) => {
    if (!sesion || enviando) return
    const cuerpo = { accion, idioma: 'es' }
    if (textoMensaje !== null) cuerpo.texto = textoMensaje
    if (!accion && !(texto || '').trim()) return
    setEnviando(true)
    setError('')
    try {
      const s = await post(`/api/asistente-marca/sesiones/${sesion.id}/mensaje`, {
        ...cuerpo,
        texto: accion ? '' : texto,
      })
      setSesion(s)
      setTexto('')
      if (s.borrador?.candidatos) setCandidatos(s.borrador.candidatos)
    } catch (err) {
      setError(err.message || es('error_generico'))
    } finally {
      setEnviando(false)
    }
  }

  const generarCandidatos = async () => {
    if (!sesion) return
    setEnviando(true)
    setError('')
    try {
      const r = await post(`/api/asistente-marca/sesiones/${sesion.id}/personaje/candidatos`, {
        aprobado_gasto: true, // en modo simulado no gasta; el costo real pide confirmar
      })
      setCandidatos(r.candidatos)
      const s = await get(`/api/asistente-marca/sesiones/${sesion.id}`)
      setSesion(s)
    } catch (err) {
      setError(err.message || es('error_generico'))
    } finally {
      setEnviando(false)
    }
  }

  const elegirAncla = async (ruta) => {
    if (!sesion) return
    try {
      const s = await post(`/api/asistente-marca/sesiones/${sesion.id}/personaje/elegir`, { ruta })
      setSesion(s)
    } catch (err) {
      setError(err.message || es('error_generico'))
    }
  }

  const crearMarca = async () => {
    if (!sesion || creando) return
    setCreando(true)
    setError('')
    try {
      const r = await post(`/api/asistente-marca/sesiones/${sesion.id}/crear`, {})
      if (r.ok) nav('/marcas')
    } catch (err) {
      setError(err.message || es('error_generico'))
    } finally {
      setCreando(false)
    }
  }

  const borrador = sesion?.borrador || {}
  const campos = Object.entries(borrador).filter(([k]) => !['candidatos', 'ancla_ruta'].includes(k))
  const paso = sesion?.paso || 1
  const completa = sesion?.estado === 'completa'

  return (
    <div className="space-y-6">
      <Tarjeta>
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <Titulo>{es('asistente_titulo')}</Titulo>
          {sesion && (
            <Insignia color="secundario">
              {es('asistente_paso').replace('{n}', Math.min(paso, TOTAL)).replace('{max}', TOTAL)}
            </Insignia>
          )}
        </div>
        {/* Barra de avance */}
        <div className="mt-3 h-2 rounded-full bg-borde overflow-hidden">
          <div
            className="h-full bg-primario transition-all"
            style={{ width: `${(Math.min(paso, TOTAL) / TOTAL) * 100}%` }}
          />
        </div>
      </Tarjeta>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chat */}
        <Tarjeta>
          {cargando ? (
            <Esqueleto lineas={5} />
          ) : (
            <div className="space-y-3 max-h-[26rem] overflow-y-auto pr-2">
              {(sesion?.mensajes || []).map((m, i) => (
                <div key={i} className={`flex ${m.rol === 'usuario' ? 'justify-end' : 'justify-start'}`}>
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-2 text-sm ${
                      m.rol === 'usuario'
                        ? 'bg-primario text-primario-contraste'
                        : 'bg-tarjeta border border-borde'
                    }`}
                  >
                    {m.texto}
                    {m.sugerido && (
                      <span className="block text-[10px] mt-1 opacity-80">
                        ({es('asistente_sugerido_etiqueta')})
                      </span>
                    )}
                  </div>
                </div>
              ))}
              <div ref={finRef} />
            </div>
          )}

          {!completa && (
            <div className="flex items-end gap-2 mt-4">
              <textarea
                value={texto}
                onChange={(e) => setTexto(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); enviar() }
                }}
                rows={2}
                placeholder={es('chat_escribir')}
                className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 py-2 text-sm text-texto"
              />
              <Boton onClick={enviar} disabled={enviando}>{es('chat_enviar')}</Boton>
            </div>
          )}
          {!completa && (
            <div className="flex gap-2 mt-2">
              <Boton variante="fantasma" onClick={() => enviar('no_se')} disabled={enviando}>
                {es('asistente_no_se')}
              </Boton>
            </div>
          )}
          <AvisoError mensaje={error} />
        </Tarjeta>

        {/* Borrador + candidatos + crear */}
        <Tarjeta>
          <Titulo>{es('asistente_borrador')}</Titulo>
          <div className="mt-3 space-y-2">
            {campos.length === 0 && <p className="text-sm text-texto-suave">{es('empty_sin_datos')}</p>}
            {campos.map(([k, v]) => (
              <div key={k} className="flex items-start justify-between gap-2 border border-borde rounded-xl px-3 py-2">
                <div className="min-w-0">
                  <p className="text-xs text-texto-suave capitalize">{k.replace(/_/g, ' ')}</p>
                  <p className="text-sm text-texto break-words">
                    {typeof v === 'object' ? JSON.stringify(v) : String(v)}
                  </p>
                </div>
                <Insignia color="secundario">
                  {es(sesion?.respuestas?.[k] ? 'asistente_dicho_por_ti' : 'asistente_sugerido_etiqueta')}
                </Insignia>
              </div>
            ))}
          </div>

          {candidatos.length > 0 && (
            <div className="mt-4">
              <p className="text-sm font-medium text-texto mb-2">{es('asistente_crear_final')} — {es('asistente_elegir_ancla')}</p>
              <div className="grid grid-cols-3 gap-2">
                {candidatos.map((c) => (
                  <button
                    key={c}
                    onClick={() => elegirAncla(c)}
                    className={`rounded-xl border p-1 ${
                      borrador.ancla_ruta === c ? 'border-primario' : 'border-borde'
                    }`}
                  >
                    <img src={`/api/archivo?ruta=${encodeURIComponent(c)}`} alt={es('chat_imagen')} className="rounded-lg object-cover aspect-square" />
                  </button>
                ))}
              </div>
            </div>
          )}

          <div className="flex gap-2 mt-4 flex-wrap">
            {!candidatos.length && (
              <Boton variante="secundario" onClick={generarCandidatos} disabled={enviando}>
                {es('asistente_generar_candidatos')}
              </Boton>
            )}
            {completa && borrador.ancla_ruta && (
              <Boton onClick={crearMarca} disabled={creando}>
                {es('asistente_crear_final')}
              </Boton>
            )}
            {!completa && (
              <Boton variante="fantasma" onClick={() => nav('/marcas')}>
                {es('asistente_seguir_despues')}
              </Boton>
            )}
          </div>
        </Tarjeta>
      </div>
    </div>
  )
}
