// Biblioteca (P10): todo lo aprobado, filtros, reutilizar.

import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Tarjeta, Titulo, Boton, Insignia, AvisoError, EstadoVacio, Esqueleto } from '../components/ui.jsx'
import { SelectorMarca } from '../components/SelectorMarca.jsx'

export default function Biblioteca() {
  const { es, marca } = useApp()
  const nav = useNavigate()
  const [piezas, setPiezas] = useState([])
  const [filtro, setFiltro] = useState('aprobado')
  const [cargando, setCargando] = useState(true)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')

  const cargar = () => {
    if (!marca) return
    setCargando(true)
    get(`/api/marcas/${marca.id}/piezas?estado=${filtro}`)
      .then(setPiezas)
      .catch(() => setError(es('error_red')))
      .finally(() => setCargando(false))
  }
  useEffect(cargar, [marca, filtro])

  const reutilizar = async (pieza) => {
    if (!marca) return
    try {
      const r = await post(`/api/marcas/${marca.id}/piezas/${pieza.id}/reutilizar`, {
        plataformas: ['instagram', 'tiktok'],
      })
      setAviso(r.resumen || '')
      cargar()
    } catch {
      setError(es('error_generico'))
    }
  }

  return (
    <div className="space-y-6">
      <SelectorMarca />

      <Tarjeta>
        <div className="flex items-center justify-between flex-wrap gap-3">
          <Titulo>{es('biblioteca_filtros')}</Titulo>
          <select
            value={filtro}
            onChange={(e) => setFiltro(e.target.value)}
            aria-label={es('biblioteca_filtros')}
            className="min-h-[44px] rounded-xl border border-borde bg-tarjeta px-3 text-sm text-texto"
          >
            <option value="aprobado">{es('biblioteca_aprobado')}</option>
            <option value="borrador">{es('biblioteca_borrador')}</option>
            <option value="rechazado">{es('biblioteca_rechazado')}</option>
          </select>
        </div>
        {aviso && <div className="bg-exito/10 text-exito rounded-xl px-4 py-3 mt-3 text-sm">{aviso}</div>}
        <AvisoError mensaje={error} />

        {cargando && <div className="mt-4"><Esqueleto lineas={4} /></div>}
        {!cargando && piezas.length === 0 && (
          <div className="mt-4">
            <EstadoVacio
              mensaje={es('biblioteca_vacio_accion')}
              accion={<Boton onClick={() => nav('/proyectos')}>{es('proyectos_nuevo')}</Boton>}
            />
          </div>
        )}

        {!cargando && piezas.length > 0 && (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-4">
            {piezas.map((p) => (
              <div key={p.id} className="border border-borde rounded-xl overflow-hidden">
                <div className="aspect-square bg-borde flex items-center justify-center">
                  {p.tipo !== 'texto' && p.ruta ? (
                    <img src={`/api/archivo?ruta=${encodeURIComponent(p.ruta)}`} alt={p.tipo} className="w-full h-full object-cover" />
                  ) : (
                    <span className="text-texto-suave text-sm">{p.tipo}</span>
                  )}
                </div>
                <div className="p-3">
                  <div className="flex items-center justify-between">
                    <Insignia color={p.estado === 'aprobado' ? 'exito' : 'secundario'}>{p.tipo}</Insignia>
                    {p.puntaje_consistencia != null && <span className="text-xs text-texto-suave">{p.puntaje_consistencia}</span>}
                  </div>
                  {p.tipo === 'imagen' && (
                    <Boton variante="fantasma" className="mt-3 w-full" onClick={() => reutilizar(p)}>
                      {es('biblioteca_reutilizar')}
                    </Boton>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </Tarjeta>
    </div>
  )
}
