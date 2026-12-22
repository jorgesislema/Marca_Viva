"""Esqueleto de integracion OAuth real (V2, sin conectar).

Este modulo deja PREPARADA la maquinaria OAuth de cada red sin conectar nada:
- CONFIG_OAUTH: URLs de autorizacion y token, scopes y parametros por red
  (verificados contra la documentacion oficial el 2026-12-22).
- url_autorizacion(): construye la URL de consentimiento (pura, no llama a la red).
- intercambiar_codigo(): intercambia el codigo de autorizacion por un token.
  Es la UNICA funcion que haria una llamada HTTP real y solo se ejecuta si hay
  credenciales en la config; si no, devuelve "sin_credenciales". El cliente HTTP
  es inyectable para probar con mocks sin llamar a ninguna red.

Nada de esto corre en modo simulado ni sin claves en `.env`: la integracion real
queda deshabilitada hasta el dia de construir (ver `docs_internas/v2_conectores.md`).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlencode

# Campos de la config que guardan las credenciales de cada red.
CREDENCIALES_POR_RED: dict[str, tuple[str, str]] = {
    "youtube": ("youtube_oauth_client_id", "youtube_oauth_client_secret"),
    "instagram": ("meta_app_id", "meta_app_secret"),
    "facebook": ("meta_app_id", "meta_app_secret"),
    "tiktok": ("tiktok_client_key", "tiktok_client_secret"),
}


@dataclass(frozen=True)
class ConfigOauth:
    """Configuracion OAuth de una red (verificada contra doc oficial)."""

    auth_url: str
    token_url: str
    scopes: list[str]
    scope_joiner: str = " "   # Google separa con espacio; Meta/TikTok con coma.
    parametro_cliente: str = "client_id"  # TikTok usa client_key.


CONFIG_OAUTH: dict[str, ConfigOauth] = {
    # YouTube Data API v3 / Google OAuth 2.0 (web server).
    "youtube": ConfigOauth(
        auth_url="https://accounts.google.com/o/oauth2/v2/auth",
        token_url="https://oauth2.googleapis.com/token",
        scopes=[
            "https://googleapis.com/auth/youtube.upload",
            "https://googleapis.com/auth/youtube.force-ssl",
        ],
        scope_joiner=" ",
        parametro_cliente="client_id",
    ),
    # Instagram Graph API (Meta, Facebook Login).
    "instagram": ConfigOauth(
        auth_url="https://www.facebook.com/v27.0/dialog/oauth",
        token_url="https://graph.facebook.com/v27.0/oauth/access_token",
        scopes=["instagram_basic", "instagram_content_publish"],
        scope_joiner=",",
        parametro_cliente="client_id",
    ),
    # Facebook Pages API / Graph API.
    "facebook": ConfigOauth(
        auth_url="https://www.facebook.com/v27.0/dialog/oauth",
        token_url="https://graph.facebook.com/v27.0/oauth/access_token",
        scopes=["pages_manage_posts", "pages_read_engagement", "pages_show_list", "publish_video"],
        scope_joiner=",",
        parametro_cliente="client_id",
    ),
    # TikTok Content Posting API / Login Kit v2.
    "tiktok": ConfigOauth(
        auth_url="https://tiktok.com/v2/auth/authorize/",
        token_url="https://open.tiktokapis.com/v2/oauth/token/",
        scopes=["video.publish", "video.upload"],
        scope_joiner=",",
        parametro_cliente="client_key",
    ),
}


def obtener_config(red: str) -> ConfigOauth | None:
    return CONFIG_OAUTH.get(red)


def credenciales_de(settings: Any, red: str) -> tuple[str, str]:
    """(client_id/Key, client_secret) de la config, o ("", "") si faltan."""
    campos = CREDENCIALES_POR_RED.get(red)
    if campos is None:
        return ("", "")
    return (getattr(settings, campos[0], "") or "", getattr(settings, campos[1], "") or "")


def url_autorizacion(
    red: str,
    client_id: str,
    redirect_uri: str,
    estado: str = "",
    scopes: list[str] | None = None,
) -> str:
    """Construye la URL de consentimiento OAuth (sin llamar a la red)."""
    cfg = obtener_config(red)
    if cfg is None:
        raise ValueError(f"Red sin config OAuth: {red}")
    params = {
        cfg.parametro_cliente: client_id,
        "response_type": "code",
        "scope": cfg.scope_joiner.join(scopes if scopes is not None else cfg.scopes),
        "redirect_uri": redirect_uri,
        "state": estado,
    }
    return f"{cfg.auth_url}?{urlencode(params)}"


def intercambiar_codigo(
    red: str,
    codigo: str,
    redirect_uri: str,
    settings: Any,
    http: Callable[[str, dict[str, str]], tuple[int, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Intercambia el codigo de autorizacion por un token (POST al token_url).

    - Sin credenciales en la config: devuelve {"ok": False, "error": "sin_credenciales"}
      (no hace ninguna llamada HTTP).
    - Con credenciales: POST `application/x-www-form-urlencoded` al token_url.
      `http` es inyectable (firma http(url, data) -> (status, json)) para probar
      con mocks; por defecto usa httpx (llamada real, solo en modo real).
    """
    cfg = obtener_config(red)
    if cfg is None:
        return {"ok": False, "error": "red_desconocida"}
    client_id, client_secret = credenciales_de(settings, red)
    if not client_id or not client_secret:
        return {"ok": False, "error": "sin_credenciales"}

    data: dict[str, str] = {
        "grant_type": "authorization_code",
        "code": codigo,
        "redirect_uri": redirect_uri,
    }
    if cfg.parametro_cliente == "client_key":
        data["client_key"] = client_id
        data["client_secret"] = client_secret
    else:
        data["client_id"] = client_id
        data["client_secret"] = client_secret

    if http is None:
        import httpx

        try:
            resp = httpx.post(cfg.token_url, data=data, timeout=30)
            status, payload = resp.status_code, resp.json()
        except Exception as exc:  # noqa: BLE001 - se devuelve como error legible.
            return {"ok": False, "error": f"error_http: {exc}"}
    else:
        status, payload = http(cfg.token_url, data)

    if status >= 400 or not isinstance(payload, dict):
        return {"ok": False, "error": f"token_rechazado_{status}", "detalle": payload}
    return {"ok": True, **payload}
