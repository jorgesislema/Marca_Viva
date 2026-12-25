// Asistente (P15 + P19): sin marca crea la marca en 8 pasos; con marca, el
// asistente de proyecto pide idea, tipo, imagenes y direccion, crea las
// carpetas del proyecto y abre la Guia. Sin textos fijos (i18n ES/EN).

import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, AvisoError, Esqueleto, Insignia } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'

const TOTAL = 8
const TIPOS_PEL = ['video', 'secuencia_animacion', 'set_publicitario']

function tipoTitulo(tipo) {
  return {
    video: 'proyectos_tipo_video',
    secuencia_animacion: 'proyectos_tipo_secuencia',
    set_publicitario: 'proyectos_tipo_set',
  }[tipo] || 'proyectos_tipo_video'
}
function tipoDesc(tipo) {
  return {
    video: 'proyectos_tipo_video_desc',
    secuencia_animacion: 'proyectos_tipo_secuencia_desc',
    set_publicitario: 'proyectos_tipo_set_desc',
  }[tipo] || 'proyectos_tipo_video_desc'
}

function nombreLimpioLocal(nombre) {
  return (nombre || '')
    .normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
    .slice(0, 60) || 'proyecto'
}

// ------------------------------------------------------------ proyecto
function AsistenteProyecto({ marca }) {
  const { es } = useApp()
  const nav = useNavigate()
  const [mensajes, setMensajes] = useState([{ rol: 'asistente', texto: es('asistente_pel_saludo') }])
  const [paso, setPaso] = useState('idea') // idea | tipo | imagenes | carpeta | listo
  const [texto, setTexto] = useState('')
  const [idea, setIdea] = useState('')
  const [tipo, setTipo] = useState('video')
  const [imagenes, setImagenes] = useState([])
  const [carpeta, setCarpeta] = useState('')
  const [error, setError] = useState('')
  const [creando, setCreando] = useState(false)
  const [proyecto, setProyecto] = useState(null)
  const [baseAjuste, setBaseAjuste] = useState('')
  const [carpetaBase, setCarpetaBase] = useState('')
  const [pegadaCarpeta, setPegadaCarpeta] = useState('')
  const [mostrarPegarCarpeta, setMostrarPegarCarpeta] = useState(false)
  const finRef = useRef(null)

  useEffect(() => {
    get('/api/ajustes/carpeta-proyectos')
      .then((r) => { if (r && r.ruta) setBaseAjuste(r.ruta) })
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (finRef.current) finRef.current.scrollIntoView({ behavior: 'smooth' })
  }, [mensajes])

  const decir = (rol, textoMsj) => setMensajes((prev) => [...prev, { rol, texto: textoMsj }])

  const fecha = new Date().toISOString().slice(0, 10)
  const carpetaFinal = carpeta.trim() || nombreLimpioLocal(idea).slice(0, 40) || 'mi-proyecto'
  const baseVigente = carpetaBase || baseAjuste || 'storage/proyectos'
  const rutaPreview = `${baseVigente}/${nombreLimpioLocal(marca.nombre || 'marca')}/${fecha}_${nombreLimpioLocal(carpetaFinal)}/`

  const elegirVentanaCarpeta = async () => {
    try {
      const r = await post('/api/sistema/elegir-carpeta', {})
      if (r.ruta) setCarpetaBase(r.ruta)
    } catch {
      setMostrarPegarCarpeta(true)
    }
  }

  const responderIdea = () => {
    const t = texto.trim()
    if (!t) return
    decir('usuario', t)
    setIdea(t)
    setCarpeta(nombreLimpioLocal(t).slice(0, 40) || 'mi-proyecto')
    decir('asistente', es('asistente_pel_idea_ok').replace('{resumen}', t.slice(0, 90)))
    setTexto('')
    setPaso('tipo')
  }

  const elegirTipo = (tt) => {
    setTipo(tt)
    decir('usuario', es(tipoTitulo(tt)))
    decir('asistente', es('asistente_pel_imagenes_q'))
    setPaso('imagenes')
  }

  const sinImagenes = () => {
    decir('usuario', es('asistente_pel_no_tengo'))
    decir('asistente', es('asistente_pel_carpeta_q'))
    setPaso('carpeta')
  }

  const alSubir = (e) => {
    const f = e.target.files && e.target.files[0]
    if (!f) return
    const lector = new FileReader()
    lector.onload = () => {
      setImagenes((prev) => [...prev, { nombre: f.name, contenido_base64: String(lector.result || '') }])
      decir('usuario', es('asistente_pel_imagen_guardada').replace('{nombre}', f.name))
      decir('asistente', es('asistente_pel_carpeta_q'))
      setPaso('carpeta')
    }
    lector.readAsDataURL(f)
    e.target.value = ''
  }

  const usarRuta = () => {
    const t = texto.trim()
    if (!t) return
    setImagenes((prev) => [...prev, { nombre: 'referencia', nota: t }])
    decir('usuario', t)
    decir('asistente', es('asistente_pel_carpeta_q'))
    setTexto('')
    setPaso('carpeta')
  }

  const crearCarpetas = async () => {
    setCreando(true)
    setError('')
    try {
      const p = await post(`/api/marcas/${marca.id}/proyectos`, {
        nombre: carpetaFinal,
        tipo,
        plataformas: [],
        cantidad: tipo === 'set_publicitario' ? 3 : 6,
        formato: tipo === 'set_publicitario' ? '1:1' : (tipo === 'video' ? '16:9' : '9:16'),
        idea,
        carpeta_base: carpetaBase,
      })
      setProyecto(p)
      if (imagenes.length > 0) {
        await post(`/api/proyectos/${p.id}/referencias`, { items: imagenes })
      }
      // Dejar la idea sembrada en la Guia del proyecto recien creado.
      try { await post(`/api/proyectos/${p.id}/guia/idea`, { texto: idea }) } catch { /* la Guia puede pedirtela de nuevo */ }
      decir('usuario', es('asistente_pel_crear_btn'))
      decir('asistente', es('asistente_pel_carpetas_ok').replace('{ruta}', p.carpeta_ruta))
      setPaso('listo')
    } catch (err) {
      setError(err.message || es('error_generico'))
    } finally {
      setCreando(false)
    }
  }

  const pasosUi = [
    { clave: 'idea', etiqueta: 'guia_idea' },
    { clave: 'tipo', etiqueta: 'proyectos_seleccionar' },
    { clave: 'imagenes', etiqueta: 'asistente_pel_paso_imagenes' },
    { clave: 'carpeta', etiqueta: 'asistente_pel_paso_carpeta' },
    { clave: 'listo', etiqueta: 'guia_paquete' },
  ]
  const orden = ['idea', 'tipo', 'imagenes', 'carpeta', 'listo']
  const indicePaso = orden.indexOf(paso)

  return (
    <Tarjeta>
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <Titulo>{es('nav_guia')}</Titulo>
        <div className="flex gap-1 flex-wrap">
          {pasosUi.map((p, i) => (
            <Insignia key={p.clave} color={i === indicePaso ? 'primario' : i < indicePaso ? 'exito' : 'secundario'}>
              {es(p.etiqueta)}
            </Insignia>
          ))}
        </div>
      </div>

      <div className="space-y-3 max-h-[26rem] overflow-y-auto pr-2 mt-4">
        {mensajes.map((m, i) => (
          <div key={i} className={`flex ${m.rol === 'usuario' ? 'justify-end' : 'justify-start'}`}>
            <div
              className={`max-w-[85%] rounded-2xl px-4 py-2 text-sm ${
                m.rol === 'usuario'
                  ? 'bg-primario text-primario-contraste'
                  : 'bg-tarjeta border border-borde'
              }`}
            >
              {m.texto}
            </div>
          </div>
        ))}
        <div ref={finRef} />
      </div>

      <AvisoError mensaje={error} />

      {paso === 'idea' && (
        <div className="flex items-end gap-2 mt-4">
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); responderIdea() }
            }}
            rows={3}
            placeholder={es('guia_idea_label')}
            className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 py-2 text-sm text-texto"
          />
          <Boton onClick={responderIdea} disabled={!texto.trim()}>{es('chat_enviar')}</Boton>
        </div>
      )}

      {paso === 'tipo' && (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mt-4">
          {TIPOS_PEL.map((t) => (
            <button
              key={t}
              onClick={() => elegirTipo(t)}
              className="text-left rounded-2xl border border-borde p-4 min-h-[44px] hover:bg-tarjeta transition-colors"
            >
              <p className="font-medium text-texto">{es(tipoTitulo(t))}</p>
              <p className="text-xs text-texto-suave mt-1">{es(tipoDesc(t))}</p>
              <p className="text-[11px] text-texto-suave mt-2">
                {t === 'video' ? es('proyectos_costo_video') : es('proyectos_costo_solo_imagenes')}
              </p>
            </button>
          ))}
        </div>
      )}

      {paso === 'imagenes' && (
        <div className="mt-4 space-y-2">
          <div className="flex gap-2 flex-wrap items-end">
            <label className="inline-flex items-center justify-center gap-2 min-h-[44px] px-4 rounded-xl font-medium bg-primario text-white cursor-pointer">
              {es('asistente_pel_subir')}
              <input type="file" accept="image/*" className="sr-only" onChange={alSubir} />
            </label>
            <Boton variante="fantasma" onClick={sinImagenes}>{es('asistente_pel_no_tengo')}</Boton>
          </div>
          <div className="flex gap-2">
            <input
              value={texto}
              onChange={(e) => setTexto(e.target.value)}
              placeholder={es('asistente_pel_usar_ruta')}
              className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
            />
            <Boton variante="secundario" onClick={usarRuta} disabled={!texto.trim()}>{es('asistente_pel_usar_ruta')}</Boton>
          </div>
        </div>
      )}

      {paso === 'carpeta' && (
        <div className="mt-4 space-y-2">
          <input
            value={carpeta}
            onChange={(e) => setCarpeta(e.target.value)}
            placeholder={es('proyectos_nombre')}
            className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
          />
          <p className="text-xs text-texto-suave break-all">{es('carpeta_se_creara_en').replace('{ruta}', rutaPreview)}</p>
          <div className="flex gap-2 flex-wrap">
            <Boton variante="fantasma" onClick={elegirVentanaCarpeta}>{es('elegir_otra_carpeta')}</Boton>
          </div>
          {carpetaBase && <p className="text-xs text-acento">{es('carpeta_aviso')}</p>}
          {mostrarPegarCarpeta && (
            <div className="flex gap-2 flex-wrap">
              <input
                value={pegadaCarpeta}
                onChange={(e) => setPegadaCarpeta(e.target.value)}
                placeholder={es('carpeta_pegar_ayuda')}
                className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
              />
              <Boton variante="secundario" onClick={() => setCarpetaBase(pegadaCarpeta)} disabled={!pegadaCarpeta.trim()}>
                {es('guardar_aqui')}
              </Boton>
            </div>
          )}
          <Boton variante="exito" onClick={crearCarpetas} disabled={creando}>
            {creando ? '...' : es('asistente_pel_crear_btn')}
          </Boton>
        </div>
      )}

      {paso === 'listo' && proyecto && (
        <Boton onClick={() => nav(`/proyectos/${proyecto.id}/guia`)} className="mt-4">
          {es('asistente_pel_abrir_guia')}
        </Boton>
      )}
    </Tarjeta>
  )
}

