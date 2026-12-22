// Selector de marca activa (compartido por las pantallas). Sin textos fijos.

import { useEffect, useState } from 'react'
import { get } from '../api.js'
import { useApp } from '../store.jsx'

export function SelectorMarca({ alCambiar }) {
  const { marca, setMarca, es } = useApp()
  const [marcas, setMarcas] = useState([])
  const [cargando, setCargando] = useState(true)

  useEffect(() => {
    get('/api/marcas')
      .then((lista) => {
        setMarcas(lista)
        if (!marca && lista.length > 0) {
          setMarca(lista[0])
          alCambiar && alCambiar(lista[0])
        }
      })
      .catch(() => {})
      .finally(() => setCargando(false))
  }, [])

  if (cargando) {
    return <p className="text-sm text-texto-suave">{es('cargando')}</p>
  }
  if (marcas.length === 0) {
    return <p className="text-sm text-texto-suave">{es('sin_marca')}</p>
  }

  return (
    <label className="block">
      <span className="block text-sm font-medium text-texto mb-1">{es('marca_seleccionada')}</span>
      <select
        value={marca ? marca.id : ''}
        onChange={(e) => {
          const elegida = marcas.find((m) => m.id === Number(e.target.value))
          setMarca(elegida)
          alCambiar && alCambiar(elegida)
        }}
        className="min-h-[44px] w-full max-w-xs rounded-xl border border-borde bg-tarjeta px-3 text-sm text-texto"
      >
        {marcas.map((m) => (
          <option key={m.id} value={m.id}>{m.nombre}</option>
        ))}
      </select>
    </label>
  )
}
