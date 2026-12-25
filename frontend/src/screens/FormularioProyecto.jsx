// Formulario "Nuevo proyecto" (P22): una sola pagina en blanco con ayuda
// del agente. Reemplaza el asistente de 6 pantallas (P18) y la entrevista
// del Paso 1 de la Guia (P19). Sin textos fijos (i18n ES/EN).

import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post, put } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError } from '../components/ui.jsx'

const PLATAFORMAS = [
  { codigo: 'youtube', clave: 'plat_youtube' },
  { codigo: 'shorts', clave: 'plat_shorts' },
  { codigo: 'tiktok', clave: 'plat_tiktok' },
  { codigo: 'reels', clave: 'plat_reels' },
  { codigo: 'instagram_post', clave: 'plat_instagram_post' },
  { codigo: 'facebook', clave: 'plat_facebook' },
]
const TIPOS_FORM = [
  { codigo: 'video', clave: 'form_tipo_video', icono: '🎬' },
  { codigo: 'secuencia_animacion', clave: 'form_tipo_secuencia', icono: '🎞️' },
  { codigo: 'set_publicitario', clave: 'form_tipo_set', icono: '🖼️' },
]
const ERRORES_I18N = {
  nombre_requerido: 'err_nombre_requerido',
  nombre_largo: 'err_nombre_largo',
  marca_requerida: 'err_marca_requerida',
  marca_no_encontrada: 'err_marca_no_encontrada',
  descripcion_requerida: 'err_descripcion_requerida',
  descripcion_larga: 'err_descripcion_larga',
  tipo_requerido: 'err_tipo_requerido',
  tipo_invalido: 'err_tipo_requerido',
  plataformas_requeridas: 'err_plataformas_requeridas',
  plataforma_invalida: 'err_plataformas_requeridas',
  duracion_requerida: 'err_duracion_requerida',
  duracion_max_shorts: 'err_duracion_max_shorts',
  cantidad_invalida: 'err_cantidad_invalida',
  idioma_requerido: 'err_idioma_requerido',
  idioma_invalido: 'err_idioma_requerido',
  texto_invalido: 'err_texto_invalido',
  guion_requerido: 'err_guion_requerido',
  prompts_requeridos: 'err_prompts_requeridos',
}

function nombreLimpio(nombre) {
  return (nombre || '')
    .normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
    .slice(0, 60) || 'proyecto'
}

function Campo({ id, etiqueta, error, children, resaltado = false }) {
  return (
    <div id={id} className={`space-y-1 rounded-xl ${resaltado ? 'ring-2 ring-acento p-1 transition' : ''}`}>
      <span className="block text-sm font-medium text-texto">{etiqueta}</span>
      {children}
      {error && <p className="text-sm text-error">{error}</p>}
    </div>
  )
}