// ------------------------------------------------------------ marca (P15)
function AsistenteMarcaOriginal() {
  const { es, setMarca } = useApp()
  const nav = useNavigate()
  const [sesion, setSesion] = useState(null)
  const [texto, setTexto] = useState('')
  const [cargando, setCargando] = useState(true)
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  const [candidatos, setCandidatos] = useState([])
  const [creando, setCreando] = useState(false)
  const [modoReal, setModoReal] = useState(null)
  const [iaOk, setIaOk] = useState(() => {
    try { return localStorage.getItem('mv_ia_ok') === '1' } catch { return false }
  })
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

  // Modo IA del backend (salud): chip informativo y confirmacion de gasto real.
  useEffect(() => {
    get('/api/salud')
      .then((s) => setModoReal(s.modo_simulado === false))
      .catch(() => setModoReal(false))
  }, [])

  useEffect(() => {
    if (finRef.current) finRef.current.scrollIntoView({ behavior: 'smooth' })
  }, [sesion?.mensajes])

  const enviar = async (accion = '', textoMensaje = null, aprobadoForzado = false) => {
    if (!sesion || (enviando && !aprobadoForzado)) return
    // Guarda: si llega un evento de clic por error, no meterlo en el cuerpo JSON.
    if (typeof accion !== 'string') accion = ''
    const cuerpo = { accion, idioma: 'es' }
    if (textoMensaje !== null) cuerpo.texto = textoMensaje
    if (!accion && !(texto || '').trim()) return
    setEnviando(true)
    setError('')
    try {
      const s = await post(`/api/asistente-marca/sesiones/${sesion.id}/mensaje`, {
        ...cuerpo,
        texto: accion ? '' : texto,
        aprobado_gasto: aprobadoForzado || iaOk,
      })
      // Modo real sin aprobacion: confirmar una vez y reintentar con gasto ok.
      if (s.requiere_aprobacion) {
        if (window.confirm(es('asistente_ia_confirmar'))) {
          setIaOk(true)
          try { localStorage.setItem('mv_ia_ok', '1') } catch { /* sin storage */ }
          return enviar(accion, textoMensaje, true)
        }
        setSesion(s)
        return
      }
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
      if (r.ok) {
        // Activar la marca recien creada: la pantalla pasa sola al asistente
        // de proyecto (idea -> tipo -> imagenes -> carpeta -> Guia).
        try {
          const m = await get(`/api/marcas/${r.marca_id}`)
          setMarca(m)
        } catch { /* el selector de marca la puede activar a mano */ }
        nav('/asistente')
      }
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
    <>
      <Tarjeta>
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <Titulo>{es('asistente_titulo')}</Titulo>
          {sesion && (
            <Insignia color="secundario">
              {es('asistente_paso').replace('{n}', Math.min(paso, TOTAL)).replace('{max}', TOTAL)}
            </Insignia>
          )}
          {modoReal !== null && (
            <Insignia color={modoReal ? 'primario' : 'secundario'}>
              {es(modoReal ? 'asistente_ia_real' : 'asistente_ia_simulada')}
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
              <Boton onClick={() => enviar()} disabled={enviando}>{es('chat_enviar')}</Boton>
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
    </>
  )
}

export function AsistenteContenido() {
  const { marca } = useApp()
  return marca ? <AsistenteProyecto marca={marca} /> : <AsistenteMarcaOriginal />
}

export default function AsistenteMarca() {
  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <SelectorMarca />
      </div>
      <AsistenteContenido />
    </div>
  )
}
