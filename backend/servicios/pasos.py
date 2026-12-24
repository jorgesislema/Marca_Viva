"""Ejecucion de un paso de produccion con gobernador (P02).

Flujo completo:
1. Se toma el adaptador activo de la cadena y su costo estimado.
2. El gobernador autoriza (presupuesto, video, aprobacion).
3. Si no autoriza: el trabajo pasa a `escalado` con el mensaje fijo.
4. Si autoriza: corre el adaptador y, si fue exitoso, se guarda el consumo.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..adaptadores.base import Resultado
from ..adaptadores.cadena import get_cadena
from ..gobernador import Gobernador
from ..models import Trabajo
from .trabajos import registrar_consumo

# Unidad de consumo asociada a cada tipo de adaptador (P01, tabla consumo).
UNIDAD_POR_TIPO = {
    "imagen": "imagen",
    "video": "video",
    "texto": "token",
    "voz": "token",
    "subtitulos": "token",
    "vision": "token",
}


def ejecutar_paso(
    db: Session,
    marca_id: int,
    tipo: str,
    *,
    aprobado_para_gasto: bool = False,
    idioma: str = "es",
    trabajo_id: int | None = None,
    **kwargs: Any,
) -> Resultado:
    """Ejecuta un paso respetando el gobernador. No lanza excepciones."""
    # P16 Parte 2: filtro de entrada ANTES de llamar a la IA. Si el pedido o
    # las referencias nombran un termino de la lista_bloqueo, no se llama ni
    # se gasta (el trabajo queda escalado con el mensaje fijo).
    from .originalidad import revisar_entrada

    ok_entrada, motivo_entrada = revisar_entrada(
        db,
        instrucciones=str(kwargs.get("instrucciones", "") or ""),
        referencias=list(kwargs.get("referencias") or []),
        idioma=idioma,
    )
    if not ok_entrada:
        _escalar_trabajo(db, trabajo_id, motivo_entrada)
        db.commit()
        return Resultado(
            ok=False,
            proveedor="filtro",
            error_legible=motivo_entrada,
            datos={"clave": "filtro_bloqueado", "bloqueado": True},
        )

    cadena = get_cadena(tipo)
    activo = cadena.activo
    estimado = activo.costo_estimado(**kwargs) if activo else 0.0

    gobernador = Gobernador(db)
    autorizacion = gobernador.autorizar(
        marca_id, tipo, estimado, aprobado_para_gasto=aprobado_para_gasto, idioma=idioma
    )

    if not autorizacion.permitido:
        _escalar_trabajo(db, trabajo_id, autorizacion.motivo)
        db.commit()
        return Resultado(
            ok=False,
            proveedor="gobernador",
            error_legible=autorizacion.motivo,
            datos={"clave": autorizacion.clave, "bloqueado": True},
        )

    resultado = cadena.ejecutar(**kwargs)

    if resultado.ok:
        registrar_consumo(
            db,
            marca_id=marca_id,
            proveedor=resultado.proveedor,
            unidad=UNIDAD_POR_TIPO.get(tipo, "token"),
            cantidad=1,
            costo=resultado.costo,
        )
        db.commit()

    return resultado


def _escalar_trabajo(db: Session, trabajo_id: int | None, motivo: str) -> None:
    if trabajo_id is None:
        return
    trabajo = db.get(Trabajo, trabajo_id)
    if trabajo is None:
        return
    trabajo.estado = "escalado"
    trabajo.error = motivo
