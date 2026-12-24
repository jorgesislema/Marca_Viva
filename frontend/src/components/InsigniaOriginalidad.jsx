// InsigniaOriginalidad (P16): insignia de originalidad junto a una pieza.
// Al montarse consulta la revision (o la corre). Al hacer clic muestra los
// hallazgos, la zona marcada y los botones "Corregir" / "Es falso aviso".

import { useEffect, useState } from 'react'
import { get, post } from '../api.js'
import { useApp } from '../store.jsx'
import { Insignia, Boton } from './ui.jsx'

const COLORES = {
  aprobado: 'exito',
  revisar: 'aviso',
  bloqueado: 'error',
}

export function InsigniaOriginalidad({ piezaId, marcaId = 0 }) {
  const { es } = useApp()
  const [revision, setRevision] = useState(null)
  const [cargando, setCargando] = useState(true)
  const [abierto, setAbierto] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!piezaId) return
    setCargando(true)
    get(`/api/piezas/${piezaId}/revision?marca_id=${marcaId}`)
      .then(setRevision)
      .catch(() =>
        post(`/api/piezas/${piezaId}/revisar?marca_id=${marcaId}`, {})
          .then(setRevision)
          .catch(() => setError(es('error_generico'))),
      )
      .finally(() => setCargando(false))
  }, [piezaId])

  if (!piezaId || cargando) return null
  if (!revision) return null

  const color = COLORES[revision.resultado] || 'secundario'
  const etiqueta =
    revision.resultado === 'aprobado'
      ? es('originalidad_aprobado')
      : revision.resultado === 'bloqueado'
        ? es('originalidad_bloqueado')
        : es('originalidad_revisar')

  const decidir = async (decision, razon = '') => {
    try {
      const r = await post(`/api/piezas/${piezaId}/revision/decision?marca_id=${marcaId}`, {
        decision, razon,
      })
      setRevision(r)
    } catch {
      setError(es('error_generico'))
    }
  }

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setAbierto(!abierto)}
        className="inline-flex items-center gap-1 text-xs"
        aria-expanded={abierto}
      >
        <Insignia color={color}>{etiqueta}</Insignia>
      </button>
      {abierto && (
        <div className="mt-2 border border-borde rounded-xl bg-tarjeta p-3 text-xs space-y-2 w-64">
          <p className="text-texto-suave">{es('originalidad_revision_legal')}</p>
          {revision.hallazgos && revision.hallazgos.length > 0 ? (
            <ul className="space-y-1">
              {revision.hallazgos.map((h, i) => (
                <li key={i} className="flex items-start gap-1">
                  <span aria-hidden="true">⚠️</span>
                  <span>{es(h.motivo) || h.motivo}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-exito">{es('originalidad_vacio')}</p>
          )}
          {revision.resultado !== 'aprobado' && (
            <div className="flex gap-2">
              <Boton variante="fantasma" onClick={() => decidir('corregir')}>
                {es('originalidad_corregir')}
              </Boton>
              <Boton variante="fantasma" onClick={() => decidir('seguir', 'el usuario lo reviso')}>
                {es('originalidad_seguir')}
              </Boton>
            </div>
          )}
          {revision.decision_humana && (
            <p className="text-texto-suave">
              {revision.decision_humana === 'seguir' ? es('originalidad_seguir') : es('originalidad_corregir')}
              {revision.razon ? `: ${revision.razon}` : ''}
            </p>
          )}
          {error && <p className="text-error">{error}</p>}
        </div>
      )}
    </div>
  )
}
