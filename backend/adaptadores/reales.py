"""Adaptadores reales de proveedores (P02).

"Vacios si falta clave": si falta la configuracion devuelven `ok=False` con
un error legible. Nunca lanzan excepciones (P02, criterio de listo).

Las llamadas HTTP concretas a cada proveedor se integran al conectar la
cuenta (quedan como TODO de P02): aqui se garantiza el contrato y el manejo
de errores. Regla P00-12: no se inventan endpoints.
"""

from __future__ import annotations

from typing import Any
import base64
import json
import urllib.error
import urllib.request
import uuid
from datetime import datetime

from ..config import PROJECT_ROOT, get_config
from .base import AdaptadorBase, Resultado, fallo


def _campo(clave_env: str) -> str:
    return clave_env.lower()


def _limpio_cfg(valor: Any) -> str:
    """Limpia valores de .env: espacios, comillas y el '=' inicial tipico."""
    return str(valor or "").strip().strip('"\'').lstrip("=").strip().strip('"\'').strip()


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
    """Imagenes SenseNova (contrato OpenAI-compatible confirmado por el
    usuario el 2026-12-25): POST {SENSENOVA_BASE_URL}/images/generations con
    {model, prompt}; la respuesta trae data[0].b64_json o data[0].url.
    Guarda el archivo en storage/imagenes/ y devuelve su ruta. Las imagenes
    de referencia no se envian en esta version (solo texto a imagen)."""

    tipo = "imagen"
    proveedor = "sensenova"
    orden = 0
    claves_requeridas = ("SENSENOVA_API_KEY", "SENSENOVA_BASE_URL", "SENSENOVA_IMAGE_MODEL")

    def ejecutar(self, instrucciones: str = "", referencias: Any = None,
                 tamano: Any = None, **_: Any) -> Resultado:
        from .base import exito

        faltantes = self._faltantes()
        if faltantes:
            return fallo(
                self.proveedor,
                f"Falta configurar {', '.join(faltantes)} para el proveedor {self.proveedor}.",
            )
        cfg = get_config().settings
        base = _limpio_cfg(cfg.sensenova_base_url).rstrip("/")
        if base.endswith("/images/generations"):
            url = base
        elif base.endswith("/chat/completions"):
            # La misma base del proveedor de texto: cambiamos el final.
            url = base[: -len("/chat/completions")] + "/images/generations"
        else:
            url = f"{base}/images/generations"
        payload: dict[str, Any] = {
            "model": _limpio_cfg(cfg.sensenova_image_model),
            "prompt": instrucciones or "",
            "n": 1,
        }
        if tamano:
            try:
                payload["size"] = f"{int(tamano[0])}x{int(tamano[1])}"
            except Exception:
                pass
        peticion = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {_limpio_cfg(cfg.sensenova_api_key)}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(peticion, timeout=120) as respuesta:
                crudo = json.loads(respuesta.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            return fallo(self.proveedor, f"El proveedor de imagen respondio {exc.code}.")
        except Exception:
            return fallo(self.proveedor, "No pude conectar con el proveedor de imagen.")
        try:
            primero = (crudo.get("data") or [{}])[0]
        except Exception:
            primero = {}
        datos_img: bytes | None = None
        if primero.get("b64_json"):
            try:
                datos_img = base64.b64decode(str(primero["b64_json"]), validate=False)
            except Exception:
                datos_img = None
        elif primero.get("url"):
            try:
                with urllib.request.urlopen(str(primero["url"]), timeout=60) as descarga:
                    datos_img = descarga.read()
            except Exception:
                datos_img = None
        if not datos_img:
            return fallo(self.proveedor, "El proveedor de imagen no devolvio la imagen esperada.")
        carpeta = PROJECT_ROOT / "storage" / "imagenes"
        carpeta.mkdir(parents=True, exist_ok=True)
        nombre = f"sensenova_{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}.png"
        ruta = carpeta / nombre
        ruta.write_bytes(datos_img)
        return exito(self.proveedor, 0.0, ruta=str(ruta))


class LLMTexto(_RealStub):
    """Modelo de texto barato (contrato OpenAI-compatible confirmado por el
    usuario el 2026-12-25): POST {LLM_BASE_URL}/chat/completions con
    {model, messages}. Nunca lanza excepciones. El precio no esta verificado,
    por eso `costo` va en 0 y se reportan los tokens de la respuesta."""

    tipo = "texto"
    proveedor = "llm"
    orden = 0
    claves_requeridas = ("LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL")

    def ejecutar(self, instrucciones: str = "", contexto: Any = None,
                 idioma: str = "es", **_: Any) -> Resultado:
        from .base import exito

        faltantes = self._faltantes()
        if faltantes:
            return fallo(
                self.proveedor,
                f"Falta configurar {', '.join(faltantes)} para el proveedor {self.proveedor}.",
            )
        cfg = get_config().settings

        def _limpio(valor: Any) -> str:
            # Tolera el error tipico de .env con doble '=' o comillas.
            return str(valor or "").strip().strip('"\'').lstrip("=").strip().strip('"\'').strip()

        base = _limpio(cfg.llm_base_url).rstrip("/")
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        mensaje = instrucciones or ""
        if contexto:
            mensaje += "\n" + json.dumps(contexto, ensure_ascii=False, default=str)[:4000]
        payload = {
            "model": _limpio(cfg.llm_model),
            "messages": [{"role": "user", "content": mensaje}],
        }
        peticion = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {_limpio(cfg.llm_api_key)}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(peticion, timeout=60) as respuesta:
                crudo = json.loads(respuesta.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            return fallo(self.proveedor, f"El proveedor de texto respondio {exc.code}.")
        except Exception:
            return fallo(self.proveedor, "No pude conectar con el proveedor de texto.")
        try:
            contenido = crudo["choices"][0]["message"]["content"]
        except Exception:
            return fallo(self.proveedor, "El proveedor de texto no devolvio el texto esperado.")
        uso = crudo.get("usage") or {}
        try:
            tokens = int(uso.get("total_tokens") or 0)
        except (TypeError, ValueError):
            tokens = 0
        return exito(self.proveedor, 0.0, texto=str(contenido), tokens_usados=tokens)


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
