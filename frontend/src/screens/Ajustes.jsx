// Ajustes (P10): idioma, tema, modo simulado visible y limites de gasto.

import { useEffect, useState } from 'react'
import { get } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Insignia, Esqueleto } from '../components/ui.jsx'

export default function Ajustes() {
  const { es, idioma, setIdioma, tema, setTema, marca } = useApp()
  const [gob, setGob] = useState(null)
  const [salud, setSalud] = useState(null)
  const [cargando, setCargando] = useState(true)

  useEffect(() => {
    Promise.all([get('/api/salud'), marca ? get(`/api/marcas/${marca.id}/gobernador`) : Promise.resolve(null)])
      .then(([s, g]) => { setSalud(s); setGob(g) })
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
          </div>
        )}
      </Tarjeta>
    </div>
  )
}
