// Ajustes (P10): idioma, tema, modo simulado visible y limites de gasto.
// P16: pestanas de originalidad (lista de bloqueo, permitidas, politica).

import { useEffect, useState } from 'react'
import { get, post, put, del } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, AvisoError, Esqueleto, Insignia } from '../components/ui.jsx'

function ListaBloqueo() {
  const { es } = useApp()
  const [terminos, setTerminos] = useState([])
  const [nuevo, setNuevo] = useState('')
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [enriqueciendo, setEnriqueciendo] = useState(false)
  const [resultado, setResultado] = useState('')

  const cargar = () => {
    setCargando(true)
    get('/api/lista-bloqueo').then(setTerminos).catch(() => setError(es('error_red'))).finally(() => setCargando(false))
  }
  useEffect(cargar, [])

  const agregar = async () => {
    if (!nuevo.trim()) return
    try {
      await post('/api/lista-bloqueo', { termino: nuevo.trim(), tipo: 'marca' })
      setNuevo('')
      cargar()
    } catch { setError(es('error_generico')) }
  }
  const borrar = async (id) => {
    try { await del(`/api/lista-bloqueo/${id}`); cargar() } catch { setError(es('error_generico')) }
  }
  // Paso 6 P16B: "Enriquecer ahora" pide confirmar el gasto (aprobado_gasto).
  const enriquecer = async () => {
    if (!window.confirm(es('p16b_confirmar_enriquecer'))) return
    setEnriqueciendo(true)
    setResultado('')
    try {
      const r = await post('/api/lista-bloqueo/semilla/enriquecer', { limite: 0, aprobado_gasto: true })
      if (r.ok) {
        setResultado(`${es('p16b_enriquecer_ok')} ${r.con_datos ?? 0}/${r.procesadas ?? 0}`)
      } else {
        setResultado(r.error_legible || es('error_generico'))
      }
      cargar()
    } catch (e) {
      setResultado(e?.mensaje || es('error_generico'))
    } finally {
      setEnriqueciendo(false)
    }
  }

  return (
    <div className="space-y-2 mt-3">
      <div className="flex gap-2">
        <input
          value={nuevo}
          onChange={(e) => setNuevo(e.target.value)}
          placeholder={es('originalidad_termino')}
          className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
        />
        <Boton onClick={agregar}>{es('originalidad_agregar')}</Boton>
      </div>
      <div className="flex gap-2">
        <Boton onClick={enriquecer} disabled={enriqueciendo} variante="secundario">
          {enriqueciendo ? es('cargando') : es('p16b_enriquecer_ahora')}
        </Boton>
      </div>
      {resultado && <p className="text-sm text-texto">{resultado}</p>}
      {cargando ? <Esqueleto lineas={3} /> : (
        <ul className="space-y-1">
          {terminos.map((t) => (
            <li key={t.id} className="flex items-center justify-between border border-borde rounded-xl px-3 py-2 text-sm">
              <span className="text-texto">{t.termino} <span className="text-texto-suave">({t.tipo})</span></span>
              <button onClick={() => borrar(t.id)} className="text-error" aria-label={es('accion_ocultar')}>✕</button>
            </li>
          ))}
          {terminos.length === 0 && <li className="text-texto-suave text-sm">{es('empty_sin_datos')}</li>}
        </ul>
      )}
      {error && <AvisoError mensaje={error} />}
    </div>
  )
}

