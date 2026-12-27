"""Esquemas Pydantic para la API de MarcaViva (solo lectura/escritura minima).

En P01 no hay pantallas (P01, "No hacer"): estos esquemas sirven para
probar el nucleo via HTTP. No se construyen DTOs de mas hasta que haga falta.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field


class MarcaCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    idioma: str = "es"
    tono_texto: str = ""
    paleta: dict[str, Any] = Field(default_factory=dict)
    logo_ruta: str = ""
    temas_prohibidos: list[Any] = Field(default_factory=list)
    palabras_vetadas: list[Any] = Field(default_factory=list)


class MarcaSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nombre: str
    idioma: str
    tono_texto: str
    paleta: Optional[dict[str, Any]] = None
    logo_ruta: str
    temas_prohibidos: Optional[list[Any]] = None
    palabras_vetadas: Optional[list[Any]] = None
    creada_en: datetime


class TrabajoCrear(BaseModel):
    marca_id: int
    tipo: str = Field(min_length=1, max_length=60)
    idempotencia_clave: str = ""
    costo_estimado: float = Field(default=0.0, ge=0)
    aprobado_para_gasto: bool = False


class TrabajoSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    marca_id: int
    tipo: str
    estado: str
    intentos: int
    costo_estimado: float
    costo_real: float
    error: str
    aprobado_para_gasto: bool
    idempotencia_clave: str


class ConsumoSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    marca_id: int
    proveedor: str
    unidad: str
    cantidad: float
    costo: float
    fecha: datetime


class SaludSalida(BaseModel):
    estado: str
    modo_simulado: bool
    avisos: list[str] = Field(default_factory=list)


class RespuestaRegistroTrabajo(BaseModel):
    trabajo: TrabajoSalida
    creado: bool
    mensaje: str


class PasoCrear(BaseModel):
    tipo: str = Field(min_length=1, max_length=60)
    aprobado_para_gasto: bool = False
    trabajo_id: int | None = None
    idioma: str = "es"
    kwargs: dict[str, Any] = Field(default_factory=dict)


class PasoSalida(BaseModel):
    ok: bool
    proveedor: str
    costo: float = 0.0
    error_legible: str = ""
    datos: dict[str, Any] = Field(default_factory=dict)


# ------------------------------------------------------------------ P03
class MarcaCompletaCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    idioma: str = "es"
    tono_texto: str = ""
    temas_prohibidos: list[Any] = Field(default_factory=list)
    palabras_vetadas: list[Any] = Field(default_factory=list)
    paleta: dict[str, Any] = Field(default_factory=dict)
    logo_base64: str = ""
    logo_nombre: str = ""
    ancla_base64: str = Field(min_length=1)
    ancla_nombre: str = "ancla.png"
    es_persona_real: bool = False
    tiene_permiso_escrito: bool = False
    rasgos_invariables: dict[str, Any] = Field(default_factory=dict)
    prohibiciones: list[Any] = Field(default_factory=list)
    nombre_personaje: str = "Personaje"
    voz: str = ""
    plataformas: list[str] = Field(default_factory=list)


class AnclaSubir(BaseModel):
    datos_base64: str = Field(min_length=1)
    nombre: str = "ancla.png"
    es_persona_real: bool = False
    tiene_permiso_escrito: bool = False
    idioma: str = "es"


class VistaAprobar(BaseModel):
    decision: str = Field(pattern="^(aprobado|rechazado)$")
    usuario: str = ""
    nota: str = ""
    idioma: str = "es"


class FichaUpdate(BaseModel):
    datos: dict[str, Any] = Field(default_factory=dict)


# ------------------------------------------------------------------ P04
class ExplorarTendencias(BaseModel):
    pais: str = ""
    top: int = Field(default=5, ge=1, le=10)
    idioma: str = "es"


class AsistidaTexto(BaseModel):
    texto: str = Field(min_length=1)
    pais: str = ""
    top: int = Field(default=5, ge=1, le=10)
    idioma: str = "es"


class RechazarBrief(BaseModel):
    motivo: str = ""


# ------------------------------------------------------------------ P05
class Redactar(BaseModel):
    plataformas: list[str] = Field(min_length=1)
    brief_id: int | None = None
    tema_libre: str = ""
    idioma: str = "es"


class AprobarPublicacion(BaseModel):
    version: str = Field(default="A", pattern="^(A|B)$")
    editado: bool = False
    usuario: str = ""


class EditarPublicacion(BaseModel):
    texto: str = Field(min_length=1)
    hashtags: list[str] = Field(default_factory=list)


# ------------------------------------------------------------------ P06
class ReutilizarPlataformas(BaseModel):
    plataformas: list[str] = Field(min_length=1)
    idioma: str = "es"


class AprobarPieza(BaseModel):
    decision: str = Field(pattern="^(aprobado|rechazado)$")
    usuario: str = ""
    nota: str = ""
    idioma: str = "es"


# ------------------------------------------------------------------ P07
class ComentarioEntrada(BaseModel):
    texto: str = Field(min_length=1)
    autor: str = ""
    plataforma: str = ""
    publicacion: str = ""


class ComentariosIngesta(BaseModel):
    comentarios: list[ComentarioEntrada] = Field(min_length=1)
    idioma: str = "es"


class ComentariosCsv(BaseModel):
    contenido: str = Field(min_length=1)
    idioma: str = "es"


class AprobarComentario(BaseModel):
    usuario: str = ""
    idioma: str = "es"


class EditarComentario(BaseModel):
    texto: str = Field(min_length=0)


class DescartarComentario(BaseModel):
    motivo: str = ""
    idioma: str = "es"


# ------------------------------------------------------------------ P15
class ChatMensajeCrear(BaseModel):
    texto: str = ""
    imagen_base64: str = ""
    imagen_nombre: str = ""
    idioma: str = "es"


class ChatMensajeSalida(BaseModel):
    id: int
    rol: str
    texto: str = ""
    imagen_ruta: str = ""
    creado_en: str = ""


# ------------------------------------------------------------------ P08
class ProducirBrief(BaseModel):
    brief_id: int
    umbral: float = Field(default=0.75, ge=0, le=1)
    plataforma: str = ""
    idioma: str = "es"


class AnimarVideo(BaseModel):
    modo: str = Field(default="gratis", pattern="^(gratis|ia)$")
    aprobado_para_gasto: bool = False
    idioma: str = "es"


class AprobarToma(BaseModel):
    decision: str = Field(pattern="^(aprobado|rechazado)$")


class TomaEditar(BaseModel):
    """Edicion de una toma de la lista editable (P17 Tarea 2)."""
    texto: str = ""
    duracion: float = Field(default=0, ge=0, le=30)
    accion: str = ""
    encuadre: str = ""


# ------------------------------------------------------------------ P18
class ProyectoCrear(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    tipo: str = Field(pattern="^(video|secuencia_animacion|set_publicitario)$")
    plataformas: list[str] = Field(default_factory=list)
    cantidad: int = Field(default=6, ge=1, le=20)
    formato: str = ""
    carpeta_base: str = ""
    idea: str = ""
    brief_id: int | None = None


class ProyectoDuplicar(BaseModel):
    tipo: str = Field(pattern="^(video|secuencia_animacion|set_publicitario)$")


class ProyectoReferenciaItem(BaseModel):
    nombre: str = "referencia"
    contenido_base64: str = ""
    nota: str = ""


class ProyectoReferencias(BaseModel):
    items: list[ProyectoReferenciaItem] = Field(default_factory=list)


class CarpetaAjuste(BaseModel):
    ruta: str = ""


class CarpetaAbrir(BaseModel):
    ruta: str = ""


class FormularioIn(BaseModel):
    formulario: dict[str, Any] = Field(default_factory=dict)
    aprobado_gasto: bool = False


class FormularioBorrador(BaseModel):
    formulario: dict[str, Any] = Field(default_factory=dict)


class FormularioAyuda(BaseModel):
    formulario: dict[str, Any] = Field(default_factory=dict)
    mensaje: str = ""
    aprobado_gasto: bool = False


class CalendarioEventoIn(BaseModel):
    titulo: str = ""
    fecha: str = ""
    plataforma: str = ""
    nota: str = ""


class GuiaRetroceder(BaseModel):
    paso: int = Field(ge=1, le=7)


# ------------------------------------------------------------------ P19 guia
class GuiaIdea(BaseModel):
    texto: str = ""


class GuiaRespuesta(BaseModel):
    clave: str = ""
    valor: str = ""


class GuiaPlan(BaseModel):
    resumen: list[str] = Field(default_factory=list)
    cantidad: int | None = Field(default=None, ge=1, le=20)


class GuiaLista(BaseModel):
    plan: dict[str, Any] = Field(default_factory=dict)
    aprobado_gasto: bool = False


class GuiaListaAprobar(BaseModel):
    version: int


class GuiaFilaEditar(BaseModel):
    que_pasa: str | None = None
    prompt_imagen: str | None = None
    segundo_a_segundo: str | None = None
    empieza_desde: str | None = None
    sonido_texto: str | None = None


class GuiaFilaAgregar(BaseModel):
    que_pasa: str = ""
    prompt_imagen: str = ""
    segundo_a_segundo: str = ""
    empieza_desde: str = ""
    sonido_texto: str = ""
    costo: float = 0.0


class GuiaFilaMover(BaseModel):
    direccion: str = Field(pattern="^(subir|bajar)$")


class GuiaParteGenerar(BaseModel):
    aprobado_gasto: bool = False


# ------------------------------------------------------------------ P09
class PeticionOrquestar(BaseModel):
    tipo: str = Field(default="flujo", pattern="^(flujo|explorar|redactar|producir|animar|paquete|comentarios)$")
    pais: str = ""
    top: int = Field(default=5, ge=1, le=10)
    plataformas: list[str] = Field(default_factory=list)
    plataforma: str = ""
    umbral: float = Field(default=0.75, ge=0, le=1)
    modo: str = Field(default="gratis", pattern="^(gratis|ia)$")
    aprobado_para_gasto: bool = False
    idioma: str = "es"


class ItemPuerta(BaseModel):
    objeto_tipo: str
    objeto_id: int
    nota: str = ""


class AprobarLote(BaseModel):
    items: list[ItemPuerta] = Field(min_length=1)
    usuario: str = "cliente"
    idioma: str = "es"


class RechazarPuerta(BaseModel):
    motivo: str = ""
    usuario: str = "cliente"
    idioma: str = "es"


# ------------------------------------------------------------------ P11
class PublicarRed(BaseModel):
    pieza_id: int
    texto_id: int
    programacion: dict[str, Any] = Field(default_factory=dict)
    idioma: str = "es"


# ------------------------------------------------------------------ P16
class ListaBloqueoCrear(BaseModel):
    termino: str = Field(min_length=1, max_length=200)
    tipo: str = Field(default="marca", max_length=30)
    nota: str = ""


class ListaPermitidaCrear(BaseModel):
    termino: str = Field(min_length=1, max_length=200)


class RevisionDecision(BaseModel):
    decision: str = Field(pattern="^(corregir|seguir)$")
    razon: str = ""


# ------------------------------------------------------------------ P15 asistente
class SesionCrear(BaseModel):
    idioma: str = "es"


class MensajeAsistente(BaseModel):
    texto: str = ""
    accion: str = ""  # "" | no_se | aprobar | editar
    idioma: str = "es"
    aprobado_gasto: bool = False


class CandidatosSolicitud(BaseModel):
    aprobado_gasto: bool = False
    idioma: str = "es"


class CandidatoElegir(BaseModel):
    ruta: str = Field(min_length=1)


class CrearMarcaAsistente(BaseModel):
    idioma: str = "es"


# ------------------------------------------------------------------ P16B (Context.dev)
class SemillaImportar(BaseModel):
    contenido: str = Field(min_length=1)


class SemillaEnriquecer(BaseModel):
    limite: int = Field(default=0, ge=0)
    aprobado_gasto: bool = False


class NombreVerificar(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    aprobado_gasto: bool = False
