"""Agente Redactor de Publicaciones Diarias (P05).

Cada dia deja listos los textos de las publicaciones de la marca, en su tono.
Por cada plataforma genera 2 versiones (A y B) con gancho, cuerpo, CTA y
hashtags, respetando el Perfil de Entrega y validando contra el Brand Kit
(tono, palabras vetadas, temas prohibidos) con hasta `MAX_REINTENTOS`.

Reglas que nunca se rompen aqui (P05):
- No inventar datos: lo que falta queda como `[COMPLETAR: ...]`.
- No copiar frases de otras cuentas (el texto sale del brief/tema propio).
- Avisar si 3 publicaciones seguidas repiten gancho.
- Interruptor "hecho con IA" encendido por defecto.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..adaptadores.cadena import get_cadena
from ..config import get_config
from ..idiomas import t
from ..models import Brief, Marca, PerfilEntrega, PerfilPreferencias, PublicacionTexto, Senal

# Token de dato faltante: "[PRECIO]", "[FECHA]", etc. -> [COMPLETAR: ...].
# Solo se convierten tokens de datos conocidos, nunca marcas de agua
# como "[SIMULADO]" (P05: no inventar, pero tampoco romper el material).
_DATOS_FALTANTES = {
    "PRECIO", "FECHA", "HORA", "LUGAR", "CANTIDAD", "NOMBRE",
    "DIRECCION", "ENTREGA", "PROMOCION", "TITULO", "DURACION", "PLATAFORMA",
}
_TOKEN_FALTANTE = re.compile(r"\[([A-ZÁÉÍÓÚÑ]{2,})\]")

# Limites de caracteres por defecto si el Perfil de Entrega no los define.
_LIMITES_DEFECTO = {
    "youtube": 5000,
    "instagram": 2200,
    "tiktok": 2200,
    "facebook": 63206,
}


@dataclass
class ResultadoRedaccion:
    publicaciones: list[PublicacionTexto] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    resumen: str = ""


class RedactorDiario:
    def __init__(self, db: Session, config: Any = None):
        self.db = db
        self.config = config or get_config()

    # ------------------------------------------------------------------ API
    def redactar(
        self,
        marca_id: int,
        plataformas: list[str],
        *,
        brief_id: int | None = None,
        tema_libre: str = "",
        idioma: str = "es",
    ) -> ResultadoRedaccion:
        marca = self.db.get(Marca, marca_id)
        if marca is None:
            raise ValueError("Marca no encontrada")

        brief = self.db.get(Brief, brief_id) if brief_id else None
        if brief is None and not tema_libre.strip():
            raise ValueError("Se necesita un brief aprobado o un tema libre.")

        avisos: list[str] = []
        publicaciones: list[PublicacionTexto] = []

        for plataforma in plataformas:
            perfil = self._perfil_entrega(marca_id, plataforma)
            for version in ("A", "B"):
                pub, avisos_pub = self._generar_version(
                    marca, plataforma, perfil, brief, tema_libre, version, idioma
                )
                avisos.extend(avisos_pub)
                if pub is not None:
                    publicaciones.append(pub)

        self.db.commit()
        resumen = f"{len(publicaciones)} publicaciones listas para revisar."
        return ResultadoRedaccion(publicaciones=publicaciones, avisos=avisos, resumen=resumen)

    # ------------------------------------------------------------ helpers
    def _perfil_entrega(self, marca_id: int, plataforma: str) -> Optional[PerfilEntrega]:
        return self.db.scalar(
            select(PerfilEntrega).where(
                PerfilEntrega.marca_id == marca_id,
                PerfilEntrega.plataforma == plataforma,
            )
        )

    def _hora_sugerida(self, marca_id: int, idioma: str) -> str:
        pref = self.db.scalar(
            select(PerfilPreferencias).where(PerfilPreferencias.marca_id == marca_id)
        )
        horarios = (pref.horarios if pref else None) or []
        if not horarios:
            return t("sin_datos_hora", idioma)
        return str(horarios[0])

    def _limite_caracteres(self, plataforma: str, perfil: Optional[PerfilEntrega]) -> int:
        if perfil and isinstance(perfil.reglas, dict) and perfil.reglas.get("max_caracteres"):
            return int(perfil.reglas["max_caracteres"])
        return _LIMITES_DEFECTO.get(plataforma, 2200)

    def _generar_version(
        self,
        marca: Marca,
        plataforma: str,
        perfil: Optional[PerfilEntrega],
        brief: Optional[Brief],
        tema_libre: str,
        version: str,
        idioma: str,
    ) -> tuple[Optional[PublicacionTexto], list[str]]:
        avisos: list[str] = []

        # Fuente del contenido: brief aprobado o tema libre (nunca se copia).
        titulo_base = (brief.titulo if brief else "") or tema_libre.strip()
        cuerpo_base = (brief.guion if brief else "") or tema_libre.strip()

        gancho = self._gancho(titulo_base, version, idioma)
        cuerpo = self._cuerpo(cuerpo_base, marca, idioma)
        cta = self._cta(plataforma)
        hashtags = self._hashtags(marca, titulo_base, cuerpo_base)

        texto = f"{gancho}\n\n{cuerpo}\n\n{cta}"

        # Validar contra el Brand Kit (vetadas, prohibidos) con reintentos.
        texto, corregidas = self._validar_y_corregir(texto, marca)
        avisos.extend(corregidas)

        # No inventar: marcar datos faltantes.
        texto = self._marcar_faltantes(texto, idioma)
        if not texto.strip():
            texto = t("marcador_completar", idioma).format(dato="texto")

        # Respetar largo del Perfil de Entrega.
        limite = self._limite_caracteres(plataforma, perfil)
        if len(texto) > limite:
            texto = self._recortar(texto, limite)
            avisos.append(t("faltan_datos", idioma))

        # Interruptor "hecho con IA" encendido por defecto (P05-5).
        hecho_con_ia = True

        pub = PublicacionTexto(
            marca_id=marca.id,
            plataforma=plataforma,
            texto=texto,
            hashtags=hashtags,
            version=version,
            estado="esperando_puerta_3",
            detalle={
                "gancho": gancho,
                "cuerpo": cuerpo,
                "cta": cta,
                "hecho_con_ia": hecho_con_ia,
                "hora_sugerida": self._hora_sugerida(marca.id, idioma),
                "editado": False,
                "brief_id": brief.id if brief else None,
                "avisos": list(corregidas),
            },
        )
        self.db.add(pub)
        self.db.flush()

        # Avisar si 3 publicaciones seguidas repiten gancho (P05).
        if self._gancho_repetido(marca.id, plataforma, gancho):
            avisos.append(t("gancho_repetido", idioma))

        return pub, avisos

    # --------------------------------------------------------- construccion
    def _gancho(self, titulo: str, version: str, idioma: str) -> str:
        if not titulo.strip():
            return t("marcador_completar", idioma).format(dato="gancho")
        if version == "B":
            return f"¿Sabias que {titulo.strip().rstrip('.')}?"
        return titulo.strip().rstrip(".") + "."

    def _cuerpo(self, base: str, marca: Marca, idioma: str) -> str:
        if not base.strip():
            return t("marcador_completar", idioma).format(dato="texto")
        # Pedir a la IA de texto el cuerpo (simulado en P05).
        cadena = get_cadena("texto")
        resultado = cadena.ejecutar(
            instrucciones=base,
            contexto={"marca": marca.nombre, "tono": marca.tono_texto},
            idioma=idioma,
        )
        if resultado.ok and resultado.datos.get("texto"):
            return resultado.datos["texto"]
        return base

    def _cta(self, plataforma: str) -> str:
        return {
            "instagram": "Comenta y guarda este post para no perderlo.",
            "youtube": "Mira el video completo y suscribete.",
            "tiktok": "Sigue para ver mas asi.",
            "facebook": "Comparte con quien le sirva.",
        }.get(plataforma, "Deja tu comentario.")

    def _hashtags(self, marca: Marca, titulo: str, cuerpo: str) -> list[str]:
        fuente = f"{marca.nombre} {titulo} {cuerpo}"
        palabras = re.findall(r"[A-Za-zÁÉÍÓÚáéíóúñÑ]{4,}", fuente)
        vistos: list[str] = []
        for palabra in palabras:
            p = palabra.lower()
            if p not in vistos:
                vistos.append(p)
            if len(vistos) >= 3:
                break
        return [f"#{p}" for p in vistos]

    # ------------------------------------------------------ validacion
    def _validar_y_corregir(
        self, texto: str, marca: Marca
    ) -> tuple[str, list[str]]:
        """Quita palabras vetadas y temas prohibidos; reintenta si falla."""
        max_intentos = self.config.settings.max_reintentos
        avisos: list[str] = []
        intentos = 0
        while intentos < max_intentos:
            problemas = self._detectar(texto, marca)
            if not problemas:
                break
            intentos += 1
            texto = self._corregir(texto, problemas, marca)
            for p in problemas:
                aviso = f"corregido: {p}"
                if aviso not in avisos:
                    avisos.append(aviso)
        return texto, avisos

    def _detectar(self, texto: str, marca: Marca) -> list[str]:
        problemas: list[str] = []
        bajo = texto.lower()
        for palabra in marca.palabras_vetadas or []:
            p = str(palabra).lower().strip()
            if p and p in bajo:
                problemas.append(f"palabra vetada: {p}")
        for tema in marca.temas_prohibidos or []:
            tm = str(tema).lower().strip()
            if tm and tm in bajo:
                problemas.append(f"tema prohibido: {tm}")
        return problemas

    def _corregir(self, texto: str, problemas: list[str], marca: Marca) -> str:
        corregido = texto
        for problema in problemas:
            if problema.startswith("palabra vetada:"):
                p = problema.split(":", 1)[1].strip()
                corregido = re.sub(re.escape(p), " ", corregido, flags=re.IGNORECASE)
            elif problema.startswith("tema prohibido:"):
                # Quitar las frases que tocan el tema prohibido.
                tm = problema.split(":", 1)[1].strip()
                oraciones = corregido.split(". ")
                oraciones = [
                    o for o in oraciones if tm.lower() not in o.lower()
                ]
                corregido = ". ".join(oraciones)
        # Normalizar espacios.
        corregido = re.sub(r"[ \t]{2,}", " ", corregido).strip()
        return corregido

    def _marcar_faltantes(self, texto: str, idioma: str) -> str:
        """Convierte [PRECIO]/[FECHA]/... en [COMPLETAR: ...]. No inventa."""
        def _reemplazo(m: re.Match) -> str:
            dato = m.group(1)
            if dato not in _DATOS_FALTANTES:
                return m.group(0)  # no es un dato faltante (ej. [SIMULADO])
            return t("marcador_completar", idioma).format(dato=dato.lower())

        return _TOKEN_FALTANTE.sub(_reemplazo, texto)

    def _recortar(self, texto: str, limite: int) -> str:
        if len(texto) <= limite:
            return texto
        recortado = texto[: limite - 3]
        ultimo = recortado.rfind(" ")
        if ultimo > 0:
            recortado = recortado[:ultimo]
        return recortado.strip() + "..."

    # ------------------------------------------------------ gancho repetido
    def _gancho_repetido(self, marca_id: int, plataforma: str, gancho: str) -> bool:
        """True si las ultimas 3 (incluida esta) repiten el mismo gancho."""
        recientes = self.db.scalars(
            select(PublicacionTexto)
            .where(
                PublicacionTexto.marca_id == marca_id,
                PublicacionTexto.plataforma == plataforma,
            )
            .order_by(PublicacionTexto.id.desc())
            .limit(3)
        ).all()
        if len(recientes) < 3:
            return False
        return all(
            (p.detalle or {}).get("gancho") == gancho for p in recientes
        )

    # ------------------------------------------------------ aprobacion / edicion
    def aprobar_version(
        self,
        marca_id: int,
        publicacion_id: int,
        *,
        version: str,
        editado: bool = False,
        usuario: str = "",
    ) -> bool:
        """Puerta 3: el cliente elige A o B y aprueba. Guarda si edito."""
        pub = self.db.get(PublicacionTexto, publicacion_id)
        if pub is None or pub.marca_id != marca_id or pub.estado != "esperando_puerta_3":
            return False

        # La version elegida pasa a aprobado; la otra a rechazado.
        hermanas = self.db.scalars(
            select(PublicacionTexto).where(
                PublicacionTexto.marca_id == marca_id,
                PublicacionTexto.plataforma == pub.plataforma,
                PublicacionTexto.version != pub.version,
                PublicacionTexto.estado == "esperando_puerta_3",
            )
        ).all()
        for hermana in hermanas:
            hermana.estado = "rechazado"

        pub.version = version
        pub.estado = "aprobado"
        detalle = dict(pub.detalle or {})
        detalle["editado"] = editado
        detalle["version_elegida"] = version
        pub.detalle = detalle

        from ..models import Aprobacion

        self.db.add(
            Aprobacion(
                marca_id=marca_id,
                puerta=3,
                objeto_tipo="publicacion_texto",
                objeto_id=publicacion_id,
                decision="aprobado",
                nota=f"version {version}" + (" (editada)" if editado else ""),
                usuario=usuario or "cliente",
            )
        )
        self.db.commit()
        return True

    def editar(self, marca_id: int, publicacion_id: int, texto: str, hashtags: list[str] | None = None) -> bool:
        """El cliente edita el texto. Guarda que edito (aprendizaje de tono)."""
        pub = self.db.get(PublicacionTexto, publicacion_id)
        if pub is None or pub.marca_id != marca_id:
            return False
        pub.texto = texto
        if hashtags is not None:
            pub.hashtags = hashtags
        detalle = dict(pub.detalle or {})
        detalle["editado"] = True
        pub.detalle = detalle
        self.db.commit()
        return True
