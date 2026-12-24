// Estudio (P10): secuencia de tomas, puntajes del validador, Puerta 2.

import { useEffect, useState } from 'react'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'
import { InsigniaOriginalidad } from '../components/InsigniaOriginalidad.jsx'

export default function Estudio() {
  const { es, marca } = useApp()
  const [secuencia, setSecuencia] = useState(null)
  const [video, setVideo] = useState(null)
  const [tomas, setTomas] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    Promise.all([
      get(`/api/marcas/${marca.id}/piezas?tipo=secuencia`),
      get(`/api/marcas/${marca.id}/puertas/2`),
      get(`/api/marcas/${marca.id}/piezas?tipo=video`),
    ])
      .then(([piezas, puerta2, videos]) => {
        const seq = piezas.find((p) => p.estado === 'esperando_puerta_2') || piezas[0] || null
        setSecuencia(seq)
        const vid = videos.find((v) => v.estado === 'esperando_puerta_3') || videos[0] || null
        setVideo(vid)
        if (seq) {
          return get(`/api/marcas/${marca.id}/piezas/${seq.id}/tomas`).then(setTomas)
        }
        setTomas([])
      })
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  const generar = async () => {
    if (!marca) return
    setCargando(true)
    setError('')
    try {
      await post(`/api/marcas/${marca.id}/orquestador`, { tipo: 'producir', idioma: 'es' })
      await cargar()
    } catch {
      setError(es('error_generico'))
      setCargando(false)
    }
  }

  const aprobarToma = async (tomaId) => {
    if (!marca || !secuencia) return
    try {
      await post(`/api/marcas/${marca.id}/piezas/${secuencia.id}/tomas/${tomaId}/aprobar`, { decision: 'aprobado' })
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const aprobarSecuencia = async () => {
    if (!marca || !secuencia) return
    try {
      const r = await post(`/api/marcas/${marca.id}/puertas/2/aprobar`, {
        items: [{ objeto_tipo: 'pieza', objeto_id: secuencia.id }],
        usuario: 'cliente',
      })
      setAviso(r.resumen || '')
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const animar = async (modo) => {
    if (!marca || !secuencia) return
    try {
      const r = await post(`/api/marcas/${marca.id}/piezas/${secuencia.id}/animar`, {
        modo, aprobado_para_gasto: false,
      })
      setAviso(r.resumen || '')
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <SelectorMarca />
        <Boton onClick={generar}>{es('estudio_generar')}</Boton>
      </div>

      <Tarjeta>
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <Titulo>{es('estudio_tomas')}</Titulo>
          {secuencia && <InsigniaOriginalidad piezaId={secuencia.id} marcaId={marca?.id || 0} />}
        </div>
        {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 mt-3 text-sm">{aviso}</div>}
        <AvisoError mensaje={error} />

        {cargando && <div className="mt-4"><Esqueleto lineas={4} /></div>}
        {!cargando && !secuencia && <div className="mt-4"><EstadoVacio mensaje={es('empty_sin_datos')} /></div>}

        {!cargando && secuencia && (
          <>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-4">
              {tomas.map((to) => (
                <div key={to.id} className="border border-borde rounded-xl overflow-hidden">
                  <div className="aspect-video bg-borde flex items-center justify-center">
                    {to.keyframe_ruta ? (
                      <img src={`/api/archivo?ruta=${encodeURIComponent(to.keyframe_ruta)}`} alt={es('estudio_toma').replace('{n}', to.numero)} className="w-full h-full object-cover" />
                    ) : (
                      <span className="text-texto-suave">{es('estudio_toma').replace('{n}', to.numero)}</span>
                    )}
                  </div>
                  <div className="p-3">
                    <div className="flex items-center justify-between">
                      <p className="text-sm font-medium text-texto">{to.encuadre}</p>
                      <Insignia color={to.estado === 'aprobada' ? 'exito' : to.estado === 'escalada' ? 'aviso' : 'secundario'}>
                        {to.estado}
                      </Insignia>
                    </div>
                    {to.puntajes && Object.keys(to.puntajes).length > 0 && (
                      <div className="flex gap-2 mt-2 flex-wrap">
                        {Object.entries(to.puntajes).map(([k, v]) => (
                          <Insignia key={k} color={v >= to.umbral ? 'exito' : 'error'}>{k}: {v}</Insignia>
                        ))}
                      </div>
                    )}
                    {to.estado !== 'aprobada' && (
                      <Boton variante="exito" className="mt-3 w-full" onClick={() => aprobarToma(to.id)}>
                        {es('estudio_aprobar')}
                      </Boton>
                    )}
                  </div>
                </div>
              ))}
            </div>

            {!cargando && video && video.ruta && (
              <div className="mt-5 border border-borde rounded-xl overflow-hidden">
                <div className="aspect-video bg-borde">
                  <video
                    controls
                    src={`/api/archivo?ruta=${encodeURIComponent(video.ruta)}`}
                    className="w-full h-full object-contain"
                  />
                </div>
                <div className="p-3">
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-sm font-medium text-texto">{es('estudio_video')}</p>
                    <InsigniaOriginalidad piezaId={video.id} marcaId={marca?.id || 0} />
                  </div>
                  <p className="text-xs text-texto-suave">{es('estudio_video_aviso')}</p>
                </div>
              </div>
            )}

            <div className="flex gap-2 mt-5 flex-wrap">
              <Boton variante="secundario" onClick={aprobarSecuencia}>{es('accion_aprobar')} secuencia</Boton>
              <Boton onClick={() => animar('gratis')}>{es('estudio_animar_gratis')}</Boton>
              <Boton variante="fantasma" onClick={() => animar('ia')} title={es('estudio_costo_ia')}>
                {es('estudio_animar_ia')}
              </Boton>
            </div>
          </>
        )}
      </Tarjeta>
    </div>
  )
}
