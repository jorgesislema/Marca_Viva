// Publicaciones (P10): textos A/B por plataforma, interruptor "Hecho con IA".

import { useEffect, useState } from 'react'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto, Interruptor } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'
import { InsigniaOriginalidad } from '../components/InsigniaOriginalidad.jsx'

export default function Publicaciones() {
  const { es, marca } = useApp()
  const [pubs, setPubs] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    get(`/api/marcas/${marca.id}/publicaciones?estado=esperando_puerta_3`)
      .then(setPubs)
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  const generar = async () => {
    if (!marca) return
    setCargando(true)
    setError('')
    try {
      await post(`/api/marcas/${marca.id}/orquestador`, { tipo: 'redactar', idioma: 'es' })
      cargar()
    } catch {
      setError(es('error_generico'))
      setCargando(false)
    }
  }

  const elegir = async (pub, version) => {
    if (!marca) return
    try {
      await post(`/api/marcas/${marca.id}/publicaciones/${pub.id}/aprobar`, { version, usuario: 'cliente' })
      setAviso(es('copiado'))
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  const aprobarTodas = async () => {
    if (!marca || pubs.length === 0) return
    try {
      const r = await post(`/api/marcas/${marca.id}/puertas/3/aprobar`, {
        items: pubs.map((p) => ({ objeto_tipo: 'publicacion', objeto_id: p.id })),
        usuario: 'cliente',
      })
      setAviso(r.resumen || '')
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  // Agrupar por plataforma.
  const porPlataforma = pubs.reduce((acc, p) => {
    acc[p.plataforma] = acc[p.plataforma] || []
    acc[p.plataforma].push(p)
    return acc
  }, {})

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <SelectorMarca />
        <Boton onClick={generar}>{es('accion_generar')}</Boton>
      </div>

      <Tarjeta>
        <Titulo>{es('publicaciones_a_b')}</Titulo>
        {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 mt-3 text-sm">{aviso}</div>}
        <AvisoError mensaje={error} />

        {cargando && <div className="mt-4"><Esqueleto lineas={4} /></div>}
        {!cargando && pubs.length === 0 && <div className="mt-4"><EstadoVacio mensaje={es('empty_sin_datos')} /></div>}

        {!cargando && pubs.length > 0 && (
          <>
            {Object.entries(porPlataforma).map(([plataforma, lista]) => (
              <div key={plataforma} className="mt-4">
                <h3 className="text-sm font-semibold text-texto mb-2 capitalize">{plataforma}</h3>
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                  {lista.map((p) => (
                    <div key={p.id} className="border border-borde rounded-xl p-4">
                      <div className="flex items-center justify-between mb-2">
                        <Insignia color="apoyo">Version {p.version}</Insignia>
                        <div className="flex items-center gap-2">
                          {p.pieza_id ? <InsigniaOriginalidad piezaId={p.pieza_id} marcaId={marca?.id || 0} /> : null}
                          <Interruptor marcado={p.detalle?.hecho_con_ia || false} alCambiar={() => {}} etiqueta={es('publicaciones_hecho_ia')} />
                        </div>
                      </div>
                      <p className="text-xs text-texto-suave mb-2">{es('publicaciones_ia_ayuda')}</p>
                      <p className="text-sm text-texto whitespace-pre-line">{p.texto}</p>
                      <div className="flex gap-2 mt-3">
                        <Boton variante="exito" onClick={() => elegir(p, p.version)}>
                          {p.version === 'A' ? es('publicaciones_elegir_a') : es('publicaciones_elegir_b')}
                        </Boton>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
            <div className="mt-4">
              <Boton variante="secundario" onClick={aprobarTodas}>
                {es('accion_aprobar')} todas ({pubs.length})
              </Boton>
            </div>
          </>
        )}
      </Tarjeta>
    </div>
  )
}
