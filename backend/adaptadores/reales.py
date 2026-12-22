"""Adaptadores reales de proveedores (P02).

"Vacios si falta clave": si falta la configuracion devuelven `ok=False` con
un error legible. Nunca lanzan excepciones (P02, criterio de listo).

Las llamadas HTTP concretas a cada proveedor se integran al conectar la
cuenta (quedan como TODO de P02): aqui se garantiza el contrato y el manejo
de errores. Regla P00-12: no se inventan endpoints.
"""

from __future__ import annotations

from typing import Any

from ..config import get_config
from .base import AdaptadorBase, Resultado, fallo


def _campo(clave_env: str) -> str:
    return clave_env.lower()


class _RealStub(AdaptadorBase):
    """Base para proveedores reales. Exige claves; si faltan, error legible."""

    claves_requeridas: tuple[str, ...] = ()

    def _faltantes(self) -> list[str]:
        cfg = get_config().settings
        return [c for c in self.claves_requeridas if not getattr(cfg, _campo(c), "")]

    def disponible(self) -> bool:
        return not self._faltantes()

    def ejecutar(self, **kwargs: Any) -> Resultado:
        faltantes = self._faltantes()
        if faltantes:
            return fallo(
                self.proveedor,
                f"Falta configurar {', '.join(faltantes)} para el proveedor {self.proveedor}.",
            )
        # Regla P00-12: la integracion HTTP real se hace al conectar la cuenta.
        return fallo(
            self.proveedor,
            f"Proveedor {self.proveedor} configurado: la llamada real se integra al conectar la cuenta (TODO P02).",
        )


class SenseNovaImagen(_RealStub):
    tipo = "imagen"
    proveedor = "sensenova"
    orden = 0
    claves_requeridas = ("SENSENOVA_API_KEY", "SENSENOVA_BASE_URL", "SENSENOVA_IMAGE_MODEL")


class LLMTexto(_RealStub):
    tipo = "texto"
    proveedor = "llm"
    orden = 0
    claves_requeridas = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL")


class VideoReal(_RealStub):
    tipo = "video"
    orden = 0
    claves_requeridas = ("VIDEO_API_KEY", "VIDEO_BASE_URL")

    @property
    def proveedor(self) -> str:  # type: ignore[override]
        return get_config().settings.video_provider or "video"


class VozLocal(_RealStub):
    tipo = "voz"
    orden = 0
    # TTS_ENGINE siempre tiene valor por defecto: el adaptador existe.
    claves_requeridas = ()

    @property
    def proveedor(self) -> str:  # type: ignore[override]
        return get_config().settings.tts_engine or "voz-local"


class SubtitulosWhisper(_RealStub):
    tipo = "subtitulos"
    proveedor = "faster-whisper"
    orden = 0
    claves_requeridas = ()


class VisionReal(_RealStub):
    tipo = "vision"
    proveedor = "sensenova-vision"
    orden = 0
    claves_requeridas = ("SENSENOVA_API_KEY", "SENSENOVA_BASE_URL", "SENSENOVA_IMAGE_MODEL")


REALES_POR_TIPO: dict[str, list[type[AdaptadorBase]]] = {
    "texto": [LLMTexto],
    "imagen": [SenseNovaImagen],
    "video": [VideoReal],
    "voz": [VozLocal],
    "subtitulos": [SubtitulosWhisper],
    "vision": [VisionReal],
}
