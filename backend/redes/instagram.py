"""Conector Instagram (V2, aun vacio en V1)."""

from __future__ import annotations

from .vacio import _ConectorVacio


class ConectorInstagram(_ConectorVacio):
    nombre = "instagram"
    nombre_mostrado = "Instagram"
    # Verificacion 2026-12-22 (doc oficial Instagram Graph API, Content Publishing):
    # instagram_basic + instagram_content_publish (Facebook Login). Para leer/gestionar
    # comentarios e insights se piden permisos adicionales (no incluidos: confirmar
    # el dia de construir).
    permisos = ["instagram_basic", "instagram_content_publish"]
    limites = {
        "texto_max_caracteres": 2200,
        "hashtags_max": 30,
        "menciones_max": 20,
        "contenedor_expira_horas": 24,
        "carrusel_max_items": 20,
        "imagen_formato": "jpg/png",
        # video_max_seg y aspectos: no confirmados por la doc oficial (ver v2_conectores.md).
    }
    exige_revision_app = False
