"""Asistente "Crear marca" (P03, flujo de 5 pasos).

Crea y guarda los activos que hacen que el personaje y la marca se vean y
suenen siempre iguales: Marca, Personaje (con ancla), FichaSonora, Perfiles
de Entrega por plataforma, brand_kit.json y ficha_personaje.json. Tambien
genera las vistas canonicas (quedan esperando la Puerta 2).
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import FichaSonora, Marca, PerfilEntrega, Personaje
from .boveda import (
    generar_brand_kit,
    generar_ficha_personaje,
    generar_vistas,
    guardar_ancla,
    guardar_logo,
    registrar_consentimiento,
)
from .trabajos import ErrorDeDominio

# Perfil de entrega por defecto por plataforma (P03, paso 5).
PERFILES_ENTREGA_DEFECTO: dict[str, dict[str, Any]] = {
    "youtube": {"formato": "vertical", "duracion_max": 60, "reglas": {"tipo": "video", "aspecto": "9:16"}},
    "instagram": {"formato": "cuadrado", "duracion_max": 60, "reglas": {"tipo": "imagen_video", "aspecto": "1:1"}},
    "tiktok": {"formato": "vertical", "duracion_max": 60, "reglas": {"tipo": "video", "aspecto": "9:16"}},
    "facebook": {"formato": "horizontal", "duracion_max": 240, "reglas": {"tipo": "imagen_video", "aspecto": "16:9"}},
}


def crear_marca_completa(
    db: Session,
    *,
    nombre: str,
    idioma: str = "es",
    tono_texto: str = "",
    temas_prohibidos: list[Any] | None = None,
    palabras_vetadas: list[Any] | None = None,
    paleta: dict[str, Any] | None = None,
    logo_bytes: bytes | None = None,
    logo_nombre: str = "",
    ancla_bytes: bytes,
    ancla_nombre: str = "ancla.png",
    es_persona_real: bool = False,
    tiene_permiso_escrito: bool = False,
    rasgos_invariables: dict[str, Any] | None = None,
    prohibiciones: list[Any] | None = None,
    nombre_personaje: str = "Personaje",
    voz: str = "",
    plataformas: list[str] | None = None,
    idioma_mensajes: str = "es",
) -> dict[str, Any]:
    """Ejecuta el asistente completo. Lanza ErrorDeDominio si algo falla."""
    marca = Marca(
        nombre=nombre,
        idioma=idioma,
        tono_texto=tono_texto,
        paleta=paleta or {},
        temas_prohibidos=temas_prohibidos or [],
        palabras_vetadas=palabras_vetadas or [],
    )
    db.add(marca)
    db.flush()  # obtener marca.id sin commit (para rollback limpio)

    # Paso 2: logo (opcional). Si se sube, debe ser una imagen valida (P12-2).
    if logo_bytes:
        res_logo = guardar_logo(marca.id, logo_bytes, logo_nombre, idioma=idioma_mensajes)
        if not res_logo.ok:
            db.rollback()
            raise ErrorDeDominio(res_logo.error_legible)
        marca.logo_ruta = res_logo.datos["ruta"]

    # Paso 3: ancla del personaje (inmutable, con permiso si es persona real).
    res_ancla = guardar_ancla(
        marca.id,
        ancla_bytes,
        ancla_nombre,
        es_persona_real=es_persona_real,
        tiene_permiso_escrito=tiene_permiso_escrito,
        idioma=idioma_mensajes,
    )
    if not res_ancla.ok:
        db.rollback()
        raise ErrorDeDominio(res_ancla.error_legible)

    # P12-4: casilla obligatoria si es persona real -> guardar la fecha.
    if es_persona_real and tiene_permiso_escrito:
        registrar_consentimiento(db, marca.id)

    personaje = Personaje(
        marca_id=marca.id,
        nombre=nombre_personaje,
        ancla_ruta=res_ancla.datos["ruta"],
        rasgos_invariables=rasgos_invariables or {},
        prohibiciones=prohibiciones or [],
        vistas_canonicas={},
    )
    db.add(personaje)

    # Paso 4: voz de la Ficha Sonora.
    db.add(FichaSonora(marca_id=marca.id, voz=voz))

    # Paso 5: perfiles de entrega por plataforma.
    for plataforma in plataformas or []:
        perfil = PERFILES_ENTREGA_DEFECTO.get(plataforma.lower(), {})
        db.add(
            PerfilEntrega(
                marca_id=marca.id,
                plataforma=plataforma.lower(),
                formato=perfil.get("formato", ""),
                duracion_max=perfil.get("duracion_max"),
                reglas=perfil.get("reglas", {}),
            )
        )

    db.commit()
    db.refresh(marca)
    db.refresh(personaje)

    ficha = generar_ficha_personaje(db, marca.id, personaje)
    kit = generar_brand_kit(db, marca)

    # Vistas canonicas (candidatas, esperando Puerta 2) en modo simulado.
    vistas = generar_vistas(
        marca.id, ancla_ruta=personaje.ancla_ruta, idioma=idioma_mensajes
    )

    return {
        "marca_id": marca.id,
        "marca": marca,
        "personaje": personaje,
        "ficha_personaje": ficha,
        "brand_kit": kit,
        "vistas": {k: v.datos for k, v in vistas.items()},
    }
