// Calendario (P10): vista semanal de lo programado (V1: paquetes/hora sugerida).

import { useEffect, useState } from 'react'
import { get } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, EstadoVacio, Esqueleto } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'

const DIAS = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']

export default function Calendario() {
  const { es, marca } = useApp()
  const [paquetes, setPaquetes] = useState([])
  const [cargando, setCargando] = useState(true)

  useEffect(() => {
    if (!marca) return
    setCargando(true)
    get(`/api/marcas/${marca.id}/paquetes`)
      .then(setPaquetes)
      .catch(() => setPaquetes([]))
      .finally(() => setCargando(false))
  }, [marca])

  return (
    <div className="space-y-6">
      <SelectorMarca />
      <Tarjeta>
        <Titulo>{es('calendario_semana')}</Titulo>
        {cargando && <div className="mt-4"><Esqueleto lineas={3} /></div>}
        {!cargando && (
          <div className="grid grid-cols-7 gap-2 mt-4">
            {DIAS.map((d) => (
              <div key={d} className="border border-borde rounded-xl p-2 min-h-[90px]">
                <p className="text-xs font-medium text-texto-suave text-center">{d}</p>
              </div>
            ))}
          </div>
        )}
        {!cargando && paquetes.length === 0 && <EstadoVacio mensaje={es('calendario_vacio')} />}
        {!cargando && paquetes.length > 0 && (
          <div className="mt-4">
            <p className="text-sm text-texto-suave">{paquetes.length} {es('accion_exportar').toLowerCase()}</p>
            <ul className="mt-2 space-y-1">
              {paquetes.map((p) => (
                <li key={p.id} className="text-sm text-texto">
                  #{p.id} · {p.hora_sugerida || '—'} · {p.plataforma || ''}
                </li>
              ))}
            </ul>
          </div>
        )}
      </Tarjeta>
    </div>
  )
}
