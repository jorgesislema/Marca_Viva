// Redes (P11): lee la lista de conectores de la API y muestra su estado.
// No tiene logica de cada red; eso llega en la V2.

import { useEffect, useState } from 'react'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'

const ICONOS = {
  youtube: '▶️',
  instagram: '📸',
  tiktok: '🎵',
  facebook: '👥',
  carpeta: '📁',
}

export default function Redes() {
  const { es, marca } = useApp()
  const [conectores, setConectores] = useState([])
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [conectando, setConectando] = useState('')
  const [aviso, setAviso] = useState('')

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    get(`/api/marcas/${marca.id}/redes`)
      .then(setConectores)
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca])

  const conectar = (nombre) => {
    if (!marca || conectando) return
    setConectando(nombre)
    setAviso('')
    post(`/api/marcas/${marca.id}/redes/${nombre}/conectar`)
      .then(() => {
        setAviso(es('redes_conectada_ok'))
        cargar()
      })
      .catch(() => setError(es('error_red')))
      .finally(() => setConectando(''))
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <SelectorMarca />
      </div>

      <Tarjeta>
        <Titulo>{es('redes_titulo')}</Titulo>
        <p className="text-sm text-texto-suave mt-1">{es('redes_aviso')}</p>
        <AvisoError mensaje={error} />
        {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 mt-3 text-sm">{aviso}</div>}

        {cargando && <div className="mt-4"><Esqueleto lineas={4} /></div>}
        {!cargando && conectores.length === 0 && (
          <div className="mt-4"><EstadoVacio mensaje={es('empty_sin_datos')} /></div>
        )}

        {!cargando && conectores.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 mt-4">
            {conectores.map((c) => (
              <div
                key={c.nombre}
                className={`rounded-2xl border border-borde p-5 ${(c.disponible_v1 || c.preparado_v2) ? '' : 'opacity-60 grayscale'}`}
              >
                <div className="flex items-center gap-3">
                  <span className="text-2xl" aria-hidden="true">{ICONOS[c.nombre] || '🔗'}</span>
                  <span className="font-semibold text-texto">{c.nombre_mostrado || c.nombre}</span>
                  <span className={`ml-auto text-xs font-bold px-2 py-0.5 rounded-full ${c.disponible_v1 ? 'bg-exito/15 text-exito' : c.preparado_v2 ? 'bg-acento/15 text-acento' : 'bg-borde text-texto-suave'}`}>
                    {c.disponible_v1 ? es('redes_disponible_v1') : c.preparado_v2 ? es('redes_preparado_v2') : es('redes_v2')}
                  </span>
                </div>

                {!c.disponible_v1 && !c.preparado_v2 && (
                  <p className="text-sm text-texto-suave mt-3">{es('redes_proximamente')}</p>
                )}
                {c.preparado_v2 && (
                  <p className="text-sm text-texto-suave mt-3">{es('redes_aviso_v2')}</p>
                )}

                {c.permisos && c.permisos.length > 0 && (
                  <p className="text-xs text-texto-suave mt-3">
                    <span className="font-semibold text-texto">{es('redes_permisos')}:</span>{' '}
                    {c.permisos.join(', ')}
                  </p>
                )}

                <div className="flex items-center gap-2 mt-4">
                  <Insignia color={c.estado === 'conectada' ? 'exito' : 'secundario'}>
                    {c.estado === 'conectada' ? es('redes_estado_conectada') : es('redes_estado_no_conectada')}
                  </Insignia>
                  <Insignia color={c.exige_revision_app ? 'aviso' : 'apoyo'}>
                    {c.exige_revision_app ? es('redes_revision') : es('redes_sin_revision')}
                  </Insignia>
                </div>

                {c.disponible_v1 && (
                  <div className="mt-4">
                    <Boton onClick={() => {}}>{es('accion_exportar')}</Boton>
                  </div>
                )}

                {c.preparado_v2 && c.estado !== 'conectada' && (
                  <div className="mt-4">
                    <Boton
                      onClick={() => conectar(c.nombre)}
                      disabled={conectando === c.nombre}
                    >
                      {conectando === c.nombre ? es('redes_conectando') : es('redes_conectar')}
                    </Boton>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </Tarjeta>
    </div>
  )
}
