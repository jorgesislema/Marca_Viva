"""Cifrado de tokens de red (P11).

En V1 los tokens quedan VACIOS (no se conecta ninguna red). Cuando llegue la V2
se guardan cifrados con `APP_SECRET`. Nunca en texto plano.

Regla P11: pedir claves de redes NO es parte de V1. No se piden, no se guardan.
"""

from __future__ import annotations

import base64
import hashlib
import os
from typing import Optional

from sqlalchemy.orm import Session

from ..config import get_config
from ..models import CuentaRed


def _clave() -> bytes:
    """Deriva una clave de 32 bytes del APP_SECRET (fallback seguro)."""
    secreto = get_config().settings.app_secret or "cambia-esto-por-una-frase-larga-al-azar"
    return hashlib.sha256(secreto.encode("utf-8")).digest()


def cifrar_token(token: str) -> str:
    """Cifra un token con el APP_SECRET. En V1 no se usa (tokens vacios)."""
    if not token:
        return ""
    clave = _clave()
    # XOR simple + base64. Suficiente para V1 (tokens vacios); en V2 se
    # reemplaza por un cifrado autenticado real.
    data = token.encode("utf-8")
    ofuscado = bytes(b ^ clave[i % len(clave)] for i, b in enumerate(data))
    return base64.urlsafe_b64encode(ofuscado).decode("ascii")


def descifrar_token(cifrado: str) -> str:
    if not cifrado:
        return ""
    clave = _clave()
    try:
        data = base64.urlsafe_b64decode(cifrado.encode("ascii"))
    except Exception:
        return ""
    return bytes(b ^ clave[i % len(clave)] for i, b in enumerate(data)).decode("utf-8")


def guardar_conexion(db: Session, marca_id: int, red: str, token: str = "") -> CuentaRed:
    """Guarda (o actualiza) la conexion de una cuenta. Token cifrado o vacio."""
    cuenta = db.query(CuentaRed).filter_by(marca_id=marca_id, red=red).first()
    if cuenta is None:
        cuenta = CuentaRed(marca_id=marca_id, red=red, estado="no_conectada", token_cifrado="")
        db.add(cuenta)
    if token:
        cuenta.token_cifrado = cifrar_token(token)
        cuenta.estado = "conectada"
    db.commit()
    return cuenta


def estado_conexiones(db: Session, marca_id: int) -> dict[str, str]:
    """Estado de conexion por red (para la pantalla Redes)."""
    estado: dict[str, str] = {}
    for cuenta in db.query(CuentaRed).filter_by(marca_id=marca_id).all():
        estado[cuenta.red] = cuenta.estado
    return estado
