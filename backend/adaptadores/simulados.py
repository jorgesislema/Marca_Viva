"""Adaptadores simulados (obligatorios, P02).

Con `MODO_SIMULADO=true` devuelven material de ejemplo guardado en
`dataset/simulado/`. Si no existe, lo crean: imagenes PNG con la marca de
agua "SIMULADO", textos de relleno, un video corto (ffmpeg, si hay) y un
audio silencioso. El costo SIEMPRE es 0. Regla P00-5.
"""

from __future__ import annotations

import hashlib
import struct
import subprocess
import uuid
import wave
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT
from .base import AdaptadorBase, Resultado, exito

BASE = PROJECT_ROOT / "dataset" / "simulado"

PALETA = [
    (46, 64, 87),
    (52, 73, 94),
    (86, 101, 115),
    (93, 109, 126),
    (108, 122, 137),
]

_FUENTES_CANDIDATAS = (
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
)


def _dir() -> Path:
    BASE.mkdir(parents=True, exist_ok=True)
    return BASE


def _nuevo(ext: str) -> Path:
    return _dir() / f"simulado_{uuid.uuid4().hex[:10]}.{ext}"


def _fuente(tamano: int):
    from PIL import ImageFont

    for ruta in _FUENTES_CANDIDATAS:
        try:
            return ImageFont.truetype(ruta, tamano)
        except Exception:
            continue
    try:
        return ImageFont.load_default(size=tamano)
    except TypeError:
        from PIL import ImageFont as _IF

        return _IF.load_default()


