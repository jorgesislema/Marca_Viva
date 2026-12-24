// Chat (P15): conversacion de apoyo con imagenes, por marca.
// Un solo usuario local, sin login. Todo texto sale de i18n (P10).

import { useEffect, useRef, useState } from 'react'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Boton, Tarjeta, Titulo, AvisoError, EstadoVacio, Esqueleto } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'

export default function Chat() {
  const { es, marca } = useApp()
  const [mensajes, setMensajes] = useState([])
  const [texto, setTexto] = useState('')
  const [imagen, setImagen] = useState(null) // { base64, mime, nombre }
  const [cargando, setCargando] = useState(true)
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  const finRef = useRef(null)

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    get(`/api/marcas/${marca.id}/chat`)
      .then(setMensajes)
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  useEffect(() => {
    if (finRef.current) finRef.current.scrollIntoView({ behavior: 'smooth' })
  }, [mensajes])

  const adjuntar = (archivo) => {
    if (!archivo) return
    const lector = new FileReader()
    lector.onload = () => {
      const base64 = String(lector.result).split(',')[1] || ''
      setImagen({ base64, mime: archivo.type || 'image/png', nombre: archivo.name })
    }
    lector.readAsDataURL(archivo)
  }

  const enviar = async () => {
    if (!marca) return
    const cuerpo = { texto, idioma: 'es' }
    if (imagen) {
      cuerpo.imagen_base64 = imagen.base64
      cuerpo.imagen_nombre = imagen.nombre
    }
    if (!cuerpo.texto.trim() && !cuerpo.imagen_base64) return
    setEnviando(true)
    setError('')
    try {
      const creados = await post(`/api/marcas/${marca.id}/chat`, cuerpo)
      setMensajes((prev) => [...prev, ...creados])
      setTexto('')
      setImagen(null)
    } catch (err) {
      setError(err.message || es('error_generico'))
    } finally {
      setEnviando(false)
    }
  }

  const sinMarca = !marca

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <SelectorMarca />
      </div>
      <Tarjeta className="p-4">
        <Titulo>{es('nav_chat')}</Titulo>
        {sinMarca ? (
          <EstadoVacio mensaje={es('chat_sin_marca')} />
        ) : cargando ? (
          <Esqueleto lineas={4} />
        ) : (
          <div className="mt-4 space-y-3 max-h-[28rem] overflow-y-auto pr-2">
            {mensajes.length === 0 ? (
              <EstadoVacio mensaje={es('chat_vacio')} />
            ) : (
              mensajes.map((m) => (
                <div
                  key={m.id}
                  className={`flex ${m.rol === 'usuario' ? 'justify-end' : 'justify-start'}`}
                >
                  <div
                    className={`max-w-[80%] rounded-2xl px-4 py-2 text-sm ${
                      m.rol === 'usuario'
                        ? 'bg-primario text-primario-contraste'
                        : 'bg-tarjeta border border-borde'
                    }`}
                  >
                    {m.imagen_ruta ? (
                      <img
                        src={`/api/archivo?ruta=${encodeURIComponent(m.imagen_ruta)}`}
                        alt={es('chat_imagen')}
                        className="mb-2 max-h-48 rounded-lg object-cover"
                      />
                    ) : null}
                    {m.texto ? <p>{m.texto}</p> : null}
                  </div>
                </div>
              ))
            )}
            <div ref={finRef} />
          </div>
        )}
      </Tarjeta>

      {!sinMarca ? (
        <Tarjeta className="p-4">
          <div className="flex flex-col gap-2">
            {imagen ? (
              <div className="flex items-center gap-2">
                <img
                  src={`data:${imagen.mime};base64,${imagen.base64}`}
                  alt={es('chat_imagen')}
                  className="h-16 w-16 rounded-lg object-cover border border-borde"
                />
                <Boton variante="fantasma" onClick={() => setImagen(null)}>
                  {es('accion_cancelar')}
                </Boton>
              </div>
            ) : null}
            <div className="flex items-end gap-2">
              <textarea
                value={texto}
                onChange={(e) => setTexto(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    enviar()
                  }
                }}
                placeholder={es('chat_escribir')}
                rows={2}
                className="min-h-[44px] flex-1 rounded-xl border border-borde bg-fondo px-3 py-2 text-sm text-texto"
              />
              <label className="shrink-0">
                <input
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                  onChange={(e) => adjuntar(e.target.files[0])}
                />
                <Boton variante="secundario" icono="📎">
                  {es('chat_adjuntar')}
                </Boton>
              </label>
              <Boton onClick={enviar} disabled={enviando}>
                {es('chat_enviar')}
              </Boton>
            </div>
          </div>
        </Tarjeta>
      ) : null}

      {error ? <AvisoError mensaje={error} /> : null}
    </div>
  )
}