function ListaPermitida() {
  const { es, marca } = useApp()
  const [terminos, setTerminos] = useState([])
  const [nuevo, setNuevo] = useState('')
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    get(`/api/marcas/${marca.id}/lista-permitida`).then(setTerminos).catch(() => setError(es('error_red'))).finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  const agregar = async () => {
    if (!marca || !nuevo.trim()) return
    try {
      await post(`/api/marcas/${marca.id}/lista-permitida`, { termino: nuevo.trim() })
      setNuevo('')
      cargar()
    } catch { setError(es('error_generico')) }
  }
  const borrar = async (id) => {
    try { await del(`/api/marcas/${marca.id}/lista-permitida/${id}`); cargar() } catch { setError(es('error_generico')) }
  }

  if (!marca) return <p className="text-sm text-texto-suave mt-3">{es('originalidad_falta_marca')}</p>

  return (
    <div className="space-y-2 mt-3">
      <div className="flex gap-2">
        <input
          value={nuevo}
          onChange={(e) => setNuevo(e.target.value)}
          placeholder={es('originalidad_termino')}
          className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
        />
        <Boton onClick={agregar}>{es('originalidad_agregar')}</Boton>
      </div>
      {cargando ? <Esqueleto lineas={3} /> : (
        <ul className="space-y-1">
          {terminos.map((t) => (
            <li key={t.id} className="flex items-center justify-between border border-borde rounded-xl px-3 py-2 text-sm">
              <span className="text-texto">{t.termino}</span>
              <button onClick={() => borrar(t.id)} className="text-error" aria-label={es('accion_ocultar')}>✕</button>
            </li>
          ))}
          {terminos.length === 0 && <li className="text-texto-suave text-sm">{es('empty_sin_datos')}</li>}
        </ul>
      )}
      {error && <AvisoError mensaje={error} />}
    </div>
  )
}

function Politica() {
  const { es } = useApp()
  return (
    <div className="mt-3 text-sm text-texto-suave space-y-2">
      <p>1. Original o propio: material del cliente, lo que genera la IA desde cero, y recursos con licencia comercial.</p>
      <p>2. Prohibido: logos/marcas de terceros, personajes con derechos, personas reales sin consentimiento, "al estilo de", musica o voces de terceros, texto copiado.</p>
      <p>3. Tendencias: inspirarse, no copiar (idea, no el contenido de otro creador).</p>
      <p>4. Reutilizar solo lo propio.</p>
      <p>5. Datos personales: no enviar a IA sin anonimizar; borrar todo (P12).</p>
      <p>6. Transparencia: marcar contenido hecho con IA y guardar procedencia.</p>
      <p>7. Humano decide: nada sale sin Puerta 3; si el Revisor dice "Bloqueado", no se exporta.</p>
      <p className="text-texto-suave">{es('originalidad_revision_legal')}</p>
    </div>
  )
}

