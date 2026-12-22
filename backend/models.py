"""Modelos ORM de MarcaViva (tablas de P01, punto 3).

Regla P01-5: TODO registro lleva `marca_id`. Ninguna consulta puede leer
datos de otra marca. Los servicios usan el helper `marcar_consulta` para
aislar siempre por `marca_id`.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base
from .dominio import (
    ESTADOS_CONTENIDO,
    ESTADOS_TRABAJO,
    TIPOS_PIEZA,
    UNIDADES_CONSUMO,
    sql_in,
)


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


class Marca(Base):
    __tablename__ = "marca"

    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    idioma: Mapped[str] = mapped_column(String(5), default="es", nullable=False)
    tono_texto: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    paleta: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)
    logo_ruta: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    temas_prohibidos: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    palabras_vetadas: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    creada_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    # P12-4: fecha de aceptacion del consentimiento si el personaje es persona
    # real. Se guarda al marcar la casilla obligatoria (P03).
    consentimiento_fecha: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    personajes: Mapped[list["Personaje"]] = relationship(back_populates="marca")


class Personaje(Base):
    __tablename__ = "personaje"
    __table_args__ = (UniqueConstraint("marca_id", "nombre", name="uq_personaje_marca_nombre"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    nombre: Mapped[str] = mapped_column(String(120), nullable=False)
    # Inmutable (P00-3): el ancla original no se modifica jamas.
    ancla_ruta: Mapped[str] = mapped_column(String(300), nullable=False)
    rasgos_invariables: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)
    prohibiciones: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    vistas_canonicas: Mapped[list[Any] | None] = mapped_column(JSON, default=list)

    marca: Mapped[Marca] = relationship(back_populates="personajes")


class FichaSonora(Base):
    __tablename__ = "ficha_sonora"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    voz: Mapped[str] = mapped_column(String(80), default="", nullable=False)
    jingle_ruta: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    loudness_objetivo: Mapped[float | None] = mapped_column(Float)
    musica_permitida: Mapped[list[Any] | None] = mapped_column(JSON, default=list)


class PerfilEntrega(Base):
    __tablename__ = "perfil_entrega"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    plataforma: Mapped[str] = mapped_column(String(60), nullable=False)
    formato: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    duracion_max: Mapped[int | None] = mapped_column(Integer)
    reglas: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)


class PerfilPreferencias(Base):
    __tablename__ = "perfil_preferencias"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    aprobados: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    rechazados: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    horarios: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    estilo: Mapped[str] = mapped_column(String(120), default="", nullable=False)


class Senal(Base):
    __tablename__ = "senal"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    fuente: Mapped[str] = mapped_column(String(200), nullable=False)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    enlace: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    fecha: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    puntaje: Mapped[float | None] = mapped_column(Float)
    caduca_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Brief(Base):
    __tablename__ = "brief"
    __table_args__ = (
        CheckConstraint(f"estado IN {sql_in(ESTADOS_CONTENIDO)}", name="ck_brief_estado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    # Puede ser vacio si el brief viene del cliente (P01, tabla brief).
    senal_id: Mapped[int | None] = mapped_column(ForeignKey("senal.id"))
    titulo: Mapped[str] = mapped_column(String(200), nullable=False)
    guion: Mapped[str] = mapped_column(Text, default="", nullable=False)
    estado: Mapped[str] = mapped_column(String(30), default="borrador", nullable=False)
    caduca_en: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # P04: idea, porque_encaja y puntaje (JSON editable/legible).
    detalle: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)
    # P09: cuándo entró a una puerta y si ya se le envió el recordatorio.
    puerta_desde: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recordatorio_enviado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Pieza(Base):
    __tablename__ = "pieza"
    __table_args__ = (
        CheckConstraint(f"tipo IN {sql_in(TIPOS_PIEZA)}", name="ck_pieza_tipo"),
        CheckConstraint(f"estado IN {sql_in(ESTADOS_CONTENIDO)}", name="ck_pieza_estado"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    brief_id: Mapped[int | None] = mapped_column(ForeignKey("brief.id"))
    # P06: pieza hija que nace de otra (registro de procedencia).
    pieza_padre_id: Mapped[int | None] = mapped_column(ForeignKey("pieza.id"))
    tipo: Mapped[str] = mapped_column(String(20), nullable=False)
    ruta: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    estado: Mapped[str] = mapped_column(String(30), default="borrador", nullable=False)
    puntaje_consistencia: Mapped[float | None] = mapped_column(Float)
    # P06: clave determinista de variante (imagen:recorte:9x16, video:portada...).
    # Sirve para no regenerar: si ya existe con la misma clave, se reutiliza.
    variante_clave: Mapped[str] = mapped_column(
        String(120), default="", server_default="", nullable=False
    )
    # P06: conversion, plataforma, aspecto, zona_personaje, caja, etc.
    detalle: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)
    # P09: cuándo entró a una puerta y si ya se le envió el recordatorio.
    puerta_desde: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recordatorio_enviado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Toma(Base):
    """Toma de una secuencia producida (P08).

    Cada toma tiene su keyframe, sus puntajes por rasgo (no uno solo), sus
    intentos y su estado. El guion se divide en 4-10 tomas y cada una solo
    REFERENCIA el ancla y las vistas canonicas (nunca redescibe al personaje).
    """

    __tablename__ = "toma"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    pieza_id: Mapped[int] = mapped_column(ForeignKey("pieza.id"), nullable=False, index=True)
    numero: Mapped[int] = mapped_column(Integer, nullable=False)
    escena: Mapped[str] = mapped_column(Text, default="", nullable=False)
    accion: Mapped[str] = mapped_column(String(200), default="", nullable=False)
    encuadre: Mapped[str] = mapped_column(String(60), default="", nullable=False)
    prompt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    keyframe_ruta: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    # "pasa" | "escalada" | "aprobada" | "rechazada"
    estado: Mapped[str] = mapped_column(String(30), default="pasa", nullable=False)
    intentos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    umbral: Mapped[float] = mapped_column(Float, default=0.75, nullable=False)
    # Puntaje por rasgo: {"gorra": 0.9, "expresion": 0.8, ...}
    puntajes: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)
    referencias: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    motivo_escalado: Mapped[str] = mapped_column(String(300), default="", nullable=False)


class PublicacionTexto(Base):
    __tablename__ = "publicacion_texto"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    pieza_id: Mapped[int | None] = mapped_column(ForeignKey("pieza.id"))
    plataforma: Mapped[str] = mapped_column(String(60), nullable=False)
    texto: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hashtags: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    version: Mapped[str] = mapped_column(String(5), default="A", nullable=False)  # A/B
    estado: Mapped[str] = mapped_column(String(30), default="borrador", nullable=False)
    # P05: gancho, cuerpo, cta, hecho_con_ia, hora_sugerida, editado, avisos.
    detalle: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)
    # P09: cuándo entró a una puerta y si ya se le envió el recordatorio.
    puerta_desde: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recordatorio_enviado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Comentario(Base):
    __tablename__ = "comentario"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    plataforma: Mapped[str] = mapped_column(String(60), nullable=False)
    autor: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    texto: Mapped[str] = mapped_column(Text, default="", nullable=False)
    sentimiento: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    borrador_respuesta: Mapped[str] = mapped_column(Text, default="", nullable=False)
    estado: Mapped[str] = mapped_column(String(30), default="nuevo", nullable=False)
    # P07: clasificacion (pregunta/elogio/queja/spam/riesgo), prioridad para la
    # lista ordenada (1=riesgo ... 5=spam), motivo si es riesgo, si el borrador
    # lo sugirio la IA y si el cliente lo edito (aprendizaje de estilo).
    clasificacion: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    prioridad: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    motivo_riesgo: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    marcado_ia: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    editado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    detalle: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=dict)


class Aprobacion(Base):
    __tablename__ = "aprobacion"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    puerta: Mapped[int] = mapped_column(Integer, nullable=False)  # 1/2/3
    objeto_tipo: Mapped[str] = mapped_column(String(60), nullable=False)
    objeto_id: Mapped[int] = mapped_column(Integer, nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    nota: Mapped[str] = mapped_column(Text, default="", nullable=False)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
    usuario: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    # P12-8: que IA participo en generar el objeto aprobado/rechazado
    # (explorador, redactor, productor, reutilizador, asistente_comentarios...).
    ia_participo: Mapped[str] = mapped_column(String(60), default="", nullable=False)


class Trabajo(Base):
    __tablename__ = "trabajo"
    __table_args__ = (
        CheckConstraint(f"estado IN {sql_in(ESTADOS_TRABAJO)}", name="ck_trabajo_estado"),
        UniqueConstraint("marca_id", "idempotencia_clave", name="uq_trabajo_marca_clave"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    tipo: Mapped[str] = mapped_column(String(60), nullable=False)
    estado: Mapped[str] = mapped_column(String(20), default="en_cola", nullable=False)
    intentos: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    costo_estimado: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    costo_real: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    error: Mapped[str] = mapped_column(Text, default="", nullable=False)
    # P02: para pasos de pago real, el usuario debe aprobar antes (P00-6).
    aprobado_para_gasto: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    # Si se repite, no se cobra dos veces (P01, punto 6).
    idempotencia_clave: Mapped[str] = mapped_column(String(200), default="", nullable=False)


class Consumo(Base):
    __tablename__ = "consumo"
    __table_args__ = (
        CheckConstraint(f"unidad IN {sql_in(UNIDADES_CONSUMO)}", name="ck_consumo_unidad"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    proveedor: Mapped[str] = mapped_column(String(80), nullable=False)
    unidad: Mapped[str] = mapped_column(String(20), nullable=False)
    cantidad: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    costo: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class CuentaRed(Base):
    __tablename__ = "cuenta_red"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    red: Mapped[str] = mapped_column(String(60), nullable=False)
    # En V1 siempre "no_conectada" (P01, tabla cuenta_red).
    estado: Mapped[str] = mapped_column(String(30), default="no_conectada", nullable=False)
    # Vacio en V1; en V2 va cifrado. Nunca texto plano.
    token_cifrado: Mapped[str] = mapped_column(String(500), default="", nullable=False)


class Historial(Base):
    """Historial legible de decisiones del orquestador (P09).

    Cada decision del director se registra en una linea como
    "Explorador encontro 4 ideas" o "Puerta 1 aprobo 2". No reemplaza a
    `aprobacion` (que guarda el detalle estructurado), sino que da la vista
    cronologica que el cliente puede leer.
    """

    __tablename__ = "historial"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    linea: Mapped[str] = mapped_column(Text, default="", nullable=False)
    fecha: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)


class Paquete(Base):
    """Paquete exportado (V1): carpeta con pieza, texto, hashtags y hora.

    No se publica en redes; solo se entrega al cliente para que copie el
    texto y descargue el archivo (P09, Entregas en V1).
    """

    __tablename__ = "paquete"

    id: Mapped[int] = mapped_column(primary_key=True)
    marca_id: Mapped[int] = mapped_column(ForeignKey("marca.id"), nullable=False, index=True)
    publicacion_id: Mapped[int | None] = mapped_column(ForeignKey("publicacion_texto.id"))
    pieza_id: Mapped[int | None] = mapped_column(ForeignKey("pieza.id"))
    ruta: Mapped[str] = mapped_column(String(300), default="", nullable=False)
    texto: Mapped[str] = mapped_column(Text, default="", nullable=False)
    hashtags: Mapped[list[Any] | None] = mapped_column(JSON, default=list)
    hora_sugerida: Mapped[str] = mapped_column(String(20), default="", nullable=False)
    creado_en: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_ahora)