export default function FormularioProyecto({ alCancelar, alCreado }) {
  const { es, marca: marcaActiva, idioma } = useApp()
  const nav = useNavigate()
  const [form, setForm] = useState(() => ({
    nombre: '', marca_id: marcaActiva?.id || '', descripcion: '', tipo: '',
    plataformas: [], duracion_segundos: 30, cantidad: 3, idioma: marcaActiva?.idioma || idioma || 'es',
    voz: false, voz_nombre: 'voz_a', subtitulos: false, texto_modo: 'ia',
    guion: '', prompts_texto: '', imagenes: [], usar_personaje: true,
    carpeta_base: '', video_ia_clave: false,
  }))
  const [marcas, setMarcas] = useState([])
  const [errores, setErrores] = useState({})
  const [errorGeneral, setErrorGeneral] = useState('')
  const [creando, setCreando] = useState(false)
  const [creditos, setCreditos] = useState(null)
  const [baseAjuste, setBaseAjuste] = useState('')
  const [mostrarPegarCarpeta, setMostrarPegarCarpeta] = useState(false)
  const [pegadaCarpeta, setPegadaCarpeta] = useState('')
  const [pendiente, setPendiente] = useState(null)
  const [resaltados, setResaltados] = useState({})
  // Agente
  const [agenteAbierto, setAgenteAbierto] = useState(false)
  const [mensajesAgente, setMensajesAgente] = useState([])
  const [textoAgente, setTextoAgente] = useState('')
  const [opcionesAgente, setOpcionesAgente] = useState([])
  const [iaOk, setIaOk] = useState(() => {
    try { return localStorage.getItem('mv_ia_ok_form') === '1' } catch { return false }
  })
  const ultimoGuardado = useRef('')

  const set = (campo, valor) => setForm((prev) => ({ ...prev, [campo]: valor }))

  useEffect(() => {
    get('/api/marcas').then(setMarcas).catch(() => {})
    get('/api/ajustes/carpeta-proyectos').then((r) => { if (r && r.ruta) setBaseAjuste(r.ruta) }).catch(() => {})
    get('/api/formulario-proyecto/borrador')
      .then((r) => {
        const b = r && r.formulario
        if (b && Object.keys(b).length > 0) setPendiente(b)
      })
      .catch(() => {})
  }, [])

  useEffect(() => {
    if (!form.marca_id) return
    get(`/api/marcas/${form.marca_id}/gobernador`)
      .then((g) => setCreditos({ x: g.video_restantes, max: g.video_creditos_max ?? 5 }))
      .catch(() => setCreditos({ x: 0, max: 5 }))
    get(`/api/marcas/${form.marca_id}/ficha_sonora`)
      .then((f) => { if (f && f.voz) set('voz_nombre', f.voz) })
      .catch(() => {})
  }, [form.marca_id])

  // Borrador: guardar cada 5 s sin cambios pendientes de guardar.
  useEffect(() => {
    const t = setTimeout(() => {
      const actual = JSON.stringify(form)
      if (actual === ultimoGuardado.current) return
      ultimoGuardado.current = actual
      put('/api/formulario-proyecto/borrador', { formulario: form }).catch(() => {})
    }, 5000)
    return () => clearTimeout(t)
  }, [form])

  const marcaElegida = marcas.find((m) => m.id === Number(form.marca_id))
  const fecha = new Date().toISOString().slice(0, 10)
  const baseVigente = form.carpeta_base || baseAjuste || 'storage/proyectos'
  const rutaPreview = `${baseVigente}/${nombreLimpio(marcaElegida?.nombre || 'marca')}/${fecha}_${nombreLimpio(form.nombre || 'proyecto')}/`
  const esSet = form.tipo === 'set_publicitario'
  const esVideo = form.tipo === 'video'
  const duracionLarga = (form.plataformas.includes('shorts') || form.plataformas.includes('reels'))
    && Number(form.duracion_segundos) > 60

  const elegirTipo = (tipo) => {
    const defaults = {
      video: { plataformas: ['youtube'], duracion_segundos: 30, voz: true, subtitulos: true },
      secuencia_animacion: { plataformas: ['shorts'], duracion_segundos: 30, voz: false, subtitulos: false },
      set_publicitario: { plataformas: ['instagram_post'], cantidad: 3, voz: false, subtitulos: false },
    }[tipo]
    setForm((prev) => ({ ...prev, tipo, ...defaults }))
    setErrores((prev) => ({ ...prev, tipo: undefined, duracion_segundos: undefined }))
  }

  const togglePlataforma = (codigo) => {
    set('plataformas', form.plataformas.includes(codigo)
      ? form.plataformas.filter((p) => p !== codigo)
      : [...form.plataformas, codigo])
  }

  const elegirVentanaCarpeta = async () => {
    try {
      const r = await post('/api/sistema/elegir-carpeta', {})
      if (r.ruta) set('carpeta_base', r.ruta)
    } catch {
      setMostrarPegarCarpeta(true)
    }
  }

  const limpiar = async () => {
    if (!window.confirm(es('form_limpiar_confirmar'))) return
    setForm((prev) => ({
      ...prev, nombre: '', descripcion: '', tipo: '', plataformas: [],
      duracion_segundos: 30, cantidad: 3, guion: '', prompts_texto: '', imagenes: [],
    }))
    setErrores({})
    try { await put('/api/formulario-proyecto/borrador', { formulario: {} }) } catch { /* noop */ }
    ultimoGuardado.current = '{}'
  }

  const aplicarCambiosAgente = (cambios) => {
    if (!cambios || Object.keys(cambios).length === 0) return
    setForm((prev) => ({ ...prev, ...cambios }))
    const nuevos = Object.fromEntries(Object.keys(cambios).map((k) => [k, true]))
    setResaltados(nuevos)
    setTimeout(() => setResaltados({}), 1200)
  }

  const enviarAyuda = async (mensajeTexto, forzado = false) => {
    const texto = (mensajeTexto || '').trim()
    if (!texto) return
    setMensajesAgente((prev) => [...prev, { rol: 'usuario', texto }])
    setTextoAgente('')
    try {
      const r = await post('/api/formulario-proyecto/ayuda', {
        formulario: form, mensaje: texto, aprobado_gasto: forzado || iaOk,
      })
      if (r.requiere_aprobacion) {
        if (window.confirm(es('asistente_ia_confirmar'))) {
          setIaOk(true)
          try { localStorage.setItem('mv_ia_ok_form', '1') } catch { /* noop */ }
          return enviarAyuda(texto, true)
        }
        return
      }
      aplicarCambiosAgente(r.campos_actualizados || {})
      setOpcionesAgente(r.opciones || [])
      if (r.respuesta) setMensajesAgente((prev) => [...prev, { rol: 'asistente', texto: r.respuesta }])
    } catch (e) {
      setErrorGeneral(e.message || es('error_generico'))
    }
  }

  const enviar = async (forzado = false) => {
    setErrorGeneral('')
    try {
      const v = await post('/api/formulario-proyecto/validar', { formulario: form })
      const errs = (v && v.errores) || {}
      if (Object.keys(errs).length > 0) {
        setErrores(errs)
        const primero = Object.keys(errs)[0]
        setTimeout(() => {
          const el = document.getElementById(`campo-${primero}`)
          if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' })
        }, 50)
        return
      }
      setErrores({})
      setCreando(true)
      const r = await post('/api/formulario-proyecto/crear', {
        formulario: form, aprobado_gasto: forzado || iaOk,
      })
      if (r.requiere_aprobacion) {
        setCreando(false)
        if (window.confirm(es('asistente_ia_confirmar'))) {
          setIaOk(true)
          try { localStorage.setItem('mv_ia_ok_form', '1') } catch { /* noop */ }
          return enviar(true)
        }
        return
      }
      try { await put('/api/formulario-proyecto/borrador', { formulario: {} }) } catch { /* noop */ }
      if (alCreado) alCreado(r)
      nav(`/proyectos/${r.proyecto_id}/guia`)
    } catch (e) {
      setErrorGeneral(e.message || es('error_generico'))
    } finally {
      setCreando(false)
    }
  }

  const alSubirImagenes = (e) => {
    const archivos = Array.from(e.target.files || []).slice(0, 4)
    archivos.forEach((f) => {
      const lector = new FileReader()
      lector.onload = () => {
        setForm((prev) => ({
          ...prev,
          imagenes: [...prev.imagenes, { nombre: f.name, contenido_base64: String(lector.result || '') }].slice(0, 4),
        }))
      }
      lector.readAsDataURL(f)
    })
    e.target.value = ''
  }

  const errTxt = (campo) => {
    const clave = errores[campo]
    if (!clave) return ''
    return es(ERRORES_I18N[clave] || clave)
  }

  const inputCls = 'w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto'

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <Titulo>{es('proyectos_nuevo')}</Titulo>
        <Boton variante="secundario" onClick={() => setAgenteAbierto(true)}>{es('form_ayudame')}</Boton>
      </div>

      {pendiente && (
        <Tarjeta className="flex items-center justify-between gap-2 flex-wrap">
          <p className="text-sm text-texto">{es('form_borrador_pendiente')}</p>
          <div className="flex gap-2">
            <Boton onClick={() => setForm((prev) => ({ ...prev, ...pendiente }))}>{es('form_seguir')}</Boton>
            <Boton variante="fantasma" onClick={() => { setPendiente(null); limpiar() }}>{es('form_descartar')}</Boton>
          </div>
        </Tarjeta>
      )}

      <AvisoError mensaje={errorGeneral} alReintentar={() => setErrorGeneral('')} />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 items-start">
        <Tarjeta className="lg:col-span-2 space-y-5">
          <Campo id="campo-nombre" etiqueta={es('proyectos_nombre')} error={errTxt('nombre')} resaltado={!!resaltados.nombre}>
            <input maxLength={60} value={form.nombre} onChange={(e) => set('nombre', e.target.value)}
              className={inputCls} placeholder={es('proyectos_nombre')} />
          </Campo>

          <Campo id="campo-marca_id" etiqueta={es('proyectos_marca')} error={errTxt('marca_id')}>
            {marcas.length === 0 ? (
              <Boton variante="secundario" onClick={() => nav('/asistente')}>{es('sin_marca_boton')}</Boton>
            ) : (
              <select value={form.marca_id} onChange={(e) => set('marca_id', Number(e.target.value))} className={inputCls}>
                <option value="">...</option>
                {marcas.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
              </select>
            )}
          </Campo>

          <Campo id="campo-descripcion" etiqueta={es('form_descripcion')} error={errTxt('descripcion')} resaltado={!!resaltados.descripcion}>
            <textarea maxLength={2000} rows={4} value={form.descripcion}
              onChange={(e) => set('descripcion', e.target.value)} className={`${inputCls} py-2`} />
            <p className="text-xs text-texto-suave text-right">{form.descripcion.length}/2000</p>
          </Campo>

          <Campo id="campo-tipo" etiqueta={es('proyectos_seleccionar')} error={errTxt('tipo')} resaltado={!!resaltados.tipo}>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {TIPOS_FORM.map((t) => (
                <button key={t.codigo} onClick={() => elegirTipo(t.codigo)}
                  className={`text-left rounded-2xl border p-3 min-h-[44px] ${form.tipo === t.codigo ? 'border-primario bg-primario/10' : 'border-borde hover:bg-tarjeta'}`}>
                  <span className="block text-xl" aria-hidden="true">{t.icono}</span>
                  <span className="block font-medium text-sm text-texto mt-1">{es(t.clave)}</span>
                </button>
              ))}
            </div>
          </Campo>

          <Campo id="campo-plataformas" etiqueta={es('proyectos_plataformas')} error={errTxt('plataformas')} resaltado={!!resaltados.plataformas}>
            <div className="flex flex-wrap gap-2">
              {PLATAFORMAS.map((p) => (
                <button key={p.codigo} onClick={() => togglePlataforma(p.codigo)} aria-pressed={form.plataformas.includes(p.codigo)}
                  className={`min-h-[44px] px-3 rounded-xl border text-sm ${form.plataformas.includes(p.codigo) ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>
                  {es(p.clave)}
                </button>
              ))}
            </div>
          </Campo>

          {!esSet && (
            <Campo id="campo-duracion_segundos" etiqueta={es('form_duracion')} error={errTxt('duracion_segundos') || (duracionLarga ? es('err_duracion_max_shorts') : '')} resaltado={!!resaltados.duracion_segundos}>
              <div className="flex gap-2 flex-wrap items-center">
                {[15, 30, 60, 180].map((n) => (
                  <button key={n} onClick={() => set('duracion_segundos', n)} aria-pressed={Number(form.duracion_segundos) === n}
                    className={`min-h-[44px] px-3 rounded-xl border text-sm ${Number(form.duracion_segundos) === n ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>
                    {n === 180 ? es('form_3min') : `${n} s`}
                  </button>
                ))}
                <input type="number" min="1" value={form.duracion_segundos}
                  onChange={(e) => set('duracion_segundos', Number(e.target.value))}
                  aria-label={es('form_otra')} className="w-24 min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto" />
              </div>
            </Campo>
          )}

          {esSet && (
            <Campo id="campo-cantidad" etiqueta={es('form_cantidad')} error={errTxt('cantidad')} resaltado={!!resaltados.cantidad}>
              <input type="number" min="1" max="20" value={form.cantidad}
                onChange={(e) => set('cantidad', Number(e.target.value))} className="w-28 min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto" />
            </Campo>
          )}

          <Campo id="campo-idioma" etiqueta={es('idioma')} error={errTxt('idioma')} resaltado={!!resaltados.idioma}>
            <select value={form.idioma} onChange={(e) => set('idioma', e.target.value)} className={inputCls}>
              <option value="es">ES</option>
              <option value="en">EN</option>
            </select>
          </Campo>

          {!esSet && (
            <>
              <Campo id="campo-voz" etiqueta={es('form_voz')} resaltado={!!resaltados.voz}>
                <div className="flex gap-2 items-center flex-wrap">
                  <button onClick={() => set('voz', true)} aria-pressed={form.voz}
                    className={`min-h-[44px] px-3 rounded-xl border text-sm ${form.voz ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>{es('proyectos_si')}</button>
                  <button onClick={() => set('voz', false)} aria-pressed={!form.voz}
                    className={`min-h-[44px] px-3 rounded-xl border text-sm ${!form.voz ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>{es('proyectos_no')}</button>
                  {form.voz && (
                    <select value={form.voz_nombre} onChange={(e) => set('voz_nombre', e.target.value)} className="min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto">
                      {['voz_a', 'voz_b', 'voz_c'].map((v) => <option key={v} value={v}>{v}</option>)}
                    </select>
                  )}
                </div>
              </Campo>
              {form.voz && (
                <Campo id="campo-subtitulos" etiqueta={es('form_subtitulos')} resaltado={!!resaltados.subtitulos}>
                  <div className="flex gap-2">
                    <button onClick={() => set('subtitulos', true)} aria-pressed={form.subtitulos}
                      className={`min-h-[44px] px-3 rounded-xl border text-sm ${form.subtitulos ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>{es('proyectos_si')}</button>
                    <button onClick={() => set('subtitulos', false)} aria-pressed={!form.subtitulos}
                      className={`min-h-[44px] px-3 rounded-xl border text-sm ${!form.subtitulos ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>{es('proyectos_no')}</button>
                  </div>
                </Campo>
              )}
            </>
          )}

          <Campo id="campo-texto_modo" etiqueta={es('form_texto_titulo')} error={errTxt('texto_modo')} resaltado={!!resaltados.texto_modo}>
            <div className="flex flex-col gap-2">
              {[
                { codigo: 'ia', clave: 'form_texto_ia' },
                { codigo: 'guion', clave: 'form_texto_guion' },
                { codigo: 'prompts', clave: 'form_texto_prompts' },
              ].map((o) => (
                <button key={o.codigo} onClick={() => set('texto_modo', o.codigo)} aria-pressed={form.texto_modo === o.codigo}
                  className={`text-left min-h-[44px] px-3 rounded-xl border text-sm ${form.texto_modo === o.codigo ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>
                  {es(o.clave)}
                </button>
              ))}
            </div>
            {form.texto_modo === 'guion' && (
              <textarea rows={5} value={form.guion} onChange={(e) => set('guion', e.target.value)}
                placeholder={es('form_texto_guion')} className={`${inputCls} py-2 mt-2`} />
            )}
            {form.texto_modo === 'prompts' && (
              <textarea rows={5} value={form.prompts_texto} onChange={(e) => set('prompts_texto', e.target.value)}
                placeholder={es('form_texto_prompts')} className={`${inputCls} py-2 mt-2`} />
            )}
          </Campo>

          <Campo id="campo-imagenes" etiqueta={es('form_imagenes')}>
            <div className="space-y-2">
              <label className="inline-flex items-center justify-center gap-2 min-h-[44px] px-4 rounded-xl font-medium bg-primario text-white cursor-pointer">
                {es('asistente_pel_subir')}
                <input type="file" accept="image/*" multiple className="sr-only" onChange={alSubirImagenes} />
              </label>
              {form.imagenes.map((im, i) => (
                <p key={i} className="text-sm text-texto flex items-center gap-2">
                  {im.nombre}
                  <button aria-label={es('accion_cancelar')} className="text-error min-h-[44px] px-2"
                    onClick={() => set('imagenes', form.imagenes.filter((_, j) => j !== i))}>✕</button>
                </p>
              ))}
              <label className="flex items-center gap-2 text-sm text-texto min-h-[44px] cursor-pointer">
                <input type="checkbox" checked={form.usar_personaje}
                  onChange={(e) => set('usar_personaje', e.target.checked)} className="w-5 h-5 accent-secundario" />
                {es('form_usar_personaje')}
              </label>
            </div>
          </Campo>

          <Campo id="campo-carpeta_base" etiqueta={es('carpeta_titulo')}>
            <p className="text-sm text-texto break-all">{es('carpeta_se_creara_en').replace('{ruta}', rutaPreview)}</p>
            <div className="flex gap-2 flex-wrap mt-2">
              <Boton variante="fantasma" onClick={elegirVentanaCarpeta}>{es('elegir_otra_carpeta')}</Boton>
              {form.carpeta_base && <Insignia color="aviso">{form.carpeta_base}</Insignia>}
            </div>
            {form.carpeta_base && <p className="text-xs text-acento mt-1">{es('carpeta_aviso')}</p>}
            {mostrarPegarCarpeta && (
              <div className="flex gap-2 flex-wrap mt-2">
                <input value={pegadaCarpeta} onChange={(e) => setPegadaCarpeta(e.target.value)}
                  placeholder={es('carpeta_pegar_ayuda')} className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 text-sm text-texto" />
                <Boton variante="secundario" onClick={() => set('carpeta_base', pegadaCarpeta)} disabled={!pegadaCarpeta.trim()}>
                  {es('guardar_aqui')}
                </Boton>
              </div>
            )}
          </Campo>

          {esVideo && (
            <Campo id="campo-video_ia_clave" etiqueta={es('form_video_ia')}>
              <div className="flex gap-2 items-center flex-wrap">
                <button onClick={() => set('video_ia_clave', true)} aria-pressed={form.video_ia_clave}
                  className={`min-h-[44px] px-3 rounded-xl border text-sm ${form.video_ia_clave ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>{es('proyectos_si')}</button>
                <button onClick={() => set('video_ia_clave', false)} aria-pressed={!form.video_ia_clave}
                  className={`min-h-[44px] px-3 rounded-xl border text-sm ${!form.video_ia_clave ? 'border-primario bg-primario/10 text-texto' : 'border-borde text-texto-suave'}`}>{es('proyectos_no')}</button>
                {creditos && (
                  <span className="text-xs text-texto-suave">
                    {es('creditos_quedan').replace('{x}', String(creditos.x)).replace('{max}', String(creditos.max))}
                  </span>
                )}
              </div>
            </Campo>
          )}

          <div className="flex gap-2 flex-wrap pt-2">
            <Boton variante="fantasma" onClick={limpiar}>{es('form_limpiar')}</Boton>
            <Boton variante="exito" onClick={() => enviar(false)} disabled={creando} className="flex-1 min-h-[52px] text-base">
              {creando ? '...' : es('proyectos_crear')}
            </Boton>
          </div>
        </Tarjeta>

        <aside className="space-y-4">
          <Tarjeta className="hidden lg:block space-y-2">
            <Titulo>{es('guia_resumen')}</Titulo>
            <p className="text-sm text-texto break-all">{es('carpeta_se_creara_en').replace('{ruta}', rutaPreview)}</p>
            <p className="text-sm text-texto-suave">{form.tipo ? es((TIPOS_FORM.find((t) => t.codigo === form.tipo) || {}).clave || 'proyectos_tipo_video') : ''}</p>
            <p className="text-sm text-texto-suave">{es('proyectos_costo')}: $0 ({es('modo_prueba_corto')})</p>
          </Tarjeta>

          {agenteAbierto && (
            <div className="fixed inset-0 z-50 overflow-y-auto bg-fondo p-4 lg:static lg:z-auto lg:p-0 lg:bg-transparent">
              <Tarjeta>
                <div className="flex items-center justify-between gap-2">
                  <Titulo>{es('form_ayudame')}</Titulo>
                  <button aria-label={es('accion_cancelar')} onClick={() => setAgenteAbierto(false)}
                    className="min-h-[44px] min-w-[44px] rounded-xl hover:bg-tarjeta text-texto text-lg">✕</button>
                </div>
                <div className="space-y-2 mt-3 max-h-[50vh] lg:max-h-[40vh] overflow-y-auto pr-1">
                  {mensajesAgente.map((m, i) => (
                    <div key={i} className={`flex ${m.rol === 'usuario' ? 'justify-end' : 'justify-start'}`}>
                      <div className={`max-w-[88%] rounded-2xl px-3 py-2 text-sm ${m.rol === 'usuario' ? 'bg-primario text-primario-contraste' : 'bg-tarjeta border border-borde'}`}>
                        {m.texto}
                      </div>
                    </div>
                  ))}
                </div>
                {opcionesAgente.length > 0 && (
                  <div className="flex flex-wrap gap-2 mt-3">
                    {opcionesAgente.map((o) => (
                      <button key={String(o)} onClick={() => enviarAyuda(String(o))}
                        className="min-h-[44px] px-3 rounded-xl border border-borde text-sm text-texto hover:bg-tarjeta">
                        {String(o)}
                      </button>
                    ))}
                  </div>
                )}
                <div className="flex gap-2 mt-3">
                  <input value={textoAgente} onChange={(e) => setTextoAgente(e.target.value)}
                    onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); enviarAyuda(textoAgente) } }}
                    placeholder={es('chat_escribir')}
                    className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 text-sm text-texto" />
                  <Boton onClick={() => enviarAyuda(textoAgente)} disabled={!textoAgente.trim()}>{es('chat_enviar')}</Boton>
                </div>
              </Tarjeta>
            </div>
          )}
        </aside>
      </div>
    </div>
  )
}
