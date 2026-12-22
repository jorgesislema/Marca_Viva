"""Boveda de activos de marca (P03).

Reglas de la boveda:
- El ancla se guarda en `bovedas/<marca_id>/ancla/` con huella SHA-256.
  Cualquier intento de sobrescribir se RECHAZA y se registra (P03).
- Las vistas canonicas (frente, perfil, 3/4, cuerpo entero) se generan con el
  adaptador de imagen usando el ancla como referencia. El usuario aprueba cada
  una (Puerta 2) antes de guardarla como canonica.
- Una marca nunca ve la boveda de otra (todo cuelga de `bovedas/<marca_id>/`).
- Si el usuario sube foto de una persona real, se exige la casilla de permiso
  escrito. Sin marcar, no se guarda.
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..adaptadores.base import Resultado, exito, fallo
from ..adaptadores.cadena import get_cadena
from ..config import PROJECT_ROOT
from ..idiomas import t
from ..models import Personaje

# Vista canonica -> instruccion para el adaptador de imagen.
VISTAS_CANONICAS = ("frente", "perfil", "3_4", "cuerpo_entero")

# P12-2: solo se aceptan imagenes reales y se re-nombran al guardar.
# Nunca se ejecuta nada subido. Formatos permitidos: png, jpg, webp.
_FORMATO_A_EXT = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}


def _max_bytes() -> int:
    from ..config import get_config

    return get_config().settings.archivo_max_bytes


def _validar_imagen(datos: bytes, idioma: str) -> tuple[bool, str, str]:
    """Valida tamano y formato. Devuelve (ok, sufijo_normalizado, error)."""
    if len(datos) > _max_bytes():
        return False, "", t("archivo_muy_grande", idioma)
    if not datos:
        return False, "", t("archivo_no_imagen", idioma)
    try:
        import io

        from PIL import Image

        imagen = Image.open(io.BytesIO(datos))
        formato = (imagen.format or "").upper()
    except Exception:
        return False, "", t("archivo_no_imagen", idioma)
    sufijo = _FORMATO_A_EXT.get(formato)
    if sufijo is None:
        return False, "", t("archivo_no_imagen", idioma)
    return True, sufijo, ""


def registrar_consentimiento(db: Any, marca_id: int) -> None:
    """Guarda la fecha de aceptacion del consentimiento (P12-4, P03)."""
    from ..models import Marca

    marca = db.get(Marca, marca_id)
    if marca is not None and marca.consentimiento_fecha is None:
        marca.consentimiento_fecha = datetime.now(timezone.utc)
        db.commit()


def _raiz() -> Path:
    """Raiz de la boveda. Override por env en pruebas (`MARCAVIVA_BOVEDA_ROOT`)."""
    return Path(os.environ.get("MARCAVIVA_BOVEDA_ROOT") or (PROJECT_ROOT / "bovedas"))


def _ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _boveda(marca_id: int) -> Path:
    return _raiz() / str(marca_id)


def _ancla_dir(marca_id: int) -> Path:
    return _boveda(marca_id) / "ancla"


def _vistas_dir(marca_id: int) -> Path:
    return _boveda(marca_id) / "vistas"


def _logo_dir(marca_id: int) -> Path:
    return _boveda(marca_id) / "logo"


# ------------------------------------------------------------------ ancla
def archivo_ancla(marca_id: int) -> Optional[Path]:
    """Ruta del ancla si existe, si no None."""
    d = _ancla_dir(marca_id)
    if not d.exists():
        return None
    for p in sorted(d.glob("ancla.*")):
        if p.suffix != ".sha256":
            return p
    return None


def hash_ancla(marca_id: int) -> Optional[str]:
    archivo = archivo_ancla(marca_id)
    if archivo is None:
        return None
    return hashlib.sha256(archivo.read_bytes()).hexdigest()


def registrar_intento_sobrescritura(marca_id: int, detalle: str) -> Path:
    """Registra un intento de sobrescribir el ancla (P03)."""
    d = _ancla_dir(marca_id)
    d.mkdir(parents=True, exist_ok=True)
    log = d / "intentos.json"
    registros: list[dict[str, Any]] = []
    if log.exists():
        try:
            registros = json.loads(log.read_text(encoding="utf-8"))
        except Exception:
            registros = []
    registros.append({"fecha": _ahora_iso(), "intento": detalle})
    log.write_text(json.dumps(registros, ensure_ascii=False, indent=2), encoding="utf-8")
    return log


def intentos_sobrescritura(marca_id: int) -> list[dict[str, Any]]:
    log = _ancla_dir(marca_id) / "intentos.json"
    if not log.exists():
        return []
    try:
        return json.loads(log.read_text(encoding="utf-8"))
    except Exception:
        return []


def guardar_ancla(
    marca_id: int,
    datos: bytes,
    nombre: str,
    *,
    es_persona_real: bool = False,
    tiene_permiso_escrito: bool = False,
    idioma: str = "es",
) -> Resultado:
    """Guarda el ancla. Rechaza si ya existe, falta el permiso (P03) o el
    archivo no es una imagen valida (P12-2)."""
    if es_persona_real and not tiene_permiso_escrito:
        return fallo(
            "boveda", t("permiso_persona", idioma), clave="permiso_persona"
        )

    ok, sufijo, error = _validar_imagen(datos, idioma)
    if not ok:
        return fallo("boveda", error, clave="archivo_invalido")

    if archivo_ancla(marca_id) is not None:
        registrar_intento_sobrescritura(
            marca_id, f"intento de reemplazar ancla con {nombre!r}"
        )
        return fallo(
            "boveda", t("ancla_inmutable", idioma), clave="ancla_inmutable"
        )

    d = _ancla_dir(marca_id)
    d.mkdir(parents=True, exist_ok=True)
    # Re-nombra al guardar (P12-2): el sufijo sale del formato real, no del
    # nombre que mando el cliente (nunca se usa la extension del usuario).
    ruta = d / f"ancla{sufijo}"
    ruta.write_bytes(datos)
    huella = hashlib.sha256(datos).hexdigest()
    (d / "ancla.sha256").write_text(huella, encoding="utf-8")
    return exito("boveda", 0.0, ruta=str(ruta), hash=huella)


# ------------------------------------------------------------------ logo
def guardar_logo(marca_id: int, datos: bytes, nombre: str, *, idioma: str = "es") -> Resultado:
    ok, sufijo, error = _validar_imagen(datos, idioma)
    if not ok:
        return fallo("boveda", error, clave="archivo_invalido")
    d = _logo_dir(marca_id)
    d.mkdir(parents=True, exist_ok=True)
    ruta = d / f"logo{sufijo}"
    ruta.write_bytes(datos)
    return exito("boveda", 0.0, ruta=str(ruta))


# ------------------------------------------------------------------ vistas
def generar_vistas(
    marca_id: int,
    *,
    ancla_ruta: str = "",
    tipos: tuple[str, ...] = VISTAS_CANONICAS,
    idioma: str = "es",
) -> dict[str, Resultado]:
    """Genera candidatas a vista canonica (quedan esperando la Puerta 2)."""
    if not ancla_ruta:
        ancla_ruta = str(archivo_ancla(marca_id) or "")
    if not ancla_ruta:
        return {"_error": fallo("boveda", t("vista_sin_ancla", idioma))}

    resultados: dict[str, Resultado] = {}
    cadena = get_cadena("imagen")
    for tipo in tipos:
        r = cadena.ejecutar(
            instrucciones=f"vista canonica {tipo}",
            referencias=[ancla_ruta],
            tamano=(1024, 1024),
        )
        if r.ok:
            destino = _vistas_dir(marca_id) / tipo
            destino.mkdir(parents=True, exist_ok=True)
            candidata = destino / "candidata.png"
            origen = Path(r.datos["ruta"])
            candidata.write_bytes(origen.read_bytes())
            r.datos["ruta"] = str(candidata)
            r.datos["estado"] = "esperando_puerta_2"
        resultados[tipo] = r
    return resultados


def ruta_vista_aprobada(marca_id: int, tipo: str) -> Optional[Path]:
    p = _vistas_dir(marca_id) / tipo / "aprobada.png"
    return p if p.exists() else None


def aprobar_vista(
    db: Any,
    marca_id: int,
    tipo: str,
    decision: str,
    *,
    usuario: str = "",
    nota: str = "",
    idioma: str = "es",
) -> Resultado:
    """Aplica la decision de la Puerta 2 sobre una vista canonica."""
    if tipo not in VISTAS_CANONICAS:
        return fallo("boveda", f"Vista desconocida: {tipo!r}")

    candidata = _vistas_dir(marca_id) / tipo / "candidata.png"
    if not candidata.exists():
        return fallo("boveda", f"No hay vista pendiente para {tipo}.")

    from ..models import Aprobacion

    if decision == "aprobado":
        aprobada = _vistas_dir(marca_id) / tipo / "aprobada.png"
        aprobada.write_bytes(candidata.read_bytes())
        personaje = _anadir_vista_canonica(db, marca_id, tipo, str(aprobada))
        if personaje is not None:
            # La ficha debe reflejar la vista canonica recien aprobada.
            generar_ficha_personaje(db, marca_id, personaje)

    # Registrar la aprobacion (Puerta 2) en la tabla de auditoria.
    db.add(
        Aprobacion(
            marca_id=marca_id,
            puerta=2,
            objeto_tipo="vista_canonica",
            objeto_id=abs(hash(tipo)) % (10**9),
            decision=decision,
            nota=nota or tipo,
            usuario=usuario or "simulado",
            ia_participo="generador_vistas",
        )
    )
    db.commit()

    if decision == "aprobado":
        return exito("boveda", 0.0, tipo=tipo, ruta=str(ruta_vista_aprobada(marca_id, tipo)), estado="aprobado")
    return exito("boveda", 0.0, tipo=tipo, estado="rechazado")


def _anadir_vista_canonica(db: Any, marca_id: int, tipo: str, ruta: str) -> Personaje | None:
    personaje = db.query(Personaje).filter_by(marca_id=marca_id).first()
    if personaje is None:
        return None
    canonicas = dict(personaje.vistas_canonicas or {})
    canonicas[tipo] = ruta
    personaje.vistas_canonicas = canonicas
    db.commit()
    return personaje


# ------------------------------------------------------------------ fichas
def _ficha_path(marca_id: int) -> Path:
    return _boveda(marca_id) / "ficha_personaje.json"


def _kit_path(marca_id: int) -> Path:
    return _boveda(marca_id) / "brand_kit.json"


def generar_ficha_personaje(db: Any, marca_id: int, personaje: Personaje) -> dict[str, Any]:
    """ficha_personaje en JSON legible y editable (P03, salidas)."""
    ficha = {
        "marca_id": marca_id,
        "nombre_personaje": personaje.nombre,
        "rasgos_invariables": personaje.rasgos_invariables or {},
        "prohibiciones": personaje.prohibiciones or [],
        "rutas": {
            "ancla_ruta": personaje.ancla_ruta,
            "ancla_hash": hash_ancla(marca_id),
            "vistas_canonicas": personaje.vistas_canonicas or {},
        },
        "editable": True,
    }
    ruta = _ficha_path(marca_id)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(ficha, ensure_ascii=False, indent=2), encoding="utf-8")
    return ficha


def leer_ficha_personaje(marca_id: int) -> Optional[dict[str, Any]]:
    ruta = _ficha_path(marca_id)
    if not ruta.exists():
        return None
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return None


def guardar_ficha_personaje(marca_id: int, datos: dict[str, Any]) -> dict[str, Any]:
    """Edita la ficha (importar / editar a mano). Devuelve lo guardado."""
    ruta = _ficha_path(marca_id)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return datos


def generar_brand_kit(db: Any, marca: Any) -> dict[str, Any]:
    """brand_kit en JSON (P03, salidas)."""
    from ..models import FichaSonora

    voz = db.query(FichaSonora).filter_by(marca_id=marca.id).first()
    kit = {
        "marca_id": marca.id,
        "nombre": marca.nombre,
        "idioma": marca.idioma,
        "tono_texto": marca.tono_texto,
        "paleta": marca.paleta or {},
        "logo_ruta": marca.logo_ruta,
        "temas_prohibidos": marca.temas_prohibidos or [],
        "palabras_vetadas": marca.palabras_vetadas or [],
        "voz": voz.voz if voz else "",
    }
    ruta = _kit_path(marca.id)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(json.dumps(kit, ensure_ascii=False, indent=2), encoding="utf-8")
    return kit


def leer_brand_kit(marca_id: int) -> Optional[dict[str, Any]]:
    ruta = _kit_path(marca_id)
    if not ruta.exists():
        return None
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return None
