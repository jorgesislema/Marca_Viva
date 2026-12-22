// Comentarios (P10): lista por prioridad con borradores (P07).

import { useEffect, useState } from 'react'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'

const CLASES = {
  riesgo: 'error',
  queja: 'aviso',
  pregunta: 'secundario',
  elogio: 'exito',
  spam: 'apoyo',
}

export default function Comentarios() {
  const { es, marca } = useApp()
  const [comentarios, setComentarios] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    get(`/api/marcas/${marca.id}/comentarios`)
      .then(setComentarios)
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  const cargarDemo = async () => {
    if (!marca) return
    try {
      await post(`/api/marcas/${marca.id}/comentarios/demo`, {})
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const usar = async (c) => {
    if (!marca) return
    try {
      const r = await post(`/api/marcas/${marca.id}/comentarios/${c.id}/aprobar`, { usuario: 'cliente' })
      setAviso(r.mensaje || es('copiado'))
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const ocultar = async (c) => {
    if (!marca) return
    try {
      await post(`/api/marcas/${marca.id}/comentarios/${c.id}/ocultar`, {})
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <SelectorMarca />
        <Boton variante="fantasma" onClick={cargarDemo}>{es('accion_generar')}</Boton>
      </div>

      <Tarjeta>
        <Titulo>{es('comentarios_prioridad')}</Titulo>
        {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 mt-3 text-sm">{aviso}</div>}
        <AvisoError mensaje={error} />

        {cargando && <div className="mt-4"><Esqueleto lineas={4} /></div>}
        {!cargando && comentarios.length === 0 && <div className="mt-4"><EstadoVacio mensaje={es('empty_sin_datos')} /></div>}

        {!cargando && comentarios.length > 0 && (
          <ul className="space-y-3 mt-4">
            {comentarios.map((c) => (
              <li key={c.id} className="border border-borde rounded-xl p-4">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <Insignia color={CLASES[c.clasificacion] || 'secundario'}>
                      {es(`comentarios_${c.clasificacion}`) || c.clasificacion}
                    </Insignia>
                    <span className="text-xs text-texto-suave">{c.autor} · {c.plataforma}</span>
                  </div>
                  {c.motivo_riesgo && <Insignia color="error">{c.motivo_riesgo}</Insignia>}
                </div>
                <p className="text-sm text-texto mt-2">{c.texto}</p>
                {c.borrador_respuesta && (
                  <div className="bg-fondo rounded-lg p-3 mt-3">
                    <p className="text-sm text-texto-suave">{c.borrador_respuesta}</p>
                  </div>
                )}
                {c.borrador_respuesta && (
                  <div className="flex gap-2 mt-3">
                    <Boton variante="exito" onClick={() => usar(c)}>{es('accion_borrador')}</Boton>
                    {c.clasificacion === 'spam' && (
                      <Boton variante="fantasma" onClick={() => ocultar(c)}>{es('accion_ocultar')}</Boton>
                    )}
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Tarjeta>
    </div>
  )
}
