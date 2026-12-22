"""Conector Facebook (V2, aun vacio en V1)."""

from __future__ import annotations

from .vacio import _ConectorVacio


class ConectorFacebook(_ConectorVacio):
    nombre = "facebook"
    nombre_mostrado = "Facebook"
    # Verificacion 2026-12-22 (doc oficial Facebook Pages API / Graph API):
    # pages_manage_posts + pages_read_engagement + pages_show_list; publish_video
    # solo si se publica video. Requiere tarea CREATE_CONTENT en la pagina.
    permisos = ["pages_manage_posts", "pages_read_engagement", "pages_show_list", "publish_video"]
    limites = {
        # 63206 es tope operativo citado por integradores; Meta no lo publica.
        "texto_max_caracteres": 63206,
        # video_max_seg y formato: no confirmados por doc oficial (ver v2_conectores.md).
        "no_publicar_duplicado_seguido": True,
    }
    exige_revision_app = False