function CarpetaProyectos() {
  const { es } = useApp()
  const [ruta, setRuta] = useState('')
  const [esDefault, setEsDefault] = useState(true)
  const [existe, setExiste] = useState(true)
  const [pegada, setPegada] = useState('')
  const [mostrarPegar, setMostrarPegar] = useState(false)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [guardando, setGuardando] = useState(false)

  const cargar = () => {
    get('/api/ajustes/carpeta-proyectos')
      .then((r) => { setRuta(r.ruta); setEsDefault(r.es_default); setExiste(r.existe) })
      .catch(() => setError(es('error_red')))
  }
  useEffect(cargar, [])

  const mapear = (msg) => {
    const m = String(msg || '')
    if (m.includes('sistema')) return es('carpeta_sistema')
    if (m.includes('espacio')) return es('carpeta_sin_espacio')
    if (m.includes('escribir')) return es('carpeta_no_escribible')
    return m || es('error_generico')
  }

  const guardar = async (texto) => {
    if (!texto || !String(texto).trim()) return
    setGuardando(true)
    setError('')
    setAviso('')
    try {
      const r = await put('/api/ajustes/carpeta-proyectos', { ruta: String(texto).trim() })
      setRuta(r.ruta)
      setEsDefault(false)
      setExiste(true)
      setAviso(es('carpeta_guardada'))
    } catch (e) {
      setError(mapear(e.message))
    } finally {
      setGuardando(false)
    }
  }

  const elegirVentana = async () => {
    setError('')
    try {
      const r = await post('/api/sistema/elegir-carpeta', {})
      if (r.ruta) await guardar(r.ruta)
    } catch {
      setMostrarPegar(true)
    }
  }

  const restablecer = async () => {
    try {
      const r = await post('/api/ajustes/carpeta-proyectos/restablecer', {})
      setRuta(r.ruta)
      setEsDefault(true)
      setExiste(true)
      setAviso(es('carpeta_guardada'))
    } catch (e) { setError(mapear(e.message)) }
  }

  const abrir = async () => {
    setError('')
    try {
      await post('/api/sistema/abrir-carpeta', { ruta })
    } catch (e) { setError(mapear(e.message)) }
  }

  return (
    <Tarjeta>
      <Titulo>{es('carpeta_titulo')}</Titulo>
      <p className="text-lg font-medium text-texto break-all mt-2">{ruta || '...'}</p>
      {!existe && <p className="text-sm text-error mt-1">{es('carpeta_no_existe')}</p>}
      {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 mt-3 text-sm">{aviso}</div>}
      <AvisoError mensaje={error} alReintentar={() => setError('')} />
      <div className="flex gap-2 mt-3 flex-wrap">
        <Boton onClick={elegirVentana} disabled={guardando}>{es('carpeta_cambiar')}</Boton>
        <Boton variante="secundario" onClick={abrir}>{es('carpeta_abrir')}</Boton>
        <Boton variante="fantasma" onClick={restablecer} disabled={esDefault}>{es('carpeta_restablecer')}</Boton>
      </div>
      {mostrarPegar && (
        <div className="mt-3 space-y-2">
          <input
            value={pegada}
            onChange={(e) => setPegada(e.target.value)}
            placeholder={es('carpeta_pegar_ayuda')}
            className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-sm text-texto"
          />
          <Boton variante="exito" onClick={() => guardar(pegada)} disabled={guardando || !pegada.trim()}>
            {es('guardar_aqui')}
          </Boton>
        </div>
      )}
      <p className="text-xs text-texto-suave mt-3">{es('carpeta_aviso')}</p>
    </Tarjeta>
  )
}

export default function Ajustes() {
  const { es, idioma, setIdioma, tema, setTema, marca } = useApp()
  const [gob, setGob] = useState(null)
  const [ctxDev, setCtxDev] = useState(null)
  const [salud, setSalud] = useState(null)
  const [cargando, setCargando] = useState(true)

  useEffect(() => {
    Promise.all([
      get('/api/salud'),
      marca ? get(`/api/marcas/${marca.id}/gobernador`) : Promise.resolve(null),
      get('/api/context-dev/creditos').catch(() => null),
    ])
      .then(([s, g, c]) => { setSalud(s); setGob(g); setCtxDev(c) })
      .catch(() => {})
      .finally(() => setCargando(false))
  }, [marca])

  return (
    <div className="space-y-6">
      <Tarjeta>
        <Titulo>{es('idioma')}</Titulo>
        <div className="flex gap-2 mt-3">
          {['es', 'en'].map((i) => (
            <button
              key={i}
              onClick={() => setIdioma(i)}
              aria-pressed={idioma === i}
              className={`min-h-[44px] px-4 rounded-xl border font-medium text-sm ${
                idioma === i ? 'bg-primario text-white border-primario' : 'border-borde text-texto'
              }`}
            >
              {i.toUpperCase()}
            </button>
          ))}
        </div>
      </Tarjeta>

      <Tarjeta>
        <Titulo>{es('tema_sistema')}</Titulo>
        <div className="flex gap-2 mt-3">
          {['claro', 'oscuro', 'sistema'].map((tm) => (
            <button
              key={tm}
              onClick={() => setTema(tm)}
              aria-pressed={tema === tm}
              className={`min-h-[44px] px-4 rounded-xl border font-medium text-sm ${
                tema === tm ? 'bg-secundario text-white border-secundario' : 'border-borde text-texto'
              }`}
            >
              {es(`tema_${tm}`)}
            </button>
          ))}
        </div>
      </Tarjeta>

      <Tarjeta>
        <Titulo>{es('ajustes_simulado')}</Titulo>
        {cargando && <Esqueleto lineas={2} />}
        {!cargando && salud && (
          <div className="mt-3 flex items-center gap-2">
            <Insignia color={salud.modo_simulado ? 'acento' : 'exito'}>
              {salud.modo_simulado ? es('modo_prueba') : es('modo_real')}
            </Insignia>
          </div>
        )}
        {!cargando && salud?.modo_simulado && (
          <p className="text-sm text-texto-suave mt-2">{es('ajustes_simulado_aviso')}</p>
        )}
      </Tarjeta>

      <CarpetaProyectos />

      <Tarjeta>
        <Titulo>{es('ajustes_limites')}</Titulo>
        {cargando && <Esqueleto lineas={2} />}
        {!cargando && gob && (
          <div className="grid grid-cols-2 gap-4 mt-3">
            <div>
              <p className="text-sm text-texto-suave">{es('ajustes_presupuesto')}</p>
              <p className="text-xl font-bold text-texto">${(gob.gasto_hoy || 0).toFixed(2)}</p>
            </div>
            <div>
              <p className="text-sm text-texto-suave">{es('ajustes_creditos')}</p>
              <p className="text-xl font-bold text-texto">
                {gob.video_restantes} {es('creditos_de').replace('{max}', gob.video_creditos_max ?? 5)}
              </p>
            </div>
            <div>
              <p className="text-sm text-texto-suave">{es('ajustes_creditos_totales')}</p>
              <p className="text-xl font-bold text-texto">
                {gob.creditos_restantes} / {gob.creditos_max_totales ?? 5000}
              </p>
            </div>
          </div>
        )}
      </Tarjeta>

      <Tarjeta>
        <Titulo>{es('originalidad_titulo')}</Titulo>
        <PestanasOriginalidad />
      </Tarjeta>

      {ctxDev && (
        <Tarjeta>
          <Titulo>{es('ajustes_context_dev')}</Titulo>
          <div className="grid grid-cols-2 gap-4 mt-3">
            <div>
              <p className="text-sm text-texto-suave">{es('context_dev_usados')}</p>
              <p className="text-xl font-bold text-texto">{ctxDev.usados ?? 0}</p>
            </div>
            <div>
              <p className="text-sm text-texto-suave">{es('context_dev_restantes')}</p>
              <p className="text-xl font-bold text-texto">
                {ctxDev.restantes ?? 0} / {ctxDev.tope_duro ?? 5000}
              </p>
            </div>
          </div>
          <p className="text-xs text-texto-suave mt-2">
            {ctxDev.modo_simulado ? es('context_dev_modo_simulado') : es('context_dev_modo_real')}
            {' · '}{es('context_dev_costo')}: {ctxDev.brand_costo ?? 10} cr/marca
          </p>
          {ctxDev.requiere_revision && (
            <p className="text-sm text-acento mt-3 border border-borde rounded-xl px-3 py-2">
              {es('p16b_revision_pendiente')}
            </p>
          )}
        </Tarjeta>
      )}
    </div>
  )
}

function PestanasOriginalidad() {
  const { es } = useApp()
  const [activa, setActiva] = useState('bloqueo')
  const pestanas = [
    { clave: 'bloqueo', etiqueta: es('originalidad_lista_bloqueo') },
    { clave: 'permitida', etiqueta: es('originalidad_lista_permitida') },
    { clave: 'politica', etiqueta: es('originalidad_politica') },
  ]
  return (
    <div className="mt-3">
      <div className="flex gap-2 flex-wrap">
        {pestanas.map((p) => (
          <button
            key={p.clave}
            onClick={() => setActiva(p.clave)}
            aria-pressed={activa === p.clave}
            className={`min-h-[44px] px-3 rounded-xl border text-sm font-medium ${
              activa === p.clave ? 'bg-primario text-white border-primario' : 'border-borde text-texto'
            }`}
          >
            {p.etiqueta}
          </button>
        ))}
      </div>
      {activa === 'bloqueo' && <ListaBloqueo />}
      {activa === 'permitida' && <ListaPermitida />}
      {activa === 'politica' && <Politica />}
    </div>
  )
}
