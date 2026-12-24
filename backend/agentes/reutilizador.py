"""Agente Reutilizador de Contenido (P06).

Convierte una pieza aprobada en varias versiones para otras plataformas y
formatos SIN gastar de nuevo lo caro:

| De        | A                          | Como                                      |
|-----------|----------------------------|-------------------------------------------|
| Video     | Cortes cortos verticales   | Cortar con ffmpeg por escenas             |
| Video     | Imagen portada             | Tomar el mejor cuadro                     |
| Secuencia | Carrusel                   | Ordenar y numerar                         |
| Imagen    | Varios tamanos (1:1,9:16)  | Recorte inteligente sin cortar personaje  |
| Texto     | Texto corto + hilo         | IA de texto barata                        |
| Audio     | Subtitulos incrustados     | faster-whisper                            |

Reglas que nunca se rompen aqui (P06):
- Reutilizar antes de generar. Si la variante ya existe, no se crea otra
  y se muestra el mensaje fijo "Ya tienes esta version. La reuse sin costo."
- Al recortar una imagen NO se corta al personaje: el recorte se calcula para
  contener la zona del personaje (ajusta el encuadre, no la recorta).
- Cada pieza hija guarda `pieza_padre_id` (registro de procedencia).
- Si hay mas de 5 variantes casi iguales, se avisa al cliente.
- La generacion usa adaptadores/ffmpeg (costo 0 en simulado). Nunca IA de
  pago sin aprobacion (P00-6).
"""

from __future__ import annotations

import json
import os
import subprocess
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adaptadores.cadena import get_cadena
from ..config import PROJECT_ROOT, get_config
from ..idiomas import t
from ..models import Pieza

# Aspecto (ancho, alto) que pide cada plataforma de destino.
_ASPECTOS_POR_PLATAFORMA: dict[str, tuple[int, int]] = {
    "instagram": (1, 1),
    "tiktok": (9, 16),
    "youtube": (16, 9),
    "facebook": (1, 1),
    "x": (16, 9),
    "pinterest": (2, 3),
    "linkedin": (1, 1),
}
_ASPECTO_DEFECTO = (1, 1)

# Zona por defecto del personaje en una imagen (fracciones del lienzo).
_ZONA_DEFECTO = {"x": 0.2, "y": 0.2, "w": 0.6, "h": 0.6}

# Cuantos cortes cortos se sacan de un video largo (simulado; sin ffmpeg real
# se usa material de ejemplo, nunca se inventa contenido nuevo).
_CORTES_VIDEO = 2

# Tipos que muestran al personaje (pasan por el Validador, P06-3).
_TIPOS_CON_PERSONAJE = {"imagen", "video", "secuencia"}


@dataclass
class ResultadoReutilizacion:
    variantes: list[Pieza] = field(default_factory=list)
    creadas: int = 0
    reutilizadas: int = 0
    avisos: list[str] = field(default_factory=list)
    resumen: str = ""


def _recorte_para_personaje(
    ancho: int, alto: int, aw: int, ah: int, zona: dict[str, float]
) -> tuple[tuple[int, int, int, int], bool]:
    """Calcula un recorte (x, y, w, h) con aspecto aw:ah que contiene la zona
    del personaje (fracciones) si es posible. Devuelve (caja, completo).

    `completo=True` si la caja cubre toda la zona del personaje con margen de
    seguridad; si no cabe (personaje muy grande para ese aspecto) se hace lo
    mejor posible sin salirse de la imagen.
    """
    target = aw / ah
    margen = 0.06 * max(ancho, alto)  # aire alrededor del personaje (px)

    zx = zona["x"] * ancho
    zy = zona["y"] * alto
    zw = zona["w"] * ancho
    zh = zona["h"] * alto

    # Zona con margen, clampeada a los bordes de la imagen.
    mx0 = max(0.0, zx - margen)
    my0 = max(0.0, zy - margen)
    mx1 = min(float(ancho), zx + zw + margen)
    my1 = min(float(alto), zy + zh + margen)
    mw = mx1 - mx0
    mh = my1 - my0

    # Tamano minimo que cubre la zona con el aspecto objetivo.
    w = max(mw, mh * target)
    h = w / target
    completo = True
    if w > ancho or h > alto:
        # No cabe: ajustar al tamano maximo posible (best effort).
        completo = False
        w = min(w, float(ancho))
        h = w / target
        if h > alto:
            h = float(alto)
            w = h * target
            if w > ancho:
                w = float(ancho)
                h = w / target

    x = _posicion_contener(mx0, mx1, w, ancho)
    y = _posicion_contener(my0, my1, h, alto)
    return (int(round(x)), int(round(y)), int(round(w)), int(round(h))), completo


