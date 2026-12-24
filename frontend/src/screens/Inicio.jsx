// Inicio (P10): pendientes, gasto del dia, creditos de video e ideas del dia.

import { useEffect, useState } from 'react'
import { get } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Esqueleto, EstadoVacio, Insignia } from '../components/ui.jsx'

export default function Inicio() {
  const { es, marca } = useApp()
  const [datos, setDatos] = useState(null)
  const [cargando, setCargando] = useState(true)

  useEffect(() => {
    if (!marca) {
      setDatos(null)
      setCargando(false)
      return
    }
    setCargando(true)
    Promise.all([
      get(`/api/marcas/${marca.id}/gobernador`),
      get(`/api/marcas/${marca.id}/tendencias/briefs?estado=esperando_puerta_1`),
      get(`/api/marcas/${marca.id}/historial`),
    ])
      .then(([gob, briefs, historial]) => setDatos({ gob, briefs, historial }))
      .catch(() => setDatos(null))
      .finally(() => setCargando(false))
  }, [marca])

  return (
    <div className="space-y-6">
      <Tarjeta>
        <Titulo>{es('inicio_resumen')}</Titulo>
        {cargando && <Esqueleto />}
        {!cargando && !datos && <EstadoVacio mensaje={marca ? es('error_red') : es('empty_crear_marca')} />}
        {!cargando && datos && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 mt-4">
            <div className="bg-secundario/10 rounded-xl p-4">
              <p className="text-sm text-texto-suave">{es('pendientes_aprobar')}</p>
              <p className="text-2xl font-bold text-texto">
                {(datos.briefs || []).length}
              </p>
            </div>
            <div className="bg-primario/10 rounded-xl p-4">
              <p className="text-sm text-texto-suave">{es('gasto_hoy')}</p>
              <p className="text-2xl font-bold text-texto">
                ${(datos.gob.gasto_hoy || 0).toFixed(2)}
              </p>
            </div>
            <div className="bg-acento/10 rounded-xl p-4">
              <p className="text-sm text-texto-suave">{es('creditos_video')}</p>
              <p className="text-2xl font-bold text-texto">
                {datos.gob.video_restantes}{' '}
                <span className="text-base text-texto-suave">
                  {es('creditos_de').replace('{max}', datos.gob.video_creditos_max ?? 5)}
                </span>
              </p>
            </div>
          </div>
        )}
      </Tarjeta>

      <Tarjeta>
        <Titulo>{es('ideas_dia')}</Titulo>
        {cargando && <Esqueleto />}
        {!cargando && datos && (datos.briefs || []).length === 0 && (
          <EstadoVacio mensaje={es('empty_sin_datos')} />
        )}
        {!cargando && datos && (datos.briefs || []).length > 0 && (
          <ul className="space-y-2 mt-3">
            {datos.briefs.slice(0, 5).map((b) => (
              <li key={b.id} className="flex items-center justify-between gap-3 py-2 border-b border-borde last:border-0">
                <span className="text-sm text-texto">{b.titulo}</span>
                <Insignia color="secundario">{Math.round((b.detalle?.puntaje || 0) * 100)}%</Insignia>
              </li>
            ))}
          </ul>
        )}
      </Tarjeta>
    </div>
  )
}
