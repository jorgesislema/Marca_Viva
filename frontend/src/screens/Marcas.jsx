// Marcas (P10): lista y asistente "Crear marca" de 5 pasos (P03).

import { useEffect, useState } from 'react'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Entrada, Interruptor, AvisoError, EstadoVacio } from '../components/ui.jsx'

const PASOS = [
  'crear_marca_paso1',
  'crear_marca_paso2',
  'crear_marca_paso3',
  'crear_marca_paso4',
  'crear_marca_paso5',
]

export default function Marcas() {
  const { es, setMarca } = useApp()
  const [marcas, setMarcas] = useState([])
  const [abierto, setAbierto] = useState(false)
  const [paso, setPaso] = useState(0)
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [exito, setExito] = useState('')

  const [form, setForm] = useState({
    nombre: '',
    idioma: 'es',
    tono_texto: '',
    temas_prohibidos: '',
    nombre_personaje: 'Personaje',
    es_persona_real: false,
    tiene_permiso_escrito: false,
    rasgos_invariables: 'gorra, expresion',
    plataformas: 'instagram',
    ancla_base64: '',
  })

  const cargar = () => get('/api/marcas').then(setMarcas).catch(() => {})
  useEffect(() => { cargar() }, [])

  const cambiar = (campo, valor) => setForm((f) => ({ ...f, [campo]: valor }))

  const crear = async () => {
    setEnviando(true)
    setError('')
    try {
      const creada = await post('/api/marcas/completa', {
        nombre: form.nombre,
        idioma: form.idioma,
        tono_texto: form.tono_texto,
        temas_prohibidos: form.temas_prohibidos.split(',').map((s) => s.trim()).filter(Boolean),
        ancla_base64: form.ancla_base64,
        ancla_nombre: 'ancla.png',
        es_persona_real: form.es_persona_real,
        tiene_permiso_escrito: form.tiene_permiso_escrito,
        rasgos_invariables: Object.fromEntries(
          form.rasgos_invariables.split(',').map((s) => [s.trim(), 1.0]).filter(([k]) => k),
        ),
        nombre_personaje: form.nombre_personaje,
        plataformas: form.plataformas.split(',').map((s) => s.trim()).filter(Boolean),
      })
      setExito(es('crear_marca_exito'))
      setAbierto(false)
      setPaso(0)
      setMarca(creada.marca_id ? { id: creada.marca_id, nombre: form.nombre } : null)
      await cargar()
    } catch {
      setError(es('crear_marca_error'))
    } finally {
      setEnviando(false)
    }
  }

  const subirAncla = (archivo) => {
    const lector = new FileReader()
    lector.onload = () => cambiar('ancla_base64', String(lector.result).split(',')[1] || '')
    lector.readAsDataURL(archivo)
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <Titulo>{es('marca_lista')}</Titulo>
        <Boton onClick={() => { setAbierto(!abierto); setExito('') }}>
          {es('accion_crear')}
        </Boton>
      </div>

      {exito && <div className="bg-exito/10 border border-exito/30 text-exito rounded-xl px-4 py-3">{exito}</div>}

      {abierto && (
        <Tarjeta className="animar">
          <div className="flex items-center gap-2 mb-4">
            {PASOS.map((_, i) => (
              <button
                key={i}
                onClick={() => setPaso(i)}
                aria-label={`${es('crear_marca_titulo')} ${i + 1}`}
                className={`h-2.5 flex-1 rounded-full ${i <= paso ? 'bg-primario' : 'bg-borde'}`}
              />
            ))}
          </div>
          <p className="text-sm font-medium text-texto mb-4">{es(PASOS[paso])}</p>

          {paso === 0 && (
            <div className="space-y-3">
              <Entrada etiqueta={es('crear_marca_nombre')}>
                <input value={form.nombre} onChange={(e) => cambiar('nombre', e.target.value)}
                  className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-texto" />
              </Entrada>
              <Entrada etiqueta={es('crear_marca_idioma')}>
                <select value={form.idioma} onChange={(e) => cambiar('idioma', e.target.value)}
                  className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-texto">
                  <option value="es">ES</option><option value="en">EN</option>
                </select>
              </Entrada>
              <Entrada etiqueta={es('crear_marca_tono')}>
                <input value={form.tono_texto} onChange={(e) => cambiar('tono_texto', e.target.value)}
                  className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-texto" />
              </Entrada>
            </div>
          )}

          {paso === 1 && (
            <div className="space-y-3">
              <Entrada etiqueta={es('crear_marca_personaje')}>
                <input value={form.nombre_personaje} onChange={(e) => cambiar('nombre_personaje', e.target.value)}
                  className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-texto" />
              </Entrada>
              <Interruptor marcado={form.es_persona_real} alCambiar={(v) => cambiar('es_persona_real', v)} etiqueta={es('crear_marca_persona_real')} />
              {form.es_persona_real && (
                <Interruptor marcado={form.tiene_permiso_escrito} alCambiar={(v) => cambiar('tiene_permiso_escrito', v)} etiqueta={es('crear_marca_permiso')} />
              )}
              <Entrada etiqueta={es('crear_marca_rasgos')}>
                <input value={form.rasgos_invariables} onChange={(e) => cambiar('rasgos_invariables', e.target.value)}
                  className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-texto" />
              </Entrada>
            </div>
          )}

          {paso === 2 && (
            <div className="space-y-3">
              <Entrada etiqueta={es('crear_marca_ancla')}>
                <input type="file" accept="image/*" onChange={(e) => e.target.files[0] && subirAncla(e.target.files[0])}
                  className="w-full text-sm text-texto file:mr-3 file:rounded-lg file:border-0 file:bg-secundario file:text-white file:px-4 file:py-2 file:min-h-[44px]" />
              </Entrada>
              {form.ancla_base64 && <p className="text-sm text-exito">✓</p>}
            </div>
          )}

          {paso === 3 && (
            <div className="space-y-3">
              <Entrada etiqueta={es('crear_marca_temas')}>
                <input value={form.temas_prohibidos} onChange={(e) => cambiar('temas_prohibidos', e.target.value)}
                  className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-texto" />
              </Entrada>
              <Entrada etiqueta={es('crear_marca_plataformas')}>
                <input value={form.plataformas} onChange={(e) => cambiar('plataformas', e.target.value)}
                  className="w-full min-h-[44px] rounded-xl border border-borde bg-fondo px-3 text-texto" />
              </Entrada>
            </div>
          )}

          {paso === 4 && (
            <p className="text-texto-suave">{es('crear_marca_paso5')}: {form.nombre}</p>
          )}

          <AvisoError mensaje={error} />
          <div className="flex justify-between mt-5">
            <Boton variante="fantasma" onClick={() => setPaso(Math.max(0, paso - 1))} disabled={paso === 0}>
              {es('accion_volver')}
            </Boton>
            {paso < PASOS.length - 1 ? (
              <Boton onClick={() => setPaso(paso + 1)}>{es('accion_siguiente')}</Boton>
            ) : (
              <Boton variante="exito" onClick={crear} disabled={enviando}>
                {enviando ? es('cargando') : es('accion_guardar')}
              </Boton>
            )}
          </div>
        </Tarjeta>
      )}

      {marcas.length === 0 && !abierto && <EstadoVacio mensaje={es('vacio_marcas')} />}
      {marcas.length > 0 && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {marcas.map((m) => (
            <Tarjeta key={m.id}>
              <div className="flex items-center gap-3">
                <span className="w-10 h-10 rounded-full bg-primario/15 flex items-center justify-center text-primario" aria-hidden="true">☕</span>
                <div>
                  <p className="font-semibold text-texto">{m.nombre}</p>
                  <p className="text-xs text-texto-suave">{m.idioma.toUpperCase()}</p>
                </div>
              </div>
            </Tarjeta>
          ))}
        </div>
      )}
    </div>
  )
}
