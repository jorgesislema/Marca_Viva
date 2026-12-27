"""Configuracion de MarcaViva.

Lee las variables de `.env` (raiz del proyecto) y las expone tipadas.
Regla P00-5: `MODO_SIMULADO` por defecto es true. Si se pide modo real
(`MODO_SIMULADO=false`) pero falta una clave obligatoria, el servidor
arranca IGUAL en modo simulado y lo anuncia en `avisos` (P01, punto 2).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Raiz del proyecto: carpeta que contiene a `backend/`.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Variables obligatorias cuando se corre en modo real (MODO_SIMULADO=false).
# Solo las de proveedores YA implementados (texto LLM e imagen SenseNova):
# el video real sigue siendo stub y no debe bloquear toda la app (T32).
# Sin estas claves no se puede llamar a un proveedor de pago, asi que el
# servidor se degrada a modo simulado.
CLAVES_OBLIGATORIAS_REAL = (
    "SENSENOVA_API_KEY",
    "LLM_API_KEY",
)


class Settings(BaseModel):
    """Valores tipados de todas las variables de `.env.example`."""

    # General
    app_name: str = "MarcaViva"
    app_secret: str = "cambia-esto-por-una-frase-larga-al-azar"
    idioma_por_defecto: str = "es"  # es | en
    tema_por_defecto: str = "system"  # light | dark | system
    zona_horaria: str = "America/Guayaquil"

    # Modo seguro
    modo_simulado: bool = True

    # Base de datos
    database_url: str = "sqlite:///./storage/marcaviva.db"

    # IA de imagenes (SenseNova)
    sensenova_api_key: str = ""
    sensenova_base_url: str = ""
    sensenova_image_model: str = ""
    sensenova_max_referencias: int = Field(default=4, ge=1, le=8)

    # IA de texto
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_model: str = ""

    # IA de video
    video_provider: str = ""
    video_api_key: str = ""
    video_base_url: str = ""
    video_creditos_max: int = Field(default=5, ge=0)
    # P16: tope duro de creditos totales. Nunca se pasa: el gobernador
    # bloquea cualquier paso que haria superar este limite.
    creditos_max_totales: int = Field(default=5000, ge=1)

    # Voz y subtitulos
    tts_engine: str = "kokoro"  # kokoro | piper
    stt_engine: str = "faster-whisper"

    # Tendencias
    youtube_api_key: str = ""
    tendencias_pais: str = "EC"
    tendencias_vida_horas: int = Field(default=72, ge=1)

    # Limites de gasto y reintentos
    presupuesto_diario_usd: float = Field(default=1.00, ge=0)
    max_reintentos: int = Field(default=3, ge=1)
    puerta_expira_horas: int = Field(default=48, ge=1)

    # P02: margen por tomas repetidas en el costo estimado (antes de `approved`).
    margen_repetition: float = Field(default=0.35, ge=0)
    # P08: calibracion del validador y tope de segundos por toma corta.
    umbral_consistencia: float = Field(default=0.75, ge=0, le=1)
    video_segundos_max_toma: int = Field(default=5, ge=1)

    # P12-2: limites de archivos subidos (bytes).
    archivo_max_bytes: int = Field(default=10_485_760, ge=1)  # 10 MB
    csv_max_bytes: int = Field(default=2_097_152, ge=1)  # 2 MB

    # V2: redes sociales (se dejan vacias hasta V2)
    meta_app_id: str = ""
    meta_app_secret: str = ""
    tiktok_client_key: str = ""
    tiktok_client_secret: str = ""
    youtube_oauth_client_id: str = ""
    youtube_oauth_client_secret: str = ""
    whatsapp_token: str = ""
    # Redirect URI registrada en cada plataforma para el flujo OAuth real (V2).
    # Vacia = el esqueleto de integracion real no puede construir la URL de
    # autorizacion (sin inventar valores).
    marcaviva_redirect_uri: str = ""

    # Context.dev (P16B): lista semilla de marcas a evitar.
    # Costos leidos de la documentacion oficial el 2026-12-24:
    # POST /v1/brand = 10 creditos; GET /v1/brand/search = 1 credito
    # (gratis en Pro+). `creditos_max` es el tope normal por corrida;
    # `creditos_tope_duro` es el limite que NUNCA se pasa.
    context_dev_api_key: str = ""
    context_dev_base_url: str = "https://api.context.dev/v1"
    context_dev_creditos_max: int = Field(default=4000, ge=0)
    context_dev_creditos_tope_duro: int = Field(default=5000, ge=1)
    context_dev_brand_costo: int = Field(default=10, ge=0)
    context_dev_search_costo: int = Field(default=1, ge=0)

    @property
    def modo_simulado_efectivo(self) -> bool:
        """Modo real solo si se pidio y hay claves obligatorias."""
        return self.modo_simulado


class ConfigContext(BaseModel):
    """Configuracion + avisos de arranque (lo que usa el resto del codigo)."""

    settings: Settings
    avisos: List[str] = Field(default_factory=list)

    @property
    def modo_simulado(self) -> bool:
        return self.settings.modo_simulado_efectivo


def _load_settings() -> Settings:
    """Carga `.env` y construye Settings con valores por defecto seguros."""
    load_dotenv(PROJECT_ROOT / ".env", override=False)

    def _bool(value: str | None, default: bool) -> bool:
        if value is None or value.strip() == "":
            return default
        return value.strip().lower() in {"1", "true", "yes", "si", "on"}

    def _int(value: str | None, default: int) -> int:
        if value is None or value.strip() == "":
            return default
        try:
            return int(value)
        except ValueError:
            return default

    def _float(value: str | None, default: float) -> float:
        if value is None or value.strip() == "":
            return default
        try:
            return float(value)
        except ValueError:
            return default

    env = os.environ

    return Settings(
        app_name=env.get("APP_NAME", "MarcaViva"),
        app_secret=env.get("APP_SECRET", "cambia-esto-por-una-frase-larga-al-azar"),
        idioma_por_defecto=env.get("IDIOMA_POR_DEFECTO", "es"),
        tema_por_defecto=env.get("TEMA_POR_DEFECTO", "system"),
        zona_horaria=env.get("ZONA_HORARIA", "America/Guayaquil"),
        modo_simulado=_bool(env.get("MODO_SIMULADO"), True),
        database_url=env.get("DATABASE_URL", "sqlite:///./storage/marcaviva.db"),
        sensenova_api_key=env.get("SENSENOVA_API_KEY", ""),
        sensenova_base_url=env.get("SENSENOVA_BASE_URL", ""),
        sensenova_image_model=env.get("SENSENOVA_IMAGE_MODEL", ""),
        sensenova_max_referencias=_int(env.get("SENSENOVA_MAX_REFERENCIAS"), 4),
        llm_api_key=env.get("LLM_API_KEY", ""),
        llm_base_url=env.get("LLM_BASE_URL", ""),
        llm_model=env.get("LLM_MODEL", ""),
        video_provider=env.get("VIDEO_PROVIDER", ""),
        video_api_key=env.get("VIDEO_API_KEY", ""),
        video_base_url=env.get("VIDEO_BASE_URL", ""),
        video_creditos_max=_int(env.get("VIDEO_CREDITOS_MAX"), 5),
        creditos_max_totales=_int(env.get("CREDITOS_MAX_TOTALES"), 5000),
        tts_engine=env.get("TTS_ENGINE", "kokoro"),
        stt_engine=env.get("STT_ENGINE", "faster-whisper"),
        youtube_api_key=env.get("YOUTUBE_API_KEY", ""),
        tendencias_pais=env.get("TENDENCIAS_PAIS", "EC"),
        tendencias_vida_horas=_int(env.get("TENDENCIAS_VIDA_HORAS"), 72),
        presupuesto_diario_usd=_float(env.get("PRESUPUESTO_DIARIO_USD"), 1.00),
        max_reintentos=_int(env.get("MAX_REINTENTOS"), 3),
        puerta_expira_horas=_int(env.get("PUERTA_EXPIRA_HORAS"), 48),
        archivo_max_bytes=_int(env.get("ARCHIVO_MAX_BYTES"), 10_485_760),
        csv_max_bytes=_int(env.get("CSV_MAX_BYTES"), 2_097_152),
        meta_app_id=env.get("META_APP_ID", ""),
        meta_app_secret=env.get("META_APP_SECRET", ""),
        tiktok_client_key=env.get("TIKTOK_CLIENT_KEY", ""),
        tiktok_client_secret=env.get("TIKTOK_CLIENT_SECRET", ""),
        youtube_oauth_client_id=env.get("YOUTUBE_OAUTH_CLIENT_ID", ""),
        youtube_oauth_client_secret=env.get("YOUTUBE_OAUTH_CLIENT_SECRET", ""),
        whatsapp_token=env.get("WHATSAPP_TOKEN", ""),
        marcaviva_redirect_uri=env.get("MARCAVIVA_REDIRECT_URI", ""),
        context_dev_api_key=env.get("CONTEXT_DEV_API_KEY", ""),
        context_dev_base_url=env.get("CONTEXT_DEV_BASE_URL") or "https://api.context.dev/v1",
        context_dev_creditos_max=_int(env.get("CONTEXT_DEV_CREDITOS_MAX"), 4000),
        context_dev_creditos_tope_duro=_int(env.get("CONTEXT_DEV_CREDITOS_TOPE_DURO"), 5000),
        context_dev_brand_costo=_int(env.get("CONTEXT_DEV_BRAND_COSTO"), 10),
        context_dev_search_costo=_int(env.get("CONTEXT_DEV_SEARCH_COSTO"), 1),
    )


def _validar(settings: Settings) -> tuple[Settings, List[str]]:
    """Degrada a modo simulado si falta una clave obligatoria en modo real.

    Devuelve (settings_final, avisos).
    """
    avisos: List[str] = []

    if settings.modo_simulado:
        return settings, avisos

    faltantes = [k for k in CLAVES_OBLIGATORIAS_REAL if not getattr(settings, _campo_de(k))]
    if faltantes:
        avisos.append(
            "Modo real solicitado pero faltan claves obligatorias ("
            + ", ".join(faltantes)
            + "). El servidor arranca en MODO_SIMULADO=true."
        )
        settings = settings.model_copy(update={"modo_simulado": True})

    return settings, avisos


def _campo_de(clave_env: str) -> str:
    """Convierte nombre de variable de entorno a campo del Settings."""
    return clave_env.lower()


_cache: ConfigContext | None = None


def get_config() -> ConfigContext:
    """Devuelve la configuracion global (se calcula una sola vez)."""
    global _cache
    if _cache is None:
        base = _load_settings()
        final, avisos = _validar(base)
        _cache = ConfigContext(settings=final, avisos=avisos)
    return _cache


def reset_config() -> None:
    """Solo para pruebas: vuelve a leer `.env` en la siguiente llamada."""
    global _cache
    _cache = None