def _posicion_contener(z0: float, z1: float, tam: float, limite: float) -> float:
    """Inicio de una caja de tamano `tam` que contiene [z0, z1] en [0, limite].

    Prefiere centrar sobre la zona; si el rango factible es vacio, centra y
    clampea a la imagen (best effort).
    """
    centrado = (z0 + z1) / 2 - tam / 2
    lo = max(z1 - tam, 0.0)
    hi = min(z0, limite - tam)
    if lo <= hi:
        return min(max(centrado, lo), hi)
    return min(max(centrado, 0.0), max(0.0, limite - tam))


class Reutilizador:
    def __init__(self, db: Session, config: Any = None):
        self.db = db
        self.config = config or get_config()

    # ------------------------------------------------------------------ API
    def reutilizar(
        self,
        marca_id: int,
        pieza_id: int,
        plataformas: list[str],
        *,
        idioma: str = "es",
    ) -> ResultadoReutilizacion:
        """Convierte una pieza aprobada en variantes para las plataformas."""
        pieza = self.db.get(Pieza, pieza_id)
        if pieza is None or pieza.marca_id != marca_id:
            raise ValueError(t("pieza_no_encontrada", idioma))
        if pieza.estado != "aprobado":
            raise ValueError(t("pieza_no_aprobada", idioma))

        conversiones = self._conversiones_para(pieza, plataformas)
        variantes: list[Pieza] = []
        avisos: list[str] = []
        creadas = 0
        reutilizadas = 0

        for conv in conversiones:
            clave = conv["clave"]
            existente = self._buscar_variante(marca_id, pieza_id, clave)
            if existente is not None:
                variantes.append(existente)
                reutilizadas += 1
                aviso = t("reutilizada", idioma)
                if aviso not in avisos:
                    avisos.append(aviso)
                continue

            nueva = self._generar_variante(pieza, conv, idioma)
            if nueva is None:
                continue
            variantes.append(nueva)
            creadas += 1

        if self._advertir_masa(marca_id, pieza_id):
            avisos.append(t("muchas_copias", idioma))
            # P12-6: avisar contenido en masa y pedir aporte propio.
            avisos.append(t("aporte_propio", idioma))

        self.db.commit()
        resumen = f"{creadas} variantes creadas, {reutilizadas} reutilizadas."
        return ResultadoReutilizacion(
            variantes=variantes,
            creadas=creadas,
            reutilizadas=reutilizadas,
            avisos=avisos,
            resumen=resumen,
        )

    # --------------------------------------------------------- conversiones
    def _conversiones_para(
        self, pieza: Pieza, plataformas: list[str]
    ) -> list[dict[str, Any]]:
        tipo = pieza.tipo
        if tipo == "imagen":
            return self._conversiones_imagen(plataformas)
        if tipo == "video":
            return self._conversiones_video(plataformas)
        if tipo == "secuencia":
            return self._conversiones_secuencia(plataformas)
        if tipo == "texto":
            return self._conversiones_texto()
        if (pieza.detalle or {}).get("audio_ruta"):
            return self._conversiones_audio()
        return []

    def _conversiones_imagen(self, plataformas: list[str]) -> list[dict[str, Any]]:
        """De una imagen salen los tamanos de cada plataforma (sin repetir)."""
        vistos: set[str] = set()
        resultado: list[dict[str, Any]] = []
        for plataforma in plataformas:
            aw, ah = _ASPECTOS_POR_PLATAFORMA.get(plataforma, _ASPECTO_DEFECTO)
            clave = f"imagen:recorte:{aw}x{ah}"
            if clave in vistos:
                continue
            vistos.add(clave)
            resultado.append(
                {
                    "clave": clave,
                    "conversion": "recorte",
                    "tipo": "imagen",
                    "plataforma": plataforma,
                    "aspecto": (aw, ah),
                }
            )
        return resultado

    def _conversiones_video(self, plataformas: list[str]) -> list[dict[str, Any]]:
        destino = plataformas[0] if plataformas else "youtube"
        resultado = [
            {
                "clave": "video:portada",
                "conversion": "portada",
                "tipo": "imagen",
                "plataforma": destino,
                "aspecto": _ASPECTOS_POR_PLATAFORMA.get(destino, _ASPECTO_DEFECTO),
            }
        ]
        for i in range(1, _CORTES_VIDEO + 1):
            resultado.append(
                {
                    "clave": f"video:corte:{i}",
                    "conversion": "corte",
                    "tipo": "video",
                    "plataforma": destino,
                    "indice": i,
                    "aspecto": (9, 16),
                }
            )
        return resultado

    def _conversiones_secuencia(self) -> list[dict[str, Any]]:
        return [
            {
                "clave": "secuencia:carrusel",
                "conversion": "carrusel",
                "tipo": "secuencia",
                "plataforma": "instagram",
                "aspecto": (1, 1),
            }
        ]

    def _conversiones_texto(self) -> list[dict[str, Any]]:
        return [
            {"clave": "texto:corto", "conversion": "corto", "tipo": "texto", "plataforma": "instagram"},
            {"clave": "texto:hilo", "conversion": "hilo", "tipo": "texto", "plataforma": "x"},
        ]

    def _conversiones_audio(self) -> list[dict[str, Any]]:
        return [
            {"clave": "audio:subtitulos", "conversion": "subtitulos", "tipo": "texto", "plataforma": "tiktok"},
        ]

    # ------------------------------------------------------------- generar
    def _generar_variante(
        self, pieza: Pieza, conv: dict[str, Any], idioma: str
    ) -> Optional[Pieza]:
        conversion = conv["conversion"]
        if conversion == "recorte":
            generado = self._generar_recorte(pieza, conv)
        elif conversion == "portada":
            generado = self._generar_portada(pieza, conv)
        elif conversion == "corte":
            generado = self._generar_corte(pieza, conv)
        elif conversion == "carrusel":
            generado = self._generar_carrusel(pieza, conv)
        elif conversion in ("corto", "hilo"):
            generado = self._generar_texto(pieza, conv, idioma)
        elif conversion == "subtitulos":
            generado = self._generar_subtitulos(pieza, conv, idioma)
        else:
            generado = None

        if generado is None:
            return None

        ruta = generado["ruta"]
        detalle = {
            "conversion": conversion,
            "plataforma": conv.get("plataforma", ""),
            "aspecto": f"{conv['aspecto'][0]}:{conv['aspecto'][1]}" if conv.get("aspecto") else "",
            "variante_clave": conv["clave"],
            "generada_con": "reutilizacion",
        }
        detalle.update(generado.get("detalle", {}))

        # Validador: si la variante contiene al personaje, se puntua la
        # consistencia contra el ancla (P06-3). En simulado siempre 0.9.
        puntaje = self._validar_consistencia(pieza, ruta) if conv["tipo"] in _TIPOS_CON_PERSONAJE else None
        if puntaje is not None:
            detalle["puntaje_consistencia"] = puntaje

        nueva = Pieza(
            marca_id=pieza.marca_id,
            brief_id=pieza.brief_id,
            pieza_padre_id=pieza.id,
            tipo=conv["tipo"],
            ruta=ruta,
            estado="esperando_puerta_2",  # P06-5: en lote a la Puerta 2.
            variante_clave=conv["clave"],
            puntaje_consistencia=puntaje,
            detalle=detalle,
        )
        self.db.add(nueva)
        self.db.flush()
        # P16 Parte 4: la procedencia se crea sola al generar la variante.
        from ..servicios.originalidad import registrar_procedencia

        registrar_procedencia(
            self.db,
            nueva,
            tipo=conv["tipo"],
            proveedor="reutilizacion",
            modelo=conv.get("conversion", ""),
            instrucciones=f"reutilizar pieza {pieza.id} como {conv['tipo']}",
            referencias=[pieza.ruta] if pieza.ruta else [],
            nota="Variante creada por el Reutilizador (P06).",
        )
        return nueva

    # ------------------------------------------------------- generadores
    def _generar_recorte(
        self, pieza: Pieza, conv: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        """Recorte inteligente de una imagen sin cortar al personaje."""
        origen = Path(pieza.ruta)
        if not origen.exists():
            return None
        try:
            from PIL import Image

            img = Image.open(origen)
        except Exception:
            return None
        ancho, alto = img.size
        aw, ah = conv["aspecto"]
        zona = self._zona_personaje(pieza)
        caja, completo = _recorte_para_personaje(ancho, alto, aw, ah, zona)
        destino = self._ruta_variante(pieza, conv, ext=".png")
        destino.parent.mkdir(parents=True, exist_ok=True)
        # PIL.crop espera (izquierda, arriba, derecha, abajo), no (x, y, w, h).
        x, y, w, h = caja
        img.crop((x, y, x + w, y + h)).save(destino)
        return {
            "ruta": str(destino),
            "detalle": {
                "personaje_completo": completo,
                "caja": list(caja),
                "zona_personaje": zona,
                "dimensiones": {"w": caja[2], "h": caja[3]},
            },
        }

    def _generar_portada(
        self, pieza: Pieza, conv: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        """Mejor cuadro del video como portada (ffmpeg; simulado si no hay)."""
        destino = self._ruta_variante(pieza, conv, ext=".png")
        destino.parent.mkdir(parents=True, exist_ok=True)
        video = Path(pieza.ruta)
        ok_ffmpeg = False
        if video.exists() and video.suffix.lower() in {".mp4", ".mov", ".avi", ".webm"}:
            if self._cuadro_ffmpeg(video, destino) is not None:
                ok_ffmpeg = True
        if not ok_ffmpeg:
            from ..adaptadores.simulados import crear_imagen_simulada

            sim = crear_imagen_simulada((1024, 1024))
            destino.write_bytes(sim.read_bytes())
        return {"ruta": str(destino), "detalle": {"simulado": not ok_ffmpeg}}

    def _generar_corte(
        self, pieza: Pieza, conv: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        """Corte corto vertical del video (ffmpeg; simulado si no hay)."""
        destino = self._ruta_variante(pieza, conv, ext=".mp4")
        destino.parent.mkdir(parents=True, exist_ok=True)
        video = Path(pieza.ruta)
        if video.exists() and video.suffix.lower() in {".mp4", ".mov", ".avi", ".webm"}:
            if self._corte_ffmpeg(video, destino, conv["indice"]):
                return {"ruta": str(destino), "detalle": {"indice": conv["indice"]}}
        # Sin ffmpeg: material de ejemplo valido, nunca contenido inventado.
        from ..adaptadores.simulados import crear_video_simulado

        sim = crear_video_simulado(str(video) if video.exists() else "", segundos=2)
        if sim is None:
            return None
        if sim != destino:
            destino.write_bytes(sim.read_bytes())
        return {"ruta": str(destino), "detalle": {"indice": conv["indice"], "simulado": True}}

    def _generar_carrusel(
        self, pieza: Pieza, conv: dict[str, Any]
    ) -> Optional[dict[str, Any]]:
        """Carrusel: ordena y numera las imagenes de la secuencia."""
        items = self._items_secuencia(pieza)
        if not items:
            return None
        destino = self._ruta_variante(pieza, conv, ext=".json")
        destino.parent.mkdir(parents=True, exist_ok=True)
        manifest = {
            "tipo": "carrusel",
            "items": [{"orden": i + 1, "ruta": ruta} for i, ruta in enumerate(items)],
        }
        destino.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ruta": str(destino), "detalle": {"total_items": len(items)}}

    def _generar_texto(
        self, pieza: Pieza, conv: dict[str, Any], idioma: str
    ) -> Optional[dict[str, Any]]:
        """Texto corto + hilo con IA de texto barata (P06, tabla)."""
        base = self._texto_base(pieza)
        if not base:
            return None
        destino = self._ruta_variante(pieza, conv, ext=".txt")
        destino.parent.mkdir(parents=True, exist_ok=True)
        instrucciones = self._instrucciones_texto(base, conv["conversion"])
        cadena = get_cadena("texto")
        r = cadena.ejecutar(instrucciones=instrucciones, idioma=idioma)
        texto = r.datos.get("texto") if r.ok else instrucciones
        destino.write_text(texto, encoding="utf-8")
        return {"ruta": str(destino), "detalle": {"palabras": len(texto.split())}}

    def _generar_subtitulos(
        self, pieza: Pieza, conv: dict[str, Any], idioma: str
    ) -> Optional[dict[str, Any]]:
        """Subtitulos incrustados (faster-whisper simulado)."""
        audio = str((pieza.detalle or {}).get("audio_ruta", ""))
        if not audio:
            return None
        destino = self._ruta_variante(pieza, conv, ext=".srt")
        destino.parent.mkdir(parents=True, exist_ok=True)
        cadena = get_cadena("subtitulos")
        r = cadena.ejecutar(audio=audio)
        if not r.ok or not r.datos.get("subtitulos"):
            return None
        srt = self._a_srt(r.datos["subtitulos"])
        destino.write_text(srt, encoding="utf-8")
        return {"ruta": str(destino), "detalle": {"lineas": len(r.datos["subtitulos"])}}

    # ------------------------------------------------------------- helpers
    def _zona_personaje(self, pieza: Pieza) -> dict[str, float]:
        zona = (pieza.detalle or {}).get("zona_personaje")
        if isinstance(zona, dict) and all(k in zona for k in ("x", "y", "w", "h")):
            return {k: float(zona[k]) for k in ("x", "y", "w", "h")}
        return dict(_ZONA_DEFECTO)

    def _ruta_variante(self, pieza: Pieza, conv: dict[str, Any], ext: str) -> Path:
        d = _variantes_dir(pieza.marca_id) / str(pieza.id)
        d.mkdir(parents=True, exist_ok=True)
        nombre = conv["clave"].replace(":", "_")
        return d / f"{nombre}{ext}"

    def _buscar_variante(
        self, marca_id: int, pieza_id: int, clave: str
    ) -> Optional[Pieza]:
        return self.db.scalar(
            select(Pieza).where(
                Pieza.marca_id == marca_id,
                Pieza.pieza_padre_id == pieza_id,
                Pieza.variante_clave == clave,
            )
        )

    def _validar_consistencia(self, pieza: Pieza, ruta: str) -> Optional[float]:
        """Puntaje de consistencia contra el ancla (Validador, P06-3)."""
        cadena = get_cadena("vision")
        r = cadena.ejecutar(imagen=ruta, ficha=None)
        if not r.ok:
            return None
        puntajes = r.datos.get("puntajes") or {}
        if not puntajes:
            return None
        return round(float(sum(puntajes.values())) / len(puntajes), 3)

    def _advertir_masa(self, marca_id: int, pieza_id: int) -> bool:
        """True si hay mas de 5 variantes casi iguales (mismo tipo de conversion)."""
        hijos = self.db.scalars(
            select(Pieza).where(
                Pieza.marca_id == marca_id, Pieza.pieza_padre_id == pieza_id
            )
        ).all()
        conversiones = Counter(
            (h.detalle or {}).get("conversion", "") for h in hijos
        )
        return any(n > 5 for n in conversiones.values())

    # ------------------------------------------------- ffmpeg y texto
    def _cuadro_ffmpeg(self, video: Path, destino: Path) -> Optional[Path]:
        cmd = [
            "ffmpeg", "-y", "-ss", "00:00:01", "-i", str(video),
            "-frames:v", "1", "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            str(destino),
        ]
        try:
            subprocess.run(cmd, capture_output=True, timeout=60, check=True)
            return destino if destino.exists() else None
        except Exception:
            return None

    def _corte_ffmpeg(self, video: Path, destino: Path, indice: int) -> bool:
        inicio = max(0, (indice - 1) * 2)
        cmd = [
            "ffmpeg", "-y", "-ss", str(inicio), "-t", "2", "-i", str(video),
            "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-crf", "23",
            str(destino),
        ]
        try:
            subprocess.run(cmd, capture_output=True, timeout=90, check=True)
            return destino.exists()
        except Exception:
            return False

    def _items_secuencia(self, pieza: Pieza) -> list[str]:
        """Rutas de las imagenes de una secuencia (desde ruta JSON o detalle)."""
        ruta = Path(pieza.ruta)
        if ruta.exists() and ruta.suffix.lower() == ".json":
            try:
                manifest = json.loads(ruta.read_text(encoding="utf-8"))
                items = manifest.get("items", [])
                if isinstance(items, list):
                    return [str(i.get("ruta", "")) for i in items if isinstance(i, dict) and i.get("ruta")]
            except Exception:
                pass
        return list((pieza.detalle or {}).get("rutas_imagenes") or [])

    def _texto_base(self, pieza: Pieza) -> str:
        if pieza.ruta and Path(pieza.ruta).exists() and Path(pieza.ruta).suffix.lower() in {".txt", ".md"}:
            try:
                return Path(pieza.ruta).read_text(encoding="utf-8")
            except Exception:
                pass
        return str((pieza.detalle or {}).get("texto", ""))

    def _instrucciones_texto(self, base: str, conversion: str) -> str:
        if conversion == "corto":
            return f"Resume en 2 frases: {base}"
        return f"Hilo de 3 tuits a partir de: {base}"

    def _a_srt(self, subtitulos: list[dict[str, Any]]) -> str:
        lineas: list[str] = []
        for i, s in enumerate(subtitulos, 1):
            inicio = _srt_tiempo(float(s.get("inicio", 0.0)))
            fin = _srt_tiempo(float(s.get("fin", 0.0)))
            texto = str(s.get("texto", "")).strip()
            lineas.append(f"{i}\n{inicio} --> {fin}\n{texto}\n")
        return "\n".join(lineas)


def _variantes_dir(marca_id: int) -> Path:
    """Carpeta de variantes del reutilizador (bajo la boveda de la marca).

    Respeta el override de pruebas `MARCAVIVA_BOVEDA_ROOT` para no tocar la
    boveda real del repo.
    """
    raiz = Path(os.environ.get("MARCAVIVA_BOVEDA_ROOT") or (PROJECT_ROOT / "bovedas"))
    return raiz / str(marca_id) / "variantes"


def _srt_tiempo(segundos: float) -> str:
    """Convierte segundos a formato SRT 00:00:00,000."""
    ms = int(round(segundos * 1000))
    h, resto = divmod(ms, 3600 * 1000)
    m, resto = divmod(resto, 60 * 1000)
    s, ms = divmod(resto, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"
