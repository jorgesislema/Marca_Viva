"""Verificador de secretos (P12-1).

Busca claves/tokens en el codigo fuente (backend/ y frontend/src/) y detecta
si algun secreto real configurado en `.env` aparece escrito en el codigo.

Uso (antes de cada commit):
    python scripts/verificar_secretos.py

Devuelve codigo 0 si esta limpio y 1 si encontro algo. No lee ni imprime
valores de secretos: solo reporta la ruta y el patron o el nombre de la clave.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Carpetas que jamas se revisan.
_SKIP_DIRS = {
    ".git", "node_modules", "dist", "__pycache__", ".venv", "venv",
    "storage", "bovedas", "salidas", "dataset",
}

# Extensiones de archivos de texto a revisar.
_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".json", ".md", ".toml",
         ".cfg", ".ini", ".yaml", ".yml", ".html", ".css"}

# Patrones de claves conocidas (el valor en si no se imprime).
_PATRONES = [
    ("AWS access key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("llave privada", re.compile(r"-----BEGIN (?:RSA|EC|OPENSSH|DSA|PGP) PRIVATE KEY-----")),
    ("token de GitHub", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("token de Slack", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("clave de Google", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("clave Stripe", re.compile(r"sk-(?:live|test)-[0-9A-Za-z]{20,}")),
    ("token de Telegram", re.compile(r"\b[0-9]{8,10}:[A-Za-z0-9_-]{35}\b")),
]

# Valores placeholder de config que no cuentan como secreto real.
_PLACEHOLDERS = {
    "cambia-esto-por-una-frase-larga-al-azar",
}


def _archivos(raiz: Path) -> list[Path]:
    salida: list[Path] = []
    for carpeta in (raiz / "backend", raiz / "frontend" / "src"):
        if not carpeta.exists():
            continue
        for p in sorted(carpeta.rglob("*")):
            if p.is_dir():
                continue
            if any(part in _SKIP_DIRS for part in p.parts):
                continue
            if p.suffix.lower() in _EXTS and not p.name.endswith(".min.js"):
                salida.append(p)
    return salida


def _secretos_configurados() -> dict[str, str]:
    """Secretos reales de la config (los que vienen de `.env`), por nombre."""
    try:
        sys.path.insert(0, str(ROOT))
        from backend.config import get_config

        s = get_config().settings
    except Exception:
        return {}
    campos = {
        "APP_SECRET": s.app_secret,
        "SENSENOVA_API_KEY": s.sensenova_api_key,
        "LLM_API_KEY": s.llm_api_key,
        "VIDEO_API_KEY": s.video_api_key,
        "YOUTUBE_API_KEY": s.youtube_api_key,
        "META_APP_SECRET": s.meta_app_secret,
        "TIKTOK_CLIENT_SECRET": s.tiktok_client_secret,
        "YOUTUBE_OAUTH_CLIENT_SECRET": s.youtube_oauth_client_secret,
        "WHATSAPP_TOKEN": s.whatsapp_token,
    }
    return {k: v for k, v in campos.items() if v and v not in _PLACEHOLDERS}


def detectar_secretos(raiz: Path | None = None) -> list[str]:
    """Devuelve una lista de hallazgos (mensajes). Vacia si esta limpio."""
    raiz = raiz or ROOT
    hallazgos: list[str] = []
    secretos = _secretos_configurados()

    for p in _archivos(raiz):
        try:
            texto = p.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        for nombre, patron in _PATRONES:
            if patron.search(texto):
                rel = p.relative_to(raiz)
                hallazgos.append(f"{rel}: patron '{nombre}'")
        for nombre_clave, valor in secretos.items():
            if valor and valor in texto:
                rel = p.relative_to(raiz)
                hallazgos.append(f"{rel}: contiene el secreto {nombre_clave}")

    # Quitar duplicados manteniendo orden.
    vistos: set[str] = set()
    unicos: list[str] = []
    for h in hallazgos:
        if h not in vistos:
            vistos.add(h)
            unicos.append(h)
    return unicos


def main() -> int:
    hallazgos = detectar_secretos()
    if hallazgos:
        print("SECRETOS POSIBLES EN EL CODIGO:")
        for h in hallazgos:
            print(" -", h)
        return 1
    print("OK: no se encontraron secretos en el codigo.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