def crear_imagen_simulada(tamano: tuple[int, int] = (1024, 1024)) -> Path:
    """Genera un PNG de relleno con la marca de agua SIMULADO."""
    from PIL import Image, ImageDraw

    ancho, alto = tamano
    semilla = hashlib.md5(f"{ancho}x{alto}".encode()).digest()
    color = PALETA[semilla[0] % len(PALETA)]

    img = Image.new("RGB", (ancho, alto), color)
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, ancho - 1, alto - 1], outline=(255, 255, 255), width=4)

    texto = "SIMULADO"
    fuente = _fuente(max(24, ancho // 8))
    bbox = d.textbbox((0, 0), texto, font=fuente)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text(
        ((ancho - tw) / 2 - bbox[0], (alto - th) / 2 - bbox[1]),
        texto,
        font=fuente,
        fill=(255, 255, 255),
    )

    ruta = _nuevo("png")
    img.save(ruta)
    return ruta


def crear_video_simulado(imagen_ruta: str, segundos: int = 1) -> Optional[Path]:
    """Video corto y valido desde una imagen (ffmpeg). None si no se pudo."""
    fuente = imagen_ruta or str(crear_imagen_simulada())
    salida = _nuevo("mp4")
    cmd = [
        "ffmpeg", "-y", "-loop", "1", "-i", fuente,
        "-t", str(max(1, int(segundos))),
        "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-crf", "23",
        str(salida),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=90, check=True)
        return salida
    except Exception:
        return None


def crear_voz_simulada(segundos: int = 1) -> Path:
    """WAV silencioso valido (16 kHz, mono, 16 bits)."""
    ruta = _nuevo("wav")
    rate = 16000
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(struct.pack("<h", 0) * rate * max(1, int(segundos)))
    return ruta


def _tamano_de(valor: Any) -> tuple[int, int]:
    if isinstance(valor, (tuple, list)) and len(valor) == 2:
        return int(valor[0]), int(valor[1])
    if isinstance(valor, str) and "x" in valor:
        a, b = valor.split("x", 1)
        return int(a), int(b)
    return (1024, 1024)


class SimuladoTexto(AdaptadorBase):
    tipo = "texto"
    proveedor = "simulado"
    orden = 0

    def ejecutar(self, instrucciones: str = "", contexto: Any = None,
                 idioma: str = "es", **_: Any) -> Resultado:
        base = instrucciones or "Idea de publicacion para la marca."
        texto = f"[SIMULADO] {base}"
        ruta = _nuevo("txt")
        ruta.write_text(texto, encoding="utf-8")
        return exito(self.proveedor, 0.0, texto=texto, tokens_usados=0, ruta=str(ruta))


class SimuladoImagen(AdaptadorBase):
    tipo = "imagen"
    proveedor = "simulado"
    orden = 0

    def ejecutar(self, instrucciones: str = "", referencias: Any = None,
                 tamano: Any = None, **_: Any) -> Resultado:
        ruta = crear_imagen_simulada(_tamano_de(tamano))
        return exito(self.proveedor, 0.0, ruta=str(ruta), referencias_usadas=len(referencias or []))


class SimuladoVideo(AdaptadorBase):
    tipo = "video"
    proveedor = "simulado"
    orden = 0

    def ejecutar(self, imagen: str = "", instrucciones: str = "",
                 segundos: int = 1, **_: Any) -> Resultado:
        ruta = crear_video_simulado(imagen, segundos)
        if ruta is None:
            # No hay ffmpeg: el material simulado igual responde, apuntando a
            # una imagen (P02 no valida el contenedor de video).
            ruta = Path(imagen) if imagen else crear_imagen_simulada()
            return exito(self.proveedor, 0.0, ruta=str(ruta), simulado=True, sin_contenedor=True)
        return exito(self.proveedor, 0.0, ruta=str(ruta), simulado=True)


class SimuladoVoz(AdaptadorBase):
    tipo = "voz"
    proveedor = "simulado"
    orden = 0

    def ejecutar(self, guion: str = "", voz: str = "", **_: Any) -> Resultado:
        ruta = crear_voz_simulada()
        return exito(self.proveedor, 0.0, ruta=str(ruta), voz=voz or "simulada")


class SimuladoSubtitulos(AdaptadorBase):
    tipo = "subtitulos"
    proveedor = "simulado"
    orden = 0

    def ejecutar(self, audio: str = "", **_: Any) -> Resultado:
        subtitulos = [
            {"inicio": 0.0, "fin": 2.0, "texto": "[SIMULADO] Texto de ejemplo."},
            {"inicio": 2.0, "fin": 4.0, "texto": "[SIMULADO] Segunda linea."},
        ]
        return exito(self.proveedor, 0.0, subtitulos=subtitulos)


class SimuladoVision(AdaptadorBase):
    tipo = "vision"
    proveedor = "simulado"
    orden = 0

    def ejecutar(self, imagen: str = "", ficha: Any = None, imagen_anterior: str = "", **_: Any) -> Resultado:
        rasgos = {}
        if ficha is not None and hasattr(ficha, "rasgos_invariables") and ficha.rasgos_invariables:
            rasgos = {k: 0.9 for k in ficha.rasgos_invariables.keys()}
        if not rasgos:
            rasgos = {"expresion": 0.9, "paleta": 0.85, "estilo": 0.88}
        motivo = "Simulado: el personaje se mantiene consistente con el ancla."
        datos: dict[str, Any] = {"puntajes": rasgos, "motivo": motivo}
        # P17 Tarea 2: continuidad contra la toma anterior (posicion, pose,
        # objetos, ropa). En simulado se considera que sigue (0.9).
        if imagen_anterior:
            datos["continuidad"] = 0.9
            datos["continuidad_detalle"] = {
                "posicion": 0.9, "pose": 0.9, "objetos": 0.9, "ropa": 0.9,
            }
        return exito(self.proveedor, 0.0, **datos)


SIMULADOS_POR_TIPO: dict[str, type[AdaptadorBase]] = {
    "texto": SimuladoTexto,
    "imagen": SimuladoImagen,
    "video": SimuladoVideo,
    "voz": SimuladoVoz,
    "subtitulos": SimuladoSubtitulos,
    "vision": SimuladoVision,
}
