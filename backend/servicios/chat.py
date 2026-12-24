"""Chat de apoyo por marca (P15).

Un solo usuario local, sin login (P00). El chat NO pasa por puertas de
aprobacion: es una conversacion de apoyo. Las imagenes se validan como en
P12-2 (solo png/jpg/webp, maximo ARCHIVO_MAX_BYTES) y se guardan en
`bovedas/<marca_id>/chat/`. Se sirven con `GET /api/archivo?ruta=...`
(nunca rutas internas del sistema).

Los mensajes del asistente usan texto fijo de `backend/idiomas.py`; nunca
se inventan datos (P00-12).
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..idiomas import t
from .boveda import _raiz, _validar_imagen


def _chat_dir(marca_id: int) -> Path:
    return _raiz() / str(marca_id) / "chat"


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _guardar_imagen(marca_id: int, datos: bytes, idioma: str) -> tuple[str, str]:
    """Valida tamano/formato (P12-2) y guarda la imagen re-nombrada.

    Devuelve (ruta, "") si ok o ("", error_legible) si falla.
    """
    ok, sufijo, error = _validar_imagen(datos, idioma)
    if not ok:
        return "", error
    d = _chat_dir(marca_id)
    d.mkdir(parents=True, exist_ok=True)
    # Re-nombre con el formato real detectado (nunca la extension del usuario).
    nombre = f"img_{int(time.time() * 1000)}{sufijo}"
    ruta = d / nombre
    ruta.write_bytes(datos)
    return str(ruta), ""


def _salida(m: Any) -> dict[str, Any]:
    return {
        "id": m.id,
        "rol": m.rol,
        "texto": m.texto,
        "imagen_ruta": m.imagen_ruta,
        "creado_en": m.creado_en.isoformat() if m.creado_en else _ahora_iso(),
    }


def listar_mensajes(db: Any, marca_id: int) -> list[dict[str, Any]]:
    """Mensajes de UNA marca, en orden. Nunca de otra (aislamiento P01-5)."""
    from ..models import MensajeChat

    filas = (
        db.query(MensajeChat)
        .filter(MensajeChat.marca_id == marca_id)
        .order_by(MensajeChat.id)
        .all()
    )
    return [_salida(m) for m in filas]


def enviar_mensaje(
    db: Any,
    marca_id: int,
    *,
    texto: str = "",
    imagen_bytes: bytes | None = None,
    idioma: str = "es",
) -> list[dict[str, Any]]:
    """Crea el mensaje del usuario y la respuesta del asistente.

    Devuelve los dos mensajes creados. Si la imagen es invalida, lanza
    `ValueError` con el mensaje legible (ES/EN) y no deja mensajes a medias.
    """
    from ..models import MensajeChat

    if not texto.strip() and not imagen_bytes:
        raise ValueError(t("chat_vacio", idioma))

    usuario = MensajeChat(marca_id=marca_id, rol="usuario", texto=texto.strip())
    if imagen_bytes:
        ruta, error = _guardar_imagen(marca_id, imagen_bytes, idioma)
        if error:
            raise ValueError(error)
        usuario.imagen_ruta = ruta
    db.add(usuario)

    # Respuesta del asistente: texto fijo, nunca inventado (P00-12).
    respuesta = t(
        "chat_recibido_imagen" if imagen_bytes else "chat_recibido_mensaje", idioma
    )
    asistente = MensajeChat(marca_id=marca_id, rol="asistente", texto=respuesta)
    db.add(asistente)
    db.commit()
    db.refresh(usuario)
    db.refresh(asistente)
    return [_salida(usuario), _salida(asistente)]
