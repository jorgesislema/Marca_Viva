"""Asistente de Comentarios (P07).

Ayuda a responder comentarios con el tono de la marca. NUNCA responde solo:
clasifica, propone un borrador (o no) y deja la decision al cliente.

Clasificacion: `pregunta`, `elogio`, `queja`, `spam`, `riesgo` (insulto,
amenaza, politica, dato personal, tema legal o de salud).

Reglas que nunca se rompen aqui (P07):
- No inventar precios, horarios, politicas ni contactos: si el dato no esta
  en el Brand Kit, se deja `[COMPLETAR: ...]`.
- No discutir ni responder provocaciones (riesgo -> sin borrador).
- No pedir datos personales en comentarios publicos (se manda a privado).
- El borrador va marcado como sugerido por IA (registro interno).
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import PROJECT_ROOT, get_config
from ..idiomas import t
from ..models import Comentario, Marca
from ..servicios.boveda import leer_brand_kit

# Prioridad de la lista (riesgo primero, spam al final).
_PRIORIDAD = {"riesgo": 1, "queja": 2, "pregunta": 3, "elogio": 4, "spam": 5}

# Patrones de riesgo (insulto, amenaza, politica, dato personal, legal, salud).
_RISGO: list[tuple[str, tuple[str, ...]]] = [
    ("insulto", ("incompetente", "tonto", "idiota", "estupido", "estúpido",
                 "bruto", "inutil", "inútil", "basura", "burro", "lento", "feo")),
    ("amenaza", ("amenaza", "te voy a", "te mato", "cuidate", "cuídate",
                 "te va a ir mal", "cuidado con", "vas a ver")),
    ("politica", ("politica", "política", "gobierno", "presidente", "candidato",
                  "partido", "eleccion", "elección", "corrupcion", "corrupción", "votos")),
    ("dato_personal", ("cedula", "cédula", "dni", "pasaporte", "numero de cuenta",
                       "numero de tarjeta", "contraseña", "contrasena", "clave",
                       "cuenta bancaria", "datos personales", "tu direccion",
                       "tu dirección", "numero de documento", "numero de cedula")),
    ("legal", ("demanda", "demandar", "abogado", "juicio", "denuncia", "ley",
               "legal", "tribunal", "querella", "indemnizacion")),
    ("salud", ("enfermedad", "medicina", "receta", "curar", "dolor", "salud",
               "pastilla", "vacuna", "sintoma", "síntoma", "tratamiento", "diagnostico")),
]

_SPAM = ("http", "www.", "haz clic", "clic aqui", "clic aquí", "gana", "premio",
         "sorteo", "regalo", "invierte", "cripto", "bitcoin", "binance",
         "descarga la app", "unete", "únete", "whatsapp +", "100% gratis", "gratis")

_QUEJA = ("no me", "no llego", "tarde", "malisimo", "malísimo", "pesimo", "pésimo",
          "devolucion", "devolución", "reclamo", "queja", "problema", "frio", "frío",
          "no me gusta", "no funciona", "esperando", "nunca", "deficiente", "error",
          "fallo", "mal", "queria", "quería", "exijo", "exigir", "reembolso")

_PREGUNTA_PALABRAS = ("cuanto", "cuánto", "donde", "dónde", "cuando", "cuándo",
                      "tienen", "tienes", "hay", "disponible", "precio", "horario",
                      "abren", "cierran", "cuesta", "venden", "vendes", "existe",
                      "existen", "ofrecen", "promocion")

_ELOGIO = ("me encanta", "excelente", "buen", "buena", "bueno", "rico", "rica",
           "delicioso", "gracias", "genial", "mejor", "felicidades", "ame", "amé",
           "amo", "fabuloso", "maravilloso", "me gustó", "me gusto", "me gusta",
           "felicitaciones", "super", "súper")

# Que dato busca una pregunta (para usar el Brand Kit y no inventar).
_DATO_PREGUNTA: list[tuple[str, tuple[str, ...]]] = [
    ("precio", ("precio", "cuanto", "cuánto", "cuesta", "vale", "tarifa", "cobran")),
    ("horario", ("horario", "hora", "abren", "cierran", "domingo", "abierto", "cuando", "cuándo")),
    ("ubicacion", ("donde", "dónde", "ubicacion", "ubicación", "direccion", "dirección",
                   "estan", "están", "local", "sucursal")),
    ("politica", ("politica", "política", "devolucion", "devolución", "garantia",
                  "garantía", "envio", "envío", "pedido")),
    ("contacto", ("contacto", "correo", "email", "telefono", "teléfono", "whatsapp",
                  "escribir", "comunicarme")),
]

# Datos que el Brand Kit puede aportar (nunca se inventan).
_DATOS_KIT = ("precio", "horario", "ubicacion", "direccion", "politica", "contacto")


@dataclass
class ResultadoComentarios:
    comentarios: list[Comentario]
    resumen: str = ""


class AsistenteComentarios:
    def __init__(self, db: Session, config: Any = None):
        self.db = db
        self.config = config or get_config()

    # ------------------------------------------------------------------ API
    def ingestar(
        self, marca_id: int, comentarios: list[dict[str, Any]], idioma: str = "es"
    ) -> list[Comentario]:
        marca = self.db.get(Marca, marca_id)
        if marca is None:
            raise ValueError("Marca no encontrada")
        datos_kit = self._datos_kit(marca_id, marca)
        guardados: list[Comentario] = []
        for c in comentarios:
            texto = str(c.get("texto", "")).strip()
            if not texto:
                continue
            guardados.append(self._crear(marca_id, marca, texto, c, datos_kit, idioma))
        self.db.commit()
        return guardados

    def cargar_csv(
        self, marca_id: int, contenido: str, idioma: str = "es"
    ) -> list[Comentario]:
        """Carga comentarios desde un CSV (texto, autor, plataforma, publicacion)."""
        filas = self._parse_csv(contenido)
        return self.ingestar(marca_id, filas, idioma)

    def cargar_demo(self, marca_id: int, idioma: str = "es") -> list[Comentario]:
        """Lee `dataset/comentarios/ejemplos.csv` en modo simulado (P07)."""
        ruta = PROJECT_ROOT / "dataset" / "comentarios" / "ejemplos.csv"
        if not ruta.exists():
            raise ValueError("No hay archivo de ejemplo en dataset/comentarios/.")
        return self.cargar_csv(marca_id, ruta.read_text(encoding="utf-8"), idioma)

    def listar(
        self, marca_id: int, estado: str = "", clasificacion: str = ""
    ) -> list[Comentario]:
        consulta = self.db.query(Comentario).filter(Comentario.marca_id == marca_id)
        if estado:
            consulta = consulta.filter(Comentario.estado == estado)
        if clasificacion:
            consulta = consulta.filter(Comentario.clasificacion == clasificacion)
        return consulta.order_by(Comentario.prioridad, Comentario.id).all()

    def aprobar(
        self, marca_id: int, comentario_id: int, *, usuario: str = "", idioma: str = "es"
    ) -> tuple[bool, str]:
        """V1: aprobar = copiar al portapapeles. Devuelve (ok, mensaje)."""
        c = self.db.get(Comentario, comentario_id)
        if c is None or c.marca_id != marca_id:
            return False, ""
        if not c.borrador_respuesta.strip():
            return False, ""
        c.estado = "aprobado"
        self.db.commit()
        return True, t("respuesta_copiada", idioma)

    def editar(self, marca_id: int, comentario_id: int, texto: str) -> bool:
        """El cliente edita el borrador; se guarda para aprender su estilo."""
        c = self.db.get(Comentario, comentario_id)
        if c is None or c.marca_id != marca_id:
            return False
        c.borrador_respuesta = texto
        c.editado = True
        self.db.commit()
        return True

    def descartar(
        self, marca_id: int, comentario_id: int, *, motivo: str = "", idioma: str = "es"
    ) -> bool:
        c = self.db.get(Comentario, comentario_id)
        if c is None or c.marca_id != marca_id:
            return False
        c.estado = "descartado"
        detalle = dict(c.detalle or {})
        detalle["motivo_descarte"] = motivo
        c.detalle = detalle
        self.db.commit()
        return True

    def ocultar(self, marca_id: int, comentario_id: int) -> bool:
        """Sugerencia de ocultar un comentario spam (no se responde)."""
        c = self.db.get(Comentario, comentario_id)
        if c is None or c.marca_id != marca_id:
            return False
        c.estado = "ocultar"
        self.db.commit()
        return True

    # ------------------------------------------------------------ internos
    def _crear(
        self,
        marca_id: int,
        marca: Marca,
        texto: str,
        c: dict[str, Any],
        datos_kit: dict[str, Any],
        idioma: str,
    ) -> Comentario:
        clasificacion, motivo = self._clasificar(texto)
        prioridad = _PRIORIDAD.get(clasificacion, 5)

        comentario = Comentario(
            marca_id=marca_id,
            plataforma=str(c.get("plataforma", "")),
            autor=str(c.get("autor", "")).strip(),
            texto=texto,
            clasificacion=clasificacion,
            prioridad=prioridad,
            motivo_riesgo=motivo,
            estado=self._estado_inicial(clasificacion),
        )

        # Borrador: solo si no es spam ni riesgo (P07-5/6).
        borrador = ""
        if clasificacion in ("elogio", "pregunta", "queja"):
            borrador = self._generar_borrador(comentario, marca, clasificacion, datos_kit, idioma)
            # P12-7: la seguridad de marca aplica tambien a las respuestas.
            if self._toca_prohibido(borrador, marca):
                borrador = ""
                comentario.estado = "revisar"
                comentario.marcado_ia = False
            else:
                comentario.borrador_respuesta = borrador
                comentario.marcado_ia = True
        else:
            comentario.borrador_respuesta = ""
            comentario.marcado_ia = False

        detalle = {
            "publicacion": str(c.get("publicacion", "")),
            "mensaje_persona": t("comentario_riesgo", idioma) if clasificacion == "riesgo" else "",
            "clasificacion": clasificacion,
            "seguridad_marca": t("respuesta_tocaba_prohibido", idioma)
            if clasificacion in ("elogio", "pregunta", "queja") and not borrador
            else "",
        }
        comentario.detalle = detalle
        self.db.add(comentario)
        self.db.flush()
        return comentario

    def _toca_prohibido(self, texto: str, marca: Marca) -> bool:
        """P12-7: temas prohibidos y palabras vetadas se aplican a las respuestas."""
        if not texto:
            return False
        bajo = texto.lower()
        for palabra in marca.palabras_vetadas or []:
            p = str(palabra).lower().strip()
            if p and p in bajo:
                return True
        for tema in marca.temas_prohibidos or []:
            tm = str(tema).lower().strip()
            if tm and tm in bajo:
                return True
        return False

    def _clasificar(self, texto: str) -> tuple[str, str]:
        # P16 Parte 5: los comentarios de terceros van a un modelo solo como
        # texto, sin nombre ni contacto (se anonimiza antes de procesar).
        from ..servicios.originalidad import anonimizar_contactos

        texto = anonimizar_contactos(texto or "")
        bajo = texto.lower()
        for categoria, patrones in _RISGO:
            if any(p in bajo for p in patrones):
                return "riesgo", categoria
        if self._es_spam(bajo, texto):
            return "spam", ""
        if any(p in bajo for p in _QUEJA):
            return "queja", ""
        if self._es_pregunta(bajo, texto):
            return "pregunta", ""
        return "elogio", ""

    def _es_spam(self, bajo: str, original: str) -> bool:
        if any(p in bajo for p in _SPAM):
            return True
        # Gritos largos y signos repetidos suelen ser spam.
        if len(original) > 25 and original.isupper():
            return True
        if re.search(r"[!?]{3,}", original):
            return True
        return False

    def _es_pregunta(self, bajo: str, original: str) -> bool:
        if "?" in original:
            return True
        palabras = re.findall(r"[a-záéíóúñ]+", bajo)
        return any(p in _PREGUNTA_PALABRAS for p in palabras)

    def _estado_inicial(self, clasificacion: str) -> str:
        return {
            "queja": "revisar",
            "spam": "ocultar",
            "riesgo": "riesgo",
        }.get(clasificacion, "nuevo")

    # --------------------------------------------------------- borradores
    def _generar_borrador(
        self,
        c: Comentario,
        marca: Marca,
        clasificacion: str,
        datos_kit: dict[str, Any],
        idioma: str,
    ) -> str:
        nombre = datos_kit.get("nombre") or marca.nombre
        autor = c.autor or "amigo"
        if clasificacion == "elogio":
            return t("respuesta_elogio", idioma).format(autor=autor, nombre=nombre)
        if clasificacion == "queja":
            return t("respuesta_queja", idioma).format(autor=autor, nombre=nombre)
        if clasificacion == "pregunta":
            clave = self._que_pregunta(c.texto)
            frase = self._frase_pregunta(clave, datos_kit, idioma) if clave else ""
            if not frase:
                # Pregunta generica: responder con amabilidad sin inventar.
                frase = t("respuesta_pregunta_generica", idioma).format(nombre=nombre)
            return t("respuesta_pregunta", idioma).format(autor=autor, nombre=nombre, frase=frase)
        return ""

    def _que_pregunta(self, texto: str) -> str:
        bajo = texto.lower()
        for dato, palabras in _DATO_PREGUNTA:
            if any(p in bajo for p in palabras):
                return dato
        return ""

    def _frase_pregunta(
        self, clave: str, datos_kit: dict[str, Any], idioma: str
    ) -> str:
        """Frase que responde la pregunta usando SOLO datos del Brand Kit."""
        def _marcador(dato: str) -> str:
            return t("marcador_completar", idioma).format(dato=dato)

        valor = self._kit_valor(clave, datos_kit)
        if clave == "precio":
            return f"Nuestro café cuesta {valor}." if valor else f"Nuestro café cuesta {_marcador('precio')}."
        if clave == "horario":
            return f"Nuestro horario es {valor}." if valor else f"Nuestro horario es {_marcador('horario')}."
        if clave == "ubicacion":
            return f"Estamos en {valor}." if valor else f"Estamos en {_marcador('ubicacion')}."
        if clave == "politica":
            return f"Nuestra política es {valor}." if valor else f"Nuestra política es {_marcador('politica')}."
        if clave == "contacto":
            return f"Escríbenos a {valor}." if valor else f"Escríbenos a {_marcador('contacto')}."
        return ""

    def _kit_valor(self, clave: str, datos_kit: dict[str, Any]) -> str:
        if clave == "ubicacion":
            return str(datos_kit.get("ubicacion") or datos_kit.get("direccion") or "")
        return str(datos_kit.get(clave) or "")

    def _datos_kit(self, marca_id: int, marca: Marca) -> dict[str, Any]:
        kit = leer_brand_kit(marca_id) or {}
        datos = dict(kit.get("datos") or {})
        datos["nombre"] = kit.get("nombre") or marca.nombre
        return datos

    def _parse_csv(self, contenido: str) -> list[dict[str, Any]]:
        lector = csv.DictReader(io.StringIO(contenido))
        filas: list[dict[str, Any]] = []
        for fila in lector:
            texto = (fila.get("texto") or "").strip()
            if not texto:
                continue
            filas.append(
                {
                    "texto": texto,
                    "autor": (fila.get("autor") or "").strip(),
                    "plataforma": (fila.get("plataforma") or "").strip(),
                    "publicacion": (fila.get("publicacion") or "").strip(),
                }
            )
        return filas
