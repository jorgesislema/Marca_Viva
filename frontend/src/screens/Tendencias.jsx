// Tendencias (P10): bandeja de Puerta 1 con puntaje, fuente y enlace.
// Aprobacion en lote accesible por teclado (botones reales).

import { useEffect, useState } from 'react'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto } from '../components/ui.jsx'

export default function Tendencias() {
  const { es, marca } = useApp()
  const [briefs, setBriefs] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const cargar = () => {
    if (!marca) {
      // Sin marca no hay a quien preguntar: estado vacio accionable, no esqueletos.
      setBriefs([])
      setCargando(false)
      return
    }
    setCargando(true)
    get(`/api/marcas/${marca.id}/tendencias/briefs?estado=esperando_puerta_1`)
      .then(setBriefs)
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  const generar = async () => {
    if (!marca) return
    setCargando(true)
    setError('')
    try {
      await post(`/api/marcas/${marca.id}/orquestador`, { tipo: 'flujo', idioma: 'es' })
      cargar()
    } catch {
      setError(es('error_generico'))
      setCargando(false)
    }
  }

  const aprobar = async (ids) => {
    if (!marca || ids.length === 0) return
    try {
      const r = await post(`/api/marcas/${marca.id}/puertas/1/aprobar`, {
        items: ids.map((id) => ({ objeto_tipo: 'brief', objeto_id: id })),
        usuario: 'cliente',
      })
      setAviso(r.resumen || '')
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const rechazar = async (id) => {
    if (!marca) return
    try {
      await post(`/api/marcas/${marca.id}/puertas/1/rechazar?objeto_tipo=brief&objeto_id=${id}`, {
        motivo: es('tendencias_rechazar'), usuario: 'cliente',
      })
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        {/* Solo en cabecera cuando hay ideas; el estado vacio trae su propio CTA. */}
        {!cargando && briefs.length > 0 && (
          <Boton onClick={generar}>{es('accion_generar')}</Boton>
        )}
      </div>

      <Tarjeta>
        <Titulo>{es('tendencias_pregunta')}</Titulo>
        {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 mt-3 text-sm">{aviso}</div>}
        <AvisoError mensaje={error} />

        {cargando && <div className="mt-4"><Esqueleto lineas={4} /></div>}
        {!cargando && briefs.length === 0 && (
          <div className="mt-4">
            {marca ? (
              <EstadoVacio
                mensaje={es('tendencias_vacio')}
                accion={<Boton onClick={generar}>{es('accion_generar')}</Boton>}
              />
            ) : (
              <EstadoVacio mensaje={es('empty_crear_marca')} />
            )}
          </div>
        )}

        {!cargando && briefs.length > 0 && (
          <>
            <ul className="space-y-3 mt-4">
              {briefs.map((b) => (
                <li key={b.id} className="border border-borde rounded-xl p-4">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="font-medium text-texto">{b.titulo}</p>
                      <p className="text-sm text-texto-suave mt-1">{b.detalle?.porque_encaja}</p>
                      <div className="flex items-center gap-2 mt-2 flex-wrap">
                        <Insignia color="secundario">{es('tendencias_puntaje')}: {Math.round((b.detalle?.puntaje || 0) * 100)}%</Insignia>
                        <span className="text-xs text-texto-suave">{es('tendencias_fuente')}: {b.senal?.fuente}</span>
                        {b.senal?.enlace && (
                          <a href={b.senal.enlace} target="_blank" rel="noreferrer" className="text-xs text-secundario underline">
                            {es('tendencias_enlace')}
                          </a>
                        )}
                      </div>
                    </div>
                  </div>
                  <div className="flex gap-2 mt-3">
                    <Boton variante="exito" onClick={() => aprobar([b.id])}>{es('accion_aprobar')}</Boton>
                    <Boton variante="fantasma" onClick={() => rechazar(b.id)}>{es('accion_rechazar')}</Boton>
                  </div>
                </li>
              ))}
            </ul>
            <div className="mt-4">
              <Boton variante="secundario" onClick={() => aprobar(briefs.map((b) => b.id))}>
                {es('accion_aprobar')} todas ({briefs.length})
              </Boton>
            </div>
          </>
        )}
      </Tarjeta>
    </div>
  )
}
