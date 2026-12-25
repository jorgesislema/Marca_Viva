"""Produccion: secuencia, validador y video barato (P08).

Convierte un brief aprobado en una pieza con el personaje identico en cada
toma, gastando lo minimo:

1. Divide el guion en 4-10 tomas (escena, accion, encuadre). NUNCA redescibe
   al personaje: solo referencia el ancla y las vistas canonicas.
2. Genera un keyframe por toma con la IA de imagen (ancla + vista canonica
   como referencias, maximo 4).
3. El Validador puntua cada keyframe contra la Ficha del Personaje POR RASGO
   (0 a 1, no uno solo). Contexto limpio: solo ficha + imagen actual.
4. Si un rasgo baja del umbral (0.75 por defecto): regenera con correccion,
   hasta `MAX_REINTENTOS`. Luego escala al humano con el diagnostico.
5. Secuencia completa -> Puerta 2 (tira de miniaturas, aprobar o pedir cambio).
6. Animacion gratis por defecto (zoom/paneo con ffmpeg + voz + subtitulos):
   video SIN gastar creditos.
7. Animacion con IA de video: solo si el cliente la pide por toma y aprueba el
   gasto. Maximo `VIDEO_CREDITOS_MAX`. Primero una toma corta de prueba.
8. Ensambla segun el Perfil de Entrega -> Puerta 3.

Reglas: un video nunca nace de texto (nace de keyframes); si la IA de video
falla o cambia al personaje no se reintenta mas de una vez y se vuelve a la
animacion gratis para esa toma; se guardan prompts, referencias y puntajes.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adaptadores.cadena import get_cadena
from ..config import PROJECT_ROOT, get_config
from ..gobernador import Gobernador
from ..idiomas import t
from ..models import Brief, FichaSonora, Marca, PerfilEntrega, Personaje, Pieza, Proyecto, Toma
from ..servicios.boveda import archivo_ancla
from ..servicios.pasos import ejecutar_paso

# Encuadres que rotan entre tomas (nunca describen al personaje).
_ENCUADRES = ("primer plano", "plano medio", "plano general")

# Resolucion por formato del Perfil de Entrega (ensamblado).
# Borrador SIEMPRE en 720p (rapido en CPU); el export final en 1080p solo
# cuando el cliente aprueba la pieza en la Puerta 3 (P08 criterio CPU).
_FORMATO_RESOLUCION_BORRADOR = {
    "9:16": (720, 1280),
    "16:9": (1280, 720),
    "1:1": (720, 720),
    "4:5": (720, 900),
}
_FORMATO_RESOLUCION_FINAL = {
    "9:16": (1080, 1920),
    "16:9": (1920, 1080),
    "1:1": (1080, 1080),
    "4:5": (1080, 1350),
}
_RESOLUCION_DEFECTO = (1280, 720)


@dataclass
class ResultadoProduccion:
    secuencia: Optional[Pieza] = None
    tomas: list[Toma] = field(default_factory=list)
    escaladas: list[Toma] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    resumen: str = ""
    credito_estimado: float = 0.0


class Produccion:
    def __init__(self, db: Session, config: Any = None):
        self.db = db
        self.config = config or get_config()

    # ------------------------------------------------------------------ API
    def producir(
        self,
        marca_id: int,
        brief_id: int,
        *,
        umbral: float | None = None,
        plataforma: str = "",
        idioma: str = "es",
    ) -> ResultadoProduccion:
        """Convierte un brief aprobado en una secuencia de keyframes (P08)."""
        # UMBRAL_CONSISTENCIA calibrado en docs_internas/calibracion_validador.md.
        if umbral is None:
            umbral = self.config.settings.umbral_consistencia
        brief = self.db.get(Brief, brief_id)
        if brief is None or brief.marca_id != marca_id:
            raise ValueError("Brief no encontrado para esta marca.")
        if brief.estado != "aprobado":
            raise ValueError("El brief debe estar aprobado en Puerta 1.")

        personaje = self.db.query(Personaje).filter_by(marca_id=marca_id).first()
        ancla = str(archivo_ancla(marca_id) or "")
        vista = self._vista_canonica(personaje)

        # Guion -> 4 a 10 tomas.
        tomas_spec = self._dividir_guion(brief.guion)
        max_intentos = self.config.settings.max_reintentos

        # Secuencia como pieza (tipo "secuencia") primero, para poder colgar
        # las tomas de ella (P08: cada toma pertenece a la secuencia).
        secuencia = Pieza(
            marca_id=marca_id,
            brief_id=brief.id,
            tipo="secuencia",
            estado="esperando_puerta_2",
            detalle={
                "total_tomas": len(tomas_spec),
                "escaladas": 0,
                "umbral": umbral,
                "plataforma": plataforma,
                "origen_brief": brief.id,
            },
        )
        self.db.add(secuencia)
        self.db.flush()

        tomas: list[Toma] = []
        escaladas: list[Toma] = []
        avisos: list[str] = []
        toma_anterior: Optional[Toma] = None
        for i, spec in enumerate(tomas_spec, 1):
            toma, aviso = self._generar_toma(
                marca_id, secuencia.id, brief, personaje, ancla, vista,
                i, spec["escena"], spec["accion"], spec["encuadre"],
                spec["texto"], spec["duracion"], umbral, max_intentos, idioma,
                toma_anterior,
            )
            tomas.append(toma)
            if aviso:
                avisos.append(aviso)
            if toma.estado == "escalada":
                escaladas.append(toma)
            toma_anterior = toma

        secuencia.detalle = dict(secuencia.detalle or {})
        secuencia.detalle["escaladas"] = len(escaladas)

        # Manifest de la secuencia (orden de keyframes) para Puerta 2.
        manifest = {
            "tipo": "secuencia",
            "items": [
                {"orden": to.numero, "ruta": to.keyframe_ruta}
                for to in tomas if to.keyframe_ruta
            ],
        }
        ruta_manifest = _produccion_dir(marca_id) / f"secuencia_{secuencia.id}.json"
        ruta_manifest.parent.mkdir(parents=True, exist_ok=True)
        ruta_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        secuencia.ruta = str(ruta_manifest)

        self.db.commit()

        if escaladas:
            resumen = t("no_mantener_personaje", idioma)
        else:
            resumen = t("secuencia_lista", idioma)

        # P16 Parte 4: la procedencia se crea sola al generar la pieza.
        from ..servicios.originalidad import registrar_procedencia

        registrar_procedencia(
            self.db,
            secuencia,
            tipo="secuencia",
            proveedor="simulado" if self.config.modo_simulado else "real",
            modelo=getattr(self.config.settings, "sensenova_image_model", ""),
            instrucciones=f"brief {brief.id}: {(brief.guion or '')[:200]}",
            referencias=[r for r in (ancla, vista) if r],
            nota="Secuencia generada por Produccion (P08).",
        )
        return ResultadoProduccion(
            secuencia=secuencia,
            tomas=tomas,
            escaladas=escaladas,
            avisos=avisos,
            resumen=resumen,
        )

    # ---------------------------------------------------------- tomas
    def _dividir_guion(self, guion: str) -> list[dict[str, Any]]:
        """Guion -> 4 a 10 tomas (escena, accion, encuadre, texto s-s, duracion).

        Regla P08: UNA accion por toma. Si el guion tiene varias "Accion:",
        cada una es una toma (las acciones extra no se juntan). La escena de
        cada toma es la "Escena:" mas cercana que la precede; si no hay, queda
        `[COMPLETAR: escena]`. El guion segundo a segundo se arma con la accion
        y la duracion (nunca mas de VIDEO_SEGUNDOS_MAX_TOMA). Sin inventar.
        """
        texto = (guion or "").strip()
        seg_max = self.config.settings.video_segundos_max_toma
        duracion = float(min(3.0, seg_max or 3))
        if not texto:
            return [self._toma_spec(
                "Escena: [COMPLETAR: escena]", "La toma se presenta con movimiento suave.",
                "plano general", duracion,
            )]

        acciones_m = list(re.finditer(r"(?i)Accion\s*:\s*([^.\n]*?)(?:\.|\n|$)", texto))
        escenas_m = list(re.finditer(r"(?i)Escena\s*\w*\s*:\s*([^.\n]*?)(?:\.|\n|$)", texto))
        acciones = [m.group(1).strip() for m in acciones_m if m.group(1).strip()]
        escenas = [(m.start(), m.group(1).strip()) for m in escenas_m if m.group(1).strip()]

        if not acciones:
            # Sin "Accion:" explicita: dividir por oraciones (comportamiento previo).
            partes = [p.strip() for p in re.split(r"[.\n]", texto) if p.strip()]
            if len(partes) < 4:
                partes = [p.strip() for p in re.split(r"[.,;]", texto) if p.strip()]
            if len(partes) < 4:
                palabras = re.findall(r"\S+", texto)
                partes = [" ".join(palabras[i:i + 8]) for i in range(0, len(palabras), 8)]
            partes = [p for p in partes if p][:10]
            if not partes:
                partes = ["Escena: [COMPLETAR: escena]"]
            tomas: list[dict[str, Any]] = []
            for parte in partes:
                encuadre = _ENCUADRES[len(tomas) % len(_ENCUADRES)]
                accion = f"La toma {len(tomas) + 1} se presenta con movimiento de camara suave."
                tomas.append(self._toma_spec(parte, accion, encuadre, duracion))
            return tomas[:10]

        # Una accion por toma: cada "Accion:" es una toma. La escena de cada
        # accion es la "Escena:" mas cercana que la precede en el texto.
        tomas = []
        for idx, m in enumerate(acciones_m):
            accion = m.group(1).strip()
            if not accion:
                continue
            escena = "Escena: [COMPLETAR: escena]"
            for pos, texto_escena in escenas:
                if pos < m.start():
                    escena = texto_escena
                else:
                    break
            encuadre = _ENCUADRES[len(tomas) % len(_ENCUADRES)]
            tomas.append(self._toma_spec(escena, accion, encuadre, duracion))
        return tomas[:10]

    def _toma_spec(
        self, escena: str, accion: str, encuadre: str, duracion: float
    ) -> dict[str, Any]:
        """Arma la spec de una toma con su guion segundo a segundo."""
        seg = max(1, int(duracion))
        return {
            "escena": escena,
            "accion": accion,
            "encuadre": encuadre,
            "duracion": duracion,
            "texto": f"0 a {seg} s: {accion}.",
        }

    def _generar_toma(
        self,
        marca_id: int,
        pieza_id: int,
        brief: Brief,
        personaje: Optional[Personaje],
        ancla: str,
        vista: str,
        numero: int,
        escena: str,
        accion: str,
        encuadre: str,
        texto: str,
        duracion: float,
        umbral: float,
        max_intentos: int,
        idioma: str,
        toma_anterior: Optional[Toma] = None,
    ) -> tuple[Toma, Optional[str]]:
        referencias = [r for r in (ancla, vista) if r][:4]
        # P08-3: la toma N>1 incluye el ultimo keyframe aprobado de la anterior
        # como referencia de lugar y pose (maximo 4 referencias).
        keyframe_anterior = toma_anterior.keyframe_ruta if toma_anterior else ""
        if keyframe_anterior and len(referencias) < 4:
            referencias.append(keyframe_anterior)
        prompt = f"Toma {numero}: {escena}. {accion}. Encuadre: {encuadre}."

        aviso: Optional[str] = None
        ultimo_puntajes: dict[str, float] = {}
        ultima_continuidad: Optional[float] = None
        ultimo_detalle: Optional[dict[str, Any]] = None
        keyframe = ""
        intentos = 0
        estado = "escalada"
        motivo = ""

        while intentos < max_intentos:
            intentos += 1
            r = get_cadena("imagen").ejecutar(
                instrucciones=prompt, referencias=referencias, tamano=(1024, 1024)
            )
            if not r.ok or not r.datos.get("ruta"):
                return (
                    self._toma(marca_id, pieza_id, numero, escena, accion, encuadre,
                               texto, duracion, prompt, "", "", None, None, "escalada",
                               intentos, umbral, {}, referencias,
                               t("no_mantener_personaje", idioma)),
                    t("no_mantener_personaje", idioma),
                )
            keyframe = r.datos["ruta"]
            ultimo_puntajes, ultima_continuidad, ultimo_detalle = self._puntuar(
                keyframe, personaje, keyframe_anterior
            )

            # Personaje (rasgos) y continuidad contra la toma anterior (P17 T2).
            falla_personaje = bool(ultimo_puntajes) and min(ultimo_puntajes.values()) < umbral
            falla_continuidad = (
                toma_anterior is not None
                and ultima_continuidad is not None
                and ultima_continuidad < umbral
            )
            if not falla_personaje and not falla_continuidad:
                estado = "pasa"
                break

            # Algo bajo el umbral: regenerar con correccion.
            if falla_continuidad:
                aviso = t("toma_no_sigue", idioma).format(n=numero, anterior=toma_anterior.numero)
                falla = "continuidad"
            else:
                falla = min(ultimo_puntajes, key=ultimo_puntajes.get)
                aviso = t("corrijo_toma", idioma).format(
                    n=numero, rasgo=falla, i=intentos + 1, max=max_intentos
                )

        if estado != "pasa":
            motivo = t("no_mantener_personaje", idioma)
            fallas = {k: v for k, v in ultimo_puntajes.items() if v < umbral}
            if falla_continuidad:
                fallas["continuidad"] = ultima_continuidad
            motivo = f"{motivo} Rasgos: {fallas}"

        return (
            self._toma(marca_id, pieza_id, numero, escena, accion, encuadre,
                       texto, duracion, prompt, keyframe, keyframe,
                       ultima_continuidad, ultimo_detalle, estado, intentos, umbral,
                       ultimo_puntajes, referencias,
                       motivo if estado == "escalada" else ""),
            aviso,
        )

    def _toma(
        self, marca_id, pieza_id, numero, escena, accion, encuadre, texto,
        duracion, prompt, keyframe, keyframe_final, continuidad, continuidad_detalle,
        estado, intentos, umbral, puntajes, referencias, motivo
    ) -> Toma:
        toma = Toma(
            marca_id=marca_id, pieza_id=pieza_id, numero=numero, escena=escena,
            accion=accion, encuadre=encuadre, texto=texto, duracion=duracion,
            prompt=prompt, keyframe_ruta=keyframe,
            keyframe_final_ruta=keyframe_final, continuidad=continuidad,
            continuidad_detalle=continuidad_detalle or {},
            estado=estado, intentos=intentos, umbral=umbral,
            puntajes=puntajes, referencias=referencias, motivo_escalado=motivo,
        )
        self.db.add(toma)
        self.db.flush()
        return toma

    def _puntuar(
        self, keyframe: str, personaje: Optional[Personaje], imagen_anterior: str = ""
    ) -> tuple[dict[str, float], Optional[float], Optional[dict[str, Any]]]:
        """Puntaje POR RASGO (0-1) contra la Ficha + continuidad (P08-4, P17 T2).

        Devuelve (puntajes, continuidad, continuidad_detalle). `continuidad`
        solo si hay `imagen_anterior` (toma N>1): posicion, pose, objetos, ropa.
        """
        if personaje is None:
            return {}, None, None
        r = get_cadena("vision").ejecutar(
            imagen=keyframe, ficha=personaje, imagen_anterior=imagen_anterior
        )
        if not r.ok:
            return {}, None, None
        puntajes = r.datos.get("puntajes") or {}
        p = {k: float(v) for k, v in puntajes.items() if isinstance(v, (int, float))}
        cont = r.datos.get("continuidad")
        cont = float(cont) if cont is not None else None
        detalle = r.datos.get("continuidad_detalle")
        return p, cont, detalle if isinstance(detalle, dict) else None

    def _vista_canonica(self, personaje: Optional[Personaje]) -> str:
        if personaje is None:
            return ""
        canonicas = personaje.vistas_canonicas or {}
        return str(canonicas.get("frente") or canonicas.get("3_4") or "")

    # ------------------------------------------------------- Puerta 2 (tomas)
    def aprobar_toma(self, marca_id: int, toma_id: int, decision: str) -> bool:
        """El cliente aprueba o pide cambio de una toma (P08-6)."""
        toma = self.db.get(Toma, toma_id)
        if toma is None or toma.marca_id != marca_id:
            return False
        toma.estado = "aprobada" if decision == "aprobado" else "rechazada"
        self.db.commit()
        return True

    # ------------------------------------------------------------- video
    def animar(
        self,
        marca_id: int,
        pieza_id: int,
        *,
        modo: str = "gratis",
        aprobado_para_gasto: bool = False,
        idioma: str = "es",
    ) -> dict[str, Any]:
        """Anima la secuencia aprobada a video (gratis o IA de video)."""
        secuencia = self.db.get(Pieza, pieza_id)
        if secuencia is None or secuencia.marca_id != marca_id:
            raise ValueError("Secuencia no encontrada.")
        if secuencia.tipo != "secuencia":
            raise ValueError("Solo se anima una secuencia.")

        tomas = self._tomas_de(marca_id, pieza_id)
        aprobadas = [to for to in tomas if to.estado == "aprobada"]
        if not aprobadas:
            # Si nadie aprobo explicitamente, se usan las que pasaron.
            aprobadas = [to for to in tomas if to.estado == "pasa"]
        if not aprobadas:
            raise ValueError("No hay tomas aprobadas para animar.")

        # P18: una secuencia_animacion no usa video IA (solo ffmpeg gratis).
        if modo == "ia" and secuencia.proyecto_id:
            proyecto = self.db.get(Proyecto, secuencia.proyecto_id)
            if proyecto is not None and proyecto.tipo == "secuencia_animacion":
                raise ValueError("Una secuencia de animacion no usa video IA.")

        if modo == "ia":
            return self._animar_ia(marca_id, secuencia, aprobadas, aprobado_para_gasto, idioma)
        return self._animar_gratis(marca_id, secuencia, aprobadas, idioma)

    def _animar_gratis(
        self, marca_id: int, secuencia: Pieza, tomas: list[Toma], idioma: str
    ) -> dict[str, Any]:
        """Zoom/paneo con ffmpeg sobre keyframes + voz + subtitulos. Costo 0."""
        brief = self.db.get(Brief, secuencia.brief_id) if secuencia.brief_id else None
        ficha = self.db.query(FichaSonora).filter_by(marca_id=marca_id).first()

        # Voz en off segun la Ficha Sonora (P08-9).
        voz_ruta = ""
        if brief:
            r_voz = get_cadena("voz").ejecutar(guion=brief.guion, voz=ficha.voz if ficha else "")
            if r_voz.ok:
                voz_ruta = r_voz.datos.get("ruta", "")

        # Subtitulos con tiempos del audio (P08-9).
        subtitulos = []
        if voz_ruta:
            r_sub = get_cadena("subtitulos").ejecutar(audio=voz_ruta)
            if r_sub.ok:
                subtitulos = r_sub.datos.get("subtitulos", [])

        keyframes = [to.keyframe_ruta for to in tomas if to.keyframe_ruta]
        perfil = self._perfil_entrega(marca_id, secuencia.detalle.get("plataforma", "") if secuencia.detalle else "")
        # Borrador en 720p (CPU-friendly); 1080p solo al aprobar (export_final).
        resolucion = _FORMATO_RESOLUCION_BORRADOR.get((perfil.formato if perfil else ""), _RESOLUCION_DEFECTO)

        salida = _produccion_dir(marca_id) / f"video_gratis_{secuencia.id}.mp4"
        salida.parent.mkdir(parents=True, exist_ok=True)
        ruta = self._ffmpeg_zoompan(keyframes, voz_ruta, salida, resolucion)
        if ruta is None:
            # Sin ffmpeg: material simulado valido (costo 0).
            from ..adaptadores.simulados import crear_video_simulado

            sim = crear_video_simulado(keyframes[0] if keyframes else "", segundos=2)
            if sim is None:
                return {"ok": False, "error_legible": "No se pudo animar el video."}
            ruta = str(sim)

        video = Pieza(
            marca_id=marca_id,
            brief_id=secuencia.brief_id,
            pieza_padre_id=secuencia.id,
            tipo="video",
            ruta=ruta,
            estado="esperando_puerta_3",
            variante_clave=f"video:animacion:gratis:{secuencia.id}",
            detalle={
                "modo": "gratis",
                "costo": 0.0,
                "creditos_usados": 0,
                "duracion": len(keyframes) * 3,
                "tomas": len(keyframes),
                "resolucion": f"{resolucion[0]}x{resolucion[1]}",
                "subtitulos": subtitulos,
            },
        )
        self.db.add(video)
        self.db.commit()
        # P16 Parte 4: procedencia del video (animacion gratis, costo 0).
        from ..servicios.originalidad import registrar_procedencia

        registrar_procedencia(
            self.db,
            video,
            tipo="video",
            proveedor="ffmpeg",
            modelo="zoompan",
            instrucciones="animacion gratis de la secuencia aprobada",
            referencias=[to.keyframe_ruta for to in tomas if to.keyframe_ruta],
            licencia="propia",
            resultado_revisor="aprobado",
            nota="Video de animacion gratis (P08).",
        )
        return {
            "ok": True,
            "pieza_id": video.id,
            "ruta": ruta,
            "costo": 0.0,
            "creditos_usados": 0,
            "resumen": t("video_listo", idioma),
            "contador_video": self._contador(marca_id, idioma),
        }

    def _animar_ia(
        self,
        marca_id: int,
        secuencia: Pieza,
        tomas: list[Toma],
        aprobado_para_gasto: bool,
        idioma: str,
    ) -> dict[str, Any]:
        """IA de video por toma: usa creditos y pasa por el gobernador."""
        gobernador = Gobernador(self.db)
        if gobernador.video_restantes(marca_id) <= 0:
            return {"ok": False, "error_legible": t("video_agotado", idioma)}

        # Primero una sola toma corta de prueba (P08-8).
        primera = tomas[0]
        resultado = ejecutar_paso(
            self.db, marca_id, "video",
            aprobado_para_gasto=aprobado_para_gasto, idioma=idioma,
            imagen=primera.keyframe_ruta, segundos=2, instrucciones="toma de prueba",
        )
        if not resultado.ok:
            # Volver a la animacion gratis para esa toma (P08, reglas).
            return {
                "ok": False,
                "error_legible": resultado.error_legible,
                "datos": {"clave": resultado.datos.get("clave", ""), "fallback_gratis": True},
            }

        creditos = gobernador.video_restantes(marca_id)
        usados = self.config.settings.video_creditos_max - creditos
        salida = _produccion_dir(marca_id) / f"video_ia_{secuencia.id}.mp4"
        salida.parent.mkdir(parents=True, exist_ok=True)
        if resultado.datos.get("ruta"):
            origen = Path(resultado.datos["ruta"])
            if origen.exists() and origen != salida:
                salida.write_bytes(origen.read_bytes())

        video = Pieza(
            marca_id=marca_id,
            brief_id=secuencia.brief_id,
            pieza_padre_id=secuencia.id,
            tipo="video",
            ruta=str(salida),
            estado="esperando_puerta_3",
            variante_clave=f"video:animacion:ia:{secuencia.id}",
            detalle={
                "modo": "ia",
                "costo": resultado.costo,
                "creditos_usados": usados,
                "tomas_producidas": 1,
                "primera_prueba": True,
            },
        )
        self.db.add(video)
        self.db.commit()
        # P16 Parte 4: procedencia del video con IA.
        from ..servicios.originalidad import registrar_procedencia

        registrar_procedencia(
            self.db,
            video,
            tipo="video",
            proveedor="video" if not self.config.modo_simulado else "simulado",
            modelo=getattr(self.config.settings, "video_model", "") or "",
            instrucciones="toma de prueba de video IA (P08)",
            referencias=[primera.keyframe_ruta],
            nota="Video IA: solo una toma corta de prueba.",
        )
        return {
            "ok": True,
            "pieza_id": video.id,
            "ruta": str(salida),
            "costo": resultado.costo,
            "creditos_usados": usados,
            "resumen": t("video_listo", idioma),
            "contador_video": self._contador(marca_id, idioma),
        }

    # ------------------------------------------------------------ helpers
    def _tomas_de(self, marca_id: int, pieza_id: int) -> list[Toma]:
        return list(self.db.scalars(
            select(Toma).where(Toma.marca_id == marca_id, Toma.pieza_id == pieza_id)
            .order_by(Toma.numero)
        ).all())

    def _perfil_entrega(self, marca_id: int, plataforma: str) -> Optional[PerfilEntrega]:
        if not plataforma:
            return None
        return self.db.scalar(
            select(PerfilEntrega).where(
                PerfilEntrega.marca_id == marca_id, PerfilEntrega.plataforma == plataforma
            )
        )

    def _contador(self, marca_id: int, idioma: str) -> str:
        gobernador = Gobernador(self.db)
        x = gobernador.video_restantes(marca_id)
        return t("video_creditos", idioma).format(x=x, max=self.config.settings.video_creditos_max)

    def exportar_final(self, marca_id: int, video_id: int) -> bool:
        """Re-render del video aprobado en resolucion final (1080p).

        Solo se llama al aprobar la pieza en la Puerta 3 (P08 CPU): el borrador
        queda en 720p para no cargar la CPU; al aprobar se genera el MP4 final
        en la resolucion del perfil. Nunca rompe la aprobacion: si falla,
        se conserva el borrador.
        """
        video = self.db.get(Pieza, video_id)
        if video is None or video.marca_id != marca_id or video.tipo != "video":
            return False
        secuencia = self.db.get(Pieza, video.pieza_padre_id) if video.pieza_padre_id else None
        if secuencia is None:
            return False
        tomas = self.db.query(Toma).filter(Toma.pieza_id == secuencia.id).all()
        keyframes = [to.keyframe_ruta for to in tomas if to.keyframe_ruta]
        if not keyframes:
            return False
        perfil = self._perfil_entrega(marca_id, (secuencia.detalle or {}).get("plataforma", ""))
        resolucion = _FORMATO_RESOLUCION_FINAL.get((perfil.formato if perfil else ""), (1920, 1080))
        try:
            salida = _produccion_dir(marca_id) / f"video_final_{video_id}.mp4"
            salida.parent.mkdir(parents=True, exist_ok=True)
            temporal = salida.parent / f"_final_{video_id}.mp4"
            if self._ffmpeg_zoompan(keyframes, "", temporal, resolucion) is None:
                return False
            # Conserva el audio del borrador (voz en off) si lo tiene.
            borrador = Path(video.ruta) if video.ruta else None
            if borrador and borrador.exists():
                cmd = ["ffmpeg", "-y", "-i", str(temporal), "-i", str(borrador),
                       "-map", "0:v", "-map", "1:a?", "-c:v", "copy", "-c:a", "aac",
                       "-shortest", str(salida)]
                subprocess.run(cmd, capture_output=True, timeout=180, check=True)
            else:
                temporal.replace(salida)
            if not salida.exists():
                return False
            video.ruta = str(salida)
            det = dict(video.detalle or {})
            det["resolucion"] = f"{resolucion[0]}x{resolucion[1]}"
            det["modo"] = "final"
            video.detalle = det
            self.db.commit()
            return True
        except Exception:
            return False

    def _ffmpeg_zoompan(
        self, keyframes: list[str], voz_ruta: str, salida: Path, resolucion: tuple[int, int]
    ) -> Optional[str]:
        """Zoom/paneo lento con ffmpeg sobre los keyframes + voz (P08-7)."""
        if not keyframes:
            return None
        w, h = resolucion
        # Toma corta: nunca mas de VIDEO_SEGUNDOS_MAX_TOMA (P08 reglas de toma).
        duracion = min(3, self.config.settings.video_segundos_max_toma)
        try:
            if len(keyframes) == 1:
                return self._clip_zoompan(keyframes[0], voz_ruta, salida, w, h, duracion)

            clips: list[Path] = []
            for i, kf in enumerate(keyframes):
                clip = salida.parent / f"_clip_{i}.mp4"
                if self._clip_zoompan(kf, "", clip, w, h, duracion) is None:
                    return None
                clips.append(clip)

            # Transiciones suaves (xfade) si ffmpeg lo permite; si no, se cae
            # a cortes duros (comportamiento previo) para no romper la animacion.
            try:
                ruta_xfade = self._ffmpeg_xfade(clips, voz_ruta, salida, w, h, duracion)
                if ruta_xfade:
                    return ruta_xfade
            except Exception:
                pass

            lista = salida.parent / "_lista.txt"
            lista.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips), encoding="utf-8")
            cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(lista),
                   "-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-crf", "23"]
            silencioso = salida.parent / "_silencioso.mp4"
            cmd += [str(silencioso)]
            subprocess.run(cmd, capture_output=True, timeout=180, check=True)
            if not silencioso.exists():
                return None
            if voz_ruta:
                cmd2 = ["ffmpeg", "-y", "-i", str(silencioso), "-i", voz_ruta,
                        "-c:v", "copy", "-c:a", "aac", "-shortest", str(salida)]
                subprocess.run(cmd2, capture_output=True, timeout=120, check=True)
                if salida.exists():
                    return str(salida)
            return str(silencioso)
        except Exception:
            return None

    def _ffmpeg_xfade(
        self, clips: list[Path], voz_ruta: str, salida: Path,
        w: int, h: int, duracion: float = 3.0, overlap: float = 1.0,
    ) -> Optional[str]:
        """Encadena los clips con transicion xfade (fundido) usando filter_complex."""
        if len(clips) < 2:
            return None
        inputs: list[str] = []
        for c in clips:
            inputs += ["-i", str(c)]
        # Offsets: el k-esimo xfade arranca cuando el acumulado llega a
        # duracion_acumulada - overlap.
        filtros: list[str] = []
        prev = "[0:v]"
        offset = duracion - overlap
        for i in range(1, len(clips)):
            etiqueta = f"vout" if i == len(clips) - 1 else f"v{i}"
            filtros.append(
                f"{prev}[{i}:v]xfade=transition=fade:duration={overlap:.3f}:offset={offset:.3f}[{etiqueta}]"
            )
            prev = f"[{etiqueta}]"
            offset += duracion - overlap
        total = duracion + (len(clips) - 1) * (duracion - overlap)
        cmd = ["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(filtros),
               "-map", "[vout]", "-c:v", "libx264", "-pix_fmt", "yuv420p",
               "-preset", "ultrafast", "-crf", "23", "-t", f"{total:.3f}"]
        if voz_ruta:
            cmd += ["-i", voz_ruta, "-map", "1:a", "-c:a", "aac", "-shortest"]
        cmd += [str(salida)]
        subprocess.run(cmd, capture_output=True, timeout=180, check=True)
        return str(salida) if salida.exists() else None

    def _clip_zoompan(
        self, keyframe: str, voz_ruta: str, salida: Path, w: int, h: int, duracion: int
    ) -> Optional[str]:
        frames = duracion * 25
        vf = (
            f"zoompan=z='min(zoom+0.0015,1.35)':"
            f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
            f"d={frames}:s={w}x{h}:fps=25,format=yuv420p"
        )
        # Imagen fija (1 frame) -> zoompan produce `frames` (duracion en segundos).
        cmd = ["ffmpeg", "-y", "-i", keyframe, "-vf", vf]
        if voz_ruta:
            cmd += ["-i", voz_ruta, "-c:a", "aac", "-shortest"]
        cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "ultrafast", "-crf", "23",
                "-t", str(duracion), str(salida)]
        try:
            subprocess.run(cmd, capture_output=True, timeout=120, check=True)
            return str(salida) if salida.exists() else None
        except Exception:
            return None


def _produccion_dir(marca_id: int) -> Path:
    raiz = Path(os.environ.get("MARCAVIVA_BOVEDA_ROOT") or (PROJECT_ROOT / "bovedas"))
    return raiz / str(marca_id) / "produccion"
