"""Servidor FastAPI de MarcaViva.

P01: esqueleto del servidor, lectura de configuracion y tablas. Sin IAs.
Ruta de salud: GET /api/salud.
"""

from __future__ import annotations

import base64
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request
from sqlalchemy.orm import Session

from .config import get_config
from .database import get_db, init_db
from .gobernador import Gobernador
from .models import Aprobacion, Brief, Comentario, Consumo, Historial, Marca, Paquete, Pieza, PublicacionTexto, Senal, Toma, Trabajo
from .schemas import (
    AnclaSubir,
    AnimarVideo,
    AprobarComentario,
    AprobarLote,
    AprobarPieza,
    AprobarPublicacion,
    AprobarToma,
    AsistidaTexto,
    CandidatosSolicitud,
    CandidatoElegir,
    ChatMensajeCrear,
    ComentarioEntrada,
    ComentariosCsv,
    ComentariosIngesta,
    ConsumoSalida,
    CrearMarcaAsistente,
    DescartarComentario,
    EditarComentario,
    EditarPublicacion,
    ExplorarTendencias,
    FichaUpdate,
    ListaBloqueoCrear,
    ListaPermitidaCrear,
    MarcaCompletaCrear,
    MarcaCrear,
    MarcaSalida,
    MensajeAsistente,
    PasoCrear,
    PasoSalida,
    PeticionOrquestar,
    ProducirBrief,
    CarpetaAbrir,
    CarpetaAjuste,
    CalendarioEventoIn,
    ProyectoCrear,
    ProyectoDuplicar,
    ProyectoReferencias,
    GuiaFilaAgregar,
    GuiaFilaEditar,
    GuiaFilaMover,
    FormularioAyuda,
    FormularioBorrador,
    FormularioIn,
    GuiaIdea,
    GuiaLista,
    GuiaListaAprobar,
    GuiaParteGenerar,
    GuiaPlan,
    GuiaRespuesta,
    GuiaRetroceder,
    PublicarRed,
    RechazarBrief,
    RechazarPuerta,
    Redactar,
    RespuestaRegistroTrabajo,
    ReutilizarPlataformas,
    RevisionDecision,
    SaludSalida,
    SemillaEnriquecer,
    SemillaImportar,
    SesionCrear,
    NombreVerificar,
    TrabajoCrear,
    TrabajoSalida,
    TomaEditar,
    VistaAprobar,
)
from .agentes.comentarios import AsistenteComentarios
from .agentes.explorador import ExploradorTendencias
from .agentes.orquestador import Orquestador
from .agentes.produccion import Produccion
from .agentes.redactor import RedactorDiario
from .agentes.reutilizador import Reutilizador
from .servicios.aislamiento import contar_por_marca, por_marca
from .servicios.boveda import (
    aprobar_vista,
    archivo_ancla,
    generar_brand_kit,
    generar_vistas,
    guardar_ancla,
    guardar_ficha_personaje,
    hash_ancla,
    leer_brand_kit,
    leer_ficha_personaje,
)
from .servicios.marca_completa import crear_marca_completa
from .servicios.pasos import ejecutar_paso
from .servicios.puertas import MOTIVOS_RAPIDOS, Puertas
from .servicios.trabajos import ErrorDeDominio, registrar_trabajo


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """Crea las tablas al levantar. No llama a ninguna IA (P01)."""
    init_db()
    yield


app = FastAPI(
    title="MarcaViva",
    version="0.1.0",
    description="Panel web con orquestador y agentes de IA para publicidad y redes.",
    lifespan=_lifespan,
)


@app.get("/api/salud", response_model=SaludSalida)
def salud() -> SaludSalida:
    """Ruta de salud (P01, punto 1). Incluye el modo simulado efectivo."""
    cfg = get_config()
    return SaludSalida(
        estado="ok",
        modo_simulado=cfg.modo_simulado,
        avisos=list(cfg.avisos),
    )


@app.post("/api/marcas", response_model=MarcaSalida, status_code=201)
def crear_marca(datos: MarcaCrear, db: Session = Depends(get_db)) -> Marca:
    marca = Marca(**datos.model_dump())
    db.add(marca)
    db.commit()
    db.refresh(marca)
    return marca


@app.get("/api/marcas", response_model=list[MarcaSalida])
def listar_marcas(db: Session = Depends(get_db)) -> list[Marca]:
    return db.query(Marca).order_by(Marca.id).all()


@app.get("/api/marcas/{marca_id}", response_model=MarcaSalida)
def obtener_marca(marca_id: int, db: Session = Depends(get_db)) -> Marca:
    marca = db.get(Marca, marca_id)
    if marca is None:
        raise HTTPException(status_code=404, detail="Marca no encontrada")
    return marca


@app.post("/api/trabajos", response_model=RespuestaRegistroTrabajo, status_code=201)
def encolar_trabajo(datos: TrabajoCrear, db: Session = Depends(get_db)) -> RespuestaRegistroTrabajo:
    """Encola un trabajo con idempotencia por clave (P01, punto 6).

    Si la clave se repite no se crea un segundo consumo.
    """
    if db.get(Marca, datos.marca_id) is None:
        raise HTTPException(status_code=404, detail="Marca no encontrada")
    try:
        resultado = registrar_trabajo(
            db,
            marca_id=datos.marca_id,
            tipo=datos.tipo,
            idempotencia_clave=datos.idempotencia_clave,
            costo_estimado=datos.costo_estimado,
            aprobado_para_gasto=datos.aprobado_para_gasto,
        )
        db.commit()
    except ErrorDeDominio as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if resultado.creado:
        mensaje = "Trabajo encolado."
    else:
        mensaje = "Trabajo ya existente con esa clave: no se cobro de nuevo."

    return RespuestaRegistroTrabajo(
        trabajo=TrabajoSalida.model_validate(resultado.trabajo),
        creado=resultado.creado,
        mensaje=mensaje,
    )


@app.get("/api/marcas/{marca_id}/trabajos", response_model=list[TrabajoSalida])
def listar_trabajos(marca_id: int, db: Session = Depends(get_db)) -> list[Trabajo]:
    """Solo los trabajos de esa marca (aislamiento, P01-5)."""
    _asegurar_marca(db, marca_id)
    return list(db.scalars(por_marca(Trabajo, marca_id)).all())


@app.get("/api/marcas/{marca_id}/consumos", response_model=list[ConsumoSalida])
def listar_consumos(marca_id: int, db: Session = Depends(get_db)) -> list[Consumo]:
    """Solo los consumos de esa marca (aislamiento, P01-5)."""
    _asegurar_marca(db, marca_id)
    return list(db.scalars(por_marca(Consumo, marca_id)).all())


@app.post("/api/marcas/{marca_id}/pasos", response_model=PasoSalida)
def correr_paso(marca_id: int, datos: PasoCrear, db: Session = Depends(get_db)):
    """Ejecuta un paso de produccion respetando el gobernador (P02).

    En modo simulado corre con costo 0. Si el gobernador bloquea, devuelve
    `ok=false` con el mensaje fijo (ES/EN) y el trabajo pasa a `escalado`.
    """
    _asegurar_marca(db, marca_id)
    if datos.trabajo_id is not None and db.get(Trabajo, datos.trabajo_id) is None:
        raise HTTPException(status_code=404, detail="Trabajo no encontrado")
    resultado = ejecutar_paso(
        db,
        marca_id=marca_id,
        tipo=datos.tipo,
        aprobado_para_gasto=datos.aprobado_para_gasto,
        idioma=datos.idioma,
        trabajo_id=datos.trabajo_id,
        **datos.kwargs,
    )
    return PasoSalida(
        ok=resultado.ok,
        proveedor=resultado.proveedor,
        costo=resultado.costo,
        error_legible=resultado.error_legible,
        datos=resultado.datos,
    )


@app.get("/api/marcas/{marca_id}/gobernador")
def estado_gobernador(marca_id: int, db: Session = Depends(get_db)) -> dict[str, object]:
    """Vista del gobernador: creditos de video, creditos totales y gasto del dia."""
    _asegurar_marca(db, marca_id)
    gobernador = Gobernador(db)
    return {
        "video_restantes": gobernador.video_restantes(marca_id),
        "video_creditos_max": gobernador.config.settings.video_creditos_max,
        "creditos_max_totales": gobernador.config.settings.creditos_max_totales,
        "creditos_restantes": round(gobernador.creditos_restantes(), 2),
        "creditos_usados": round(gobernador.creditos_usados(), 2),
        "gasto_hoy": round(gobernador.gasto_hoy(marca_id), 4),
    }


# ------------------------------------------------------------------ P03
def _decodificar_base64(valor: str) -> bytes:
    try:
        return base64.b64decode(valor, validate=True)
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Dato base64 invalido.") from exc


@app.post("/api/marcas/completa", status_code=201)
def crear_marca_asistida(datos: MarcaCompletaCrear, db: Session = Depends(get_db)):
    """Asistente completo "Crear marca" (P03) en modo simulado."""
    try:
        resultado = crear_marca_completa(
            db,
            nombre=datos.nombre,
            idioma=datos.idioma,
            tono_texto=datos.tono_texto,
            temas_prohibidos=datos.temas_prohibidos,
            palabras_vetadas=datos.palabras_vetadas,
            paleta=datos.paleta,
            logo_bytes=_decodificar_base64(datos.logo_base64) if datos.logo_base64 else None,
            logo_nombre=datos.logo_nombre,
            ancla_bytes=_decodificar_base64(datos.ancla_base64),
            ancla_nombre=datos.ancla_nombre,
            es_persona_real=datos.es_persona_real,
            tiene_permiso_escrito=datos.tiene_permiso_escrito,
            rasgos_invariables=datos.rasgos_invariables,
            prohibiciones=datos.prohibiciones,
            nombre_personaje=datos.nombre_personaje,
            voz=datos.voz,
            plataformas=datos.plataformas,
        )
    except ErrorDeDominio as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return {
        "marca_id": resultado["marca_id"],
        "ficha_personaje": resultado["ficha_personaje"],
        "brand_kit": resultado["brand_kit"],
        "vistas": resultado["vistas"],
    }


@app.post("/api/marcas/{marca_id}/boveda/ancla")
def subir_ancla(marca_id: int, datos: AnclaSubir, db: Session = Depends(get_db)):
    """Guarda el ancla del personaje (inmutable). Exige permiso si es persona real."""
    _asegurar_marca(db, marca_id)
    resultado = guardar_ancla(
        marca_id,
        _decodificar_base64(datos.datos_base64),
        datos.nombre,
        es_persona_real=datos.es_persona_real,
        tiene_permiso_escrito=datos.tiene_permiso_escrito,
        idioma=datos.idioma,
    )
    if not resultado.ok:
        raise HTTPException(status_code=409, detail=resultado.error_legible)
    if datos.es_persona_real and datos.tiene_permiso_escrito:
        from .servicios.boveda import registrar_consentimiento

        registrar_consentimiento(db, marca_id)
    return resultado.datos


@app.get("/api/marcas/{marca_id}/boveda/ancla")
def info_ancla(marca_id: int, db: Session = Depends(get_db)):
    _asegurar_marca(db, marca_id)
    ruta = archivo_ancla(marca_id)
    return {
        "existe": ruta is not None,
        "ruta": str(ruta) if ruta else None,
        "hash": hash_ancla(marca_id),
    }


@app.post("/api/marcas/{marca_id}/vistas")
def generar_vistas_canonicas(marca_id: int, db: Session = Depends(get_db)):
    """Genera candidatas a vista canonica (quedan esperando la Puerta 2)."""
    _asegurar_marca(db, marca_id)
    resultados = generar_vistas(marca_id)
    salida = {k: {"ok": v.ok, "error_legible": v.error_legible, **v.datos} for k, v in resultados.items()}
    return salida


@app.post("/api/marcas/{marca_id}/vistas/{tipo}/aprobar")
def aprobar_vista_canonica(
    marca_id: int, tipo: str, datos: VistaAprobar, db: Session = Depends(get_db)
):
    """Puerta 2: el usuario aprueba o rechaza una vista canonica."""
    _asegurar_marca(db, marca_id)
    resultado = aprobar_vista(
        db, marca_id, tipo, datos.decision, usuario=datos.usuario, nota=datos.nota, idioma=datos.idioma
    )
    if not resultado.ok:
        raise HTTPException(status_code=409, detail=resultado.error_legible)
    return resultado.datos


@app.get("/api/marcas/{marca_id}/ficha_sonora")
def obtener_ficha_sonora(marca_id: int, db: Session = Depends(get_db)):
    """Voz de la Ficha Sonora de la marca (para el formulario P22)."""
    from .models import FichaSonora

    ficha = db.query(FichaSonora).filter_by(marca_id=marca_id).first()
    return {
        "voz": getattr(ficha, "voz", "") if ficha else "",
        "idioma": getattr(ficha, "idioma", "") if ficha else "",
    }


@app.get("/api/marcas/{marca_id}/ficha_personaje")
def obtener_ficha_personaje(marca_id: int, db: Session = Depends(get_db)):
    _asegurar_marca(db, marca_id)
    ficha = leer_ficha_personaje(marca_id)
    if ficha is None:
        raise HTTPException(status_code=404, detail="Ficha de personaje no encontrada.")
    return ficha


@app.put("/api/marcas/{marca_id}/ficha_personaje")
def editar_ficha_personaje(marca_id: int, datos: FichaUpdate, db: Session = Depends(get_db)):
    """Edita/importa la ficha (P03: Exportar/Importar ficha)."""
    _asegurar_marca(db, marca_id)
    guardada = guardar_ficha_personaje(marca_id, datos.datos)
    return guardada


@app.get("/api/marcas/{marca_id}/brand_kit")
def obtener_brand_kit(marca_id: int, db: Session = Depends(get_db)):
    _asegurar_marca(db, marca_id)
    kit = leer_brand_kit(marca_id)
    if kit is None:
        marca = db.get(Marca, marca_id)
        if marca is None:
            raise HTTPException(status_code=404, detail="Marca no encontrada.")
        kit = generar_brand_kit(db, marca)
    return kit


# ------------------------------------------------------------------ P04
def _brief_salida(brief: Brief, db: Session) -> dict:
    senal = db.get(Senal, brief.senal_id) if brief.senal_id else None
    return {
        "id": brief.id,
        "titulo": brief.titulo,
        "guion": brief.guion,
        "estado": brief.estado,
        "caduca_en": brief.caduca_en.isoformat() if brief.caduca_en else None,
        "detalle": brief.detalle or {},
        "senal": {
            "id": senal.id,
            "fuente": senal.fuente,
            "enlace": senal.enlace,
            "fecha": senal.fecha.isoformat() if senal.fecha else None,
            "puntaje": senal.puntaje,
        }
        if senal is not None
        else None,
    }


@app.post("/api/marcas/{marca_id}/tendencias/explorar")
def explorar_tendencias(marca_id: int, datos: ExplorarTendencias, db: Session = Depends(get_db)):
    """Busca tendencias y deja los briefs en la Puerta 1 (P04)."""
    _asegurar_marca(db, marca_id)
    explorador = ExploradorTendencias(db)
    resultado = explorador.explorar(
        marca_id, pais=datos.pais, top=datos.top, idioma=datos.idioma
    )
    salida = [_brief_salida(b, db) for b in resultado.briefs]
    return {
        "resumen": resultado.resumen,
        "clave": resultado.clave,
        "total_senales": resultado.total_senales,
        "descartadas": resultado.descartadas,
        "briefs": salida,
    }


@app.post("/api/marcas/{marca_id}/tendencias/asistida")
def explorar_asistida(marca_id: int, datos: AsistidaTexto, db: Session = Depends(get_db)):
    """Fase 2 asistida: analiza solo lo que el usuario pego (P04-11)."""
    _asegurar_marca(db, marca_id)
    explorador = ExploradorTendencias(db)
    resultado = explorador.explorar_asistida(
        marca_id, texto=datos.texto, pais=datos.pais, top=datos.top, idioma=datos.idioma
    )
    salida = [_brief_salida(b, db) for b in resultado.briefs]
    return {
        "resumen": resultado.resumen,
        "clave": resultado.clave,
        "briefs": salida,
    }


@app.get("/api/marcas/{marca_id}/tendencias/briefs")
def listar_briefs(marca_id: int, estado: str = "", db: Session = Depends(get_db)):
    """Briefs de la marca, opcionalmente filtrados por estado."""
    _asegurar_marca(db, marca_id)
    consulta = db.query(Brief).filter(Brief.marca_id == marca_id)
    if estado:
        consulta = consulta.filter(Brief.estado == estado)
    consulta = consulta.order_by(Brief.id)
    return [_brief_salida(b, db) for b in consulta.all()]


@app.post("/api/marcas/{marca_id}/tendencias/briefs/{brief_id}/rechazar")
def rechazar_brief(marca_id: int, brief_id: int, datos: RechazarBrief, db: Session = Depends(get_db)):
    """El cliente rechaza un brief: se guarda el motivo (P04-9)."""
    _asegurar_marca(db, marca_id)
    explorador = ExploradorTendencias(db)
    ok = explorador.rechazar_brief(marca_id, brief_id, motivo=datos.motivo)
    if not ok:
        raise HTTPException(status_code=404, detail="Brief no encontrado para esta marca.")
    return {"ok": True}


@app.post("/api/marcas/{marca_id}/tendencias/vencidos")
def expirar_briefs(marca_id: int, db: Session = Depends(get_db)):
    """Expira los briefs vencidos de la Puerta 1 (P04-7)."""
    _asegurar_marca(db, marca_id)
    n = ExploradorTendencias(db).expirar_vencidos(marca_id)
    return {"caducados": n}


# ------------------------------------------------------------------ P05
def _publicacion_salida(pub: PublicacionTexto) -> dict:
    return {
        "id": pub.id,
        "plataforma": pub.plataforma,
        "texto": pub.texto,
        "hashtags": pub.hashtags or [],
        "version": pub.version,
        "estado": pub.estado,
        "pieza_id": pub.pieza_id,
        "detalle": pub.detalle or {},
    }


@app.post("/api/marcas/{marca_id}/redactar")
def redactar_publicaciones(marca_id: int, datos: Redactar, db: Session = Depends(get_db)):
    """Genera versiones A/B por plataforma y las deja en la Puerta 3 (P05)."""
    _asegurar_marca(db, marca_id)
    try:
        resultado = RedactorDiario(db).redactar(
            marca_id,
            datos.plataformas,
            brief_id=datos.brief_id,
            tema_libre=datos.tema_libre,
            idioma=datos.idioma,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "resumen": resultado.resumen,
        "avisos": resultado.avisos,
        "publicaciones": [_publicacion_salida(p) for p in resultado.publicaciones],
    }


@app.get("/api/marcas/{marca_id}/publicaciones")
def listar_publicaciones(marca_id: int, estado: str = "", version: str = "", db: Session = Depends(get_db)):
    _asegurar_marca(db, marca_id)
    consulta = db.query(PublicacionTexto).filter(PublicacionTexto.marca_id == marca_id)
    if estado:
        consulta = consulta.filter(PublicacionTexto.estado == estado)
    if version:
        consulta = consulta.filter(PublicacionTexto.version == version)
    consulta = consulta.order_by(PublicacionTexto.id)
    return [_publicacion_salida(p) for p in consulta.all()]


@app.post("/api/marcas/{marca_id}/publicaciones/{pub_id}/aprobar")
def aprobar_publicacion(marca_id: int, pub_id: int, datos: AprobarPublicacion, db: Session = Depends(get_db)):
    """Puerta 3: el cliente elige A o B y aprueba (P05-8)."""
    _asegurar_marca(db, marca_id)
    ok = RedactorDiario(db).aprobar_version(
        marca_id, pub_id, version=datos.version, editado=datos.editado, usuario=datos.usuario
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Publicacion no encontrada o ya no esta en Puerta 3.")
    return {"ok": True, "estado": "aprobado"}


@app.put("/api/marcas/{marca_id}/publicaciones/{pub_id}")
def editar_publicacion(marca_id: int, pub_id: int, datos: EditarPublicacion, db: Session = Depends(get_db)):
    """El cliente edita el texto; queda registrado (aprendizaje de tono)."""
    _asegurar_marca(db, marca_id)
    ok = RedactorDiario(db).editar(marca_id, pub_id, datos.texto, datos.hashtags)
    if not ok:
        raise HTTPException(status_code=404, detail="Publicacion no encontrada.")
    return _publicacion_salida(db.get(PublicacionTexto, pub_id))


# ------------------------------------------------------------------ P06
def _pieza_salida(pieza: Pieza, db: Session) -> dict:
    padre = db.get(Pieza, pieza.pieza_padre_id) if pieza.pieza_padre_id else None
    return {
        "id": pieza.id,
        "pieza_padre_id": pieza.pieza_padre_id,
        "tipo": pieza.tipo,
        "ruta": pieza.ruta,
        "estado": pieza.estado,
        "puntaje_consistencia": pieza.puntaje_consistencia,
        "variante_clave": pieza.variante_clave,
        "detalle": pieza.detalle or {},
        "padre": {"id": padre.id, "tipo": padre.tipo} if padre else None,
    }


@app.post("/api/marcas/{marca_id}/piezas/{pieza_id}/reutilizar")
def reutilizar_pieza(
    marca_id: int, pieza_id: int, datos: ReutilizarPlataformas, db: Session = Depends(get_db)
):
    """Convierte una pieza aprobada en variantes sin gastar (P06)."""
    _asegurar_marca(db, marca_id)
    try:
        resultado = Reutilizador(db).reutilizar(
            marca_id, pieza_id, datos.plataformas, idioma=datos.idioma
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "resumen": resultado.resumen,
        "avisos": resultado.avisos,
        "creadas": resultado.creadas,
        "reutilizadas": resultado.reutilizadas,
        "variantes": [_pieza_salida(p, db) for p in resultado.variantes],
    }


@app.get("/api/marcas/{marca_id}/piezas")
def listar_piezas(marca_id: int, estado: str = "", tipo: str = "", db: Session = Depends(get_db)):
    """Piezas de la marca, opcionalmente filtradas (P06, biblioteca)."""
    _asegurar_marca(db, marca_id)
    consulta = db.query(Pieza).filter(Pieza.marca_id == marca_id)
    if estado:
        consulta = consulta.filter(Pieza.estado == estado)
    if tipo:
        consulta = consulta.filter(Pieza.tipo == tipo)
    consulta = consulta.order_by(Pieza.id)
    return [_pieza_salida(p, db) for p in consulta.all()]


@app.get("/api/marcas/{marca_id}/piezas/{pieza_id}/variantes")
def listar_variantes(marca_id: int, pieza_id: int, db: Session = Depends(get_db)):
    """Hijas de una pieza (registro de procedencia, P06-4)."""
    _asegurar_marca(db, marca_id)
    if db.get(Pieza, pieza_id) is None:
        raise HTTPException(status_code=404, detail="Pieza no encontrada.")
    hijas = db.query(Pieza).filter(
        Pieza.marca_id == marca_id, Pieza.pieza_padre_id == pieza_id
    ).order_by(Pieza.id).all()
    return [_pieza_salida(p, db) for p in hijas]


@app.post("/api/marcas/{marca_id}/piezas/{pieza_id}/aprobar")
def aprobar_pieza(
    marca_id: int, pieza_id: int, datos: AprobarPieza, db: Session = Depends(get_db)
):
    """Puerta 2 en lote: el cliente aprueba o rechaza una variante (P06-5)."""
    _asegurar_marca(db, marca_id)
    pieza = db.get(Pieza, pieza_id)
    if pieza is None or pieza.marca_id != marca_id:
        raise HTTPException(status_code=404, detail="Pieza no encontrada.")
    pieza.estado = "aprobado" if datos.decision == "aprobado" else "rechazado"
    db.add(
        Aprobacion(
            marca_id=marca_id,
            puerta=2,
            objeto_tipo="pieza",
            objeto_id=pieza_id,
            decision=datos.decision,
            nota=datos.nota or pieza.tipo,
            usuario="local",
        )
    )
    db.commit()
    return _pieza_salida(db.get(Pieza, pieza_id), db)


# ------------------------------------------------------------------ P07
def _comentario_salida(c: Comentario) -> dict:
    return {
        "id": c.id,
        "plataforma": c.plataforma,
        "autor": c.autor,
        "texto": c.texto,
        "clasificacion": c.clasificacion,
        "prioridad": c.prioridad,
        "motivo_riesgo": c.motivo_riesgo,
        "borrador_respuesta": c.borrador_respuesta,
        "estado": c.estado,
        "marcado_ia": c.marcado_ia,
        "editado": c.editado,
        "detalle": c.detalle or {},
    }


@app.post("/api/marcas/{marca_id}/comentarios")
def ingestar_comentarios(
    marca_id: int, datos: ComentariosIngesta, db: Session = Depends(get_db)
):
    """V1: el cliente pega comentarios y el asistente los clasifica (P07)."""
    _asegurar_marca(db, marca_id)
    try:
        guardados = AsistenteComentarios(db).ingestar(
            marca_id,
            [c.model_dump() for c in datos.comentarios],
            idioma=datos.idioma,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"resumen": f"{len(guardados)} comentarios clasificados.",
            "comentarios": [_comentario_salida(c) for c in guardados]}


@app.post("/api/marcas/{marca_id}/comentarios/csv")
def cargar_comentarios_csv(
    marca_id: int, datos: ComentariosCsv, db: Session = Depends(get_db)
):
    """V1: subir un CSV de comentarios (texto, autor, plataforma, publicacion)."""
    _asegurar_marca(db, marca_id)
    # P12-2: limite de tamano del CSV subido.
    from .idiomas import t as _t

    if len(datos.contenido.encode("utf-8")) > get_config().settings.csv_max_bytes:
        raise HTTPException(status_code=422, detail=_t("archivo_muy_grande", datos.idioma))
    try:
        guardados = AsistenteComentarios(db).cargar_csv(
            marca_id, datos.contenido, idioma=datos.idioma
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not guardados:
        raise HTTPException(status_code=422, detail=_t("csv_vacio_o_invalido", datos.idioma))
    return {"resumen": f"{len(guardados)} comentarios clasificados.",
            "comentarios": [_comentario_salida(c) for c in guardados]}


@app.post("/api/marcas/{marca_id}/comentarios/demo")
def cargar_comentarios_demo(marca_id: int, idioma: str = "es", db: Session = Depends(get_db)):
    """Carga los 10 comentarios de ejemplo (modo simulado, P07)."""
    _asegurar_marca(db, marca_id)
    try:
        guardados = AsistenteComentarios(db).cargar_demo(marca_id, idioma)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"resumen": f"{len(guardados)} comentarios clasificados.",
            "comentarios": [_comentario_salida(c) for c in guardados]}


@app.get("/api/marcas/{marca_id}/comentarios")
def listar_comentarios(
    marca_id: int, estado: str = "", clasificacion: str = "", db: Session = Depends(get_db)
):
    """Lista ordenada por prioridad (riesgo, queja, pregunta, elogio, spam)."""
    _asegurar_marca(db, marca_id)
    comentarios = AsistenteComentarios(db).listar(marca_id, estado, clasificacion)
    return [_comentario_salida(c) for c in comentarios]


@app.post("/api/marcas/{marca_id}/comentarios/{comentario_id}/aprobar")
def aprobar_comentario(
    marca_id: int, comentario_id: int, datos: AprobarComentario, db: Session = Depends(get_db)
):
    """V1: aprobar = copiar al portapapeles (P07-8)."""
    _asegurar_marca(db, marca_id)
    ok, mensaje = AsistenteComentarios(db).aprobar(
        marca_id, comentario_id, usuario=datos.usuario, idioma=datos.idioma
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Comentario no encontrado o sin borrador.")
    return {"ok": True, "mensaje": mensaje}


@app.put("/api/marcas/{marca_id}/comentarios/{comentario_id}")
def editar_comentario(
    marca_id: int, comentario_id: int, datos: EditarComentario, db: Session = Depends(get_db)
):
    """El cliente edita la respuesta; queda registrado (aprendizaje, P07-9)."""
    _asegurar_marca(db, marca_id)
    ok = AsistenteComentarios(db).editar(marca_id, comentario_id, datos.texto)
    if not ok:
        raise HTTPException(status_code=404, detail="Comentario no encontrado.")
    return _comentario_salida(db.get(Comentario, comentario_id))


@app.post("/api/marcas/{marca_id}/comentarios/{comentario_id}/descartar")
def descartar_comentario(
    marca_id: int, comentario_id: int, datos: DescartarComentario, db: Session = Depends(get_db)
):
    _asegurar_marca(db, marca_id)
    ok = AsistenteComentarios(db).descartar(
        marca_id, comentario_id, motivo=datos.motivo, idioma=datos.idioma
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Comentario no encontrado.")
    return {"ok": True, "estado": "descartado"}


@app.post("/api/marcas/{marca_id}/comentarios/{comentario_id}/ocultar")
def ocultar_comentario(marca_id: int, comentario_id: int, db: Session = Depends(get_db)):
    """Sugerencia de ocultar un comentario spam (P07-5)."""
    _asegurar_marca(db, marca_id)
    ok = AsistenteComentarios(db).ocultar(marca_id, comentario_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Comentario no encontrado.")
    return {"ok": True, "estado": "ocultar"}


# ------------------------------------------------------------------ P08
def _toma_salida(toma: Toma) -> dict:
    return {
        "id": toma.id,
        "numero": toma.numero,
        "escena": toma.escena,
        "accion": toma.accion,
        "encuadre": toma.encuadre,
        "texto": toma.texto,
        "duracion": toma.duracion,
        "keyframe_ruta": toma.keyframe_ruta,
        "keyframe_final_ruta": toma.keyframe_final_ruta,
        "continuidad": toma.continuidad,
        "continuidad_detalle": toma.continuidad_detalle or {},
        "estado": toma.estado,
        "intentos": toma.intentos,
        "umbral": toma.umbral,
        "puntajes": toma.puntajes or {},
        "referencias": toma.referencias or [],
        "motivo_escalado": toma.motivo_escalado,
    }


@app.post("/api/marcas/{marca_id}/produccion")
def producir_secuencia(marca_id: int, datos: ProducirBrief, db: Session = Depends(get_db)):
    """Brief aprobado -> secuencia de keyframes en Puerta 2 (P08)."""
    _asegurar_marca(db, marca_id)
    try:
        resultado = Produccion(db).producir(
            marca_id, datos.brief_id, umbral=datos.umbral,
            plataforma=datos.plataforma, idioma=datos.idioma
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "resumen": resultado.resumen,
        "avisos": resultado.avisos,
        "secuencia_id": resultado.secuencia.id if resultado.secuencia else None,
        "secuencia": _pieza_salida(resultado.secuencia, db) if resultado.secuencia else None,
        "tomas": [_toma_salida(to) for to in resultado.tomas],
        "escaladas": [_toma_salida(to) for to in resultado.escaladas],
    }


@app.get("/api/marcas/{marca_id}/piezas/{pieza_id}/tomas")
def listar_tomas(marca_id: int, pieza_id: int, db: Session = Depends(get_db)):
    """Tomas de una secuencia (P08)."""
    _asegurar_marca(db, marca_id)
    tomas = db.query(Toma).filter(
        Toma.marca_id == marca_id, Toma.pieza_id == pieza_id
    ).order_by(Toma.numero).all()
    return [_toma_salida(to) for to in tomas]


@app.post("/api/marcas/{marca_id}/piezas/{pieza_id}/tomas/{toma_id}/aprobar")
def aprobar_toma(marca_id: int, pieza_id: int, toma_id: int, datos: AprobarToma, db: Session = Depends(get_db)):
    """Puerta 2: el cliente aprueba o pide cambio de una toma (P08-6)."""
    _asegurar_marca(db, marca_id)
    ok = Produccion(db).aprobar_toma(marca_id, toma_id, datos.decision)
    if not ok:
        raise HTTPException(status_code=404, detail="Toma no encontrada.")
    return _toma_salida(db.get(Toma, toma_id))


@app.patch("/api/marcas/{marca_id}/piezas/{pieza_id}/tomas/{toma_id}")
def editar_toma(
    marca_id: int, pieza_id: int, toma_id: int, datos: TomaEditar, db: Session = Depends(get_db)
):
    """Edita una toma de la lista editable (P17 Tarea 2): texto s-s, duracion."""
    _asegurar_marca(db, marca_id)
    toma = db.get(Toma, toma_id)
    if toma is None or toma.marca_id != marca_id or toma.pieza_id != pieza_id:
        raise HTTPException(status_code=404, detail="Toma no encontrada.")
    if datos.texto:
        toma.texto = datos.texto.strip()
    if datos.duracion > 0:
        # Nunca mas de VIDEO_SEGUNDOS_MAX_TOMA (P08 reglas de toma).
        toma.duracion = min(datos.duracion, float(get_config().settings.video_segundos_max_toma))
    if datos.accion:
        toma.accion = datos.accion.strip()
    if datos.encuadre:
        toma.encuadre = datos.encuadre.strip()
    db.commit()
    db.refresh(toma)
    return _toma_salida(toma)


@app.post("/api/marcas/{marca_id}/piezas/{pieza_id}/animar")
def animar_secuencia(
    marca_id: int, pieza_id: int, datos: AnimarVideo, db: Session = Depends(get_db)
):
    """Anima la secuencia aprobada a video (gratis o IA) y va a Puerta 3."""
    _asegurar_marca(db, marca_id)
    try:
        resultado = Produccion(db).animar(
            marca_id, pieza_id,
            modo=datos.modo,
            aprobado_para_gasto=datos.aprobado_para_gasto,
            idioma=datos.idioma,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not resultado.get("ok"):
        return {"ok": False, "error_legible": resultado.get("error_legible", ""),
                **resultado.get("datos", {})}
    video = db.get(Pieza, resultado["pieza_id"])
    return {
        "ok": True,
        "video": _pieza_salida(video, db),
        "costo": resultado.get("costo", 0.0),
        "creditos_usados": resultado.get("creditos_usados", 0),
        "contador_video": resultado.get("contador_video", ""),
        "resumen": resultado.get("resumen", ""),
    }


# ------------------------------------------------------------------ P09
@app.post("/api/marcas/{marca_id}/orquestador/plan")
def plan_orquestador(marca_id: int, datos: PeticionOrquestar, db: Session = Depends(get_db)):
    """Arma la lista de pasos con presupuesto (no ejecuta nada)."""
    _asegurar_marca(db, marca_id)
    return Orquestador(db).plan(marca_id, datos.model_dump(), idioma=datos.idioma)


@app.post("/api/marcas/{marca_id}/orquestador")
def dirigir_orquestador(marca_id: int, datos: PeticionOrquestar, db: Session = Depends(get_db)):
    """Dirige el flujo: corre lo que puede y se detiene en las puertas."""
    _asegurar_marca(db, marca_id)
    try:
        resultado = Orquestador(db).dirigir(marca_id, datos.model_dump(), idioma=datos.idioma)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return resultado


@app.get("/api/marcas/{marca_id}/puertas/motivos")
def motivos_rechazo(marca_id: int, db: Session = Depends(get_db)):
    """Botones rapidos de rechazo (P09)."""
    _asegurar_marca(db, marca_id)
    return {"motivos": list(MOTIVOS_RAPIDOS)}


@app.get("/api/marcas/{marca_id}/puertas/{puerta}")
def ver_puerta(marca_id: int, puerta: int, idioma: str = "es", db: Session = Depends(get_db)):
    """Lo que espera decision en una puerta (bandeja/tira/tarjeta)."""
    _asegurar_marca(db, marca_id)
    try:
        return Puertas(db).pendientes(marca_id, puerta, idioma=idioma)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/marcas/{marca_id}/puertas/{puerta}/aprobar")
def aprobar_puerta_lote(
    marca_id: int, puerta: int, datos: AprobarLote, db: Session = Depends(get_db)
):
    """Puerta 1/2/3: aprobacion en lote. Cada decision queda en `aprobacion`."""
    _asegurar_marca(db, marca_id)
    try:
        return Puertas(db).aprobar_lote(
            marca_id, puerta,
            [i.model_dump() for i in datos.items],
            usuario=datos.usuario, idioma=datos.idioma,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/marcas/{marca_id}/puertas/{puerta}/rechazar")
def rechazar_puerta(
    marca_id: int,
    puerta: int,
    objeto_tipo: str,
    objeto_id: int,
    datos: RechazarPuerta,
    db: Session = Depends(get_db),
):
    """Rechazo con motivo opcional (botones rapidos). Alimenta preferencias."""
    _asegurar_marca(db, marca_id)
    try:
        return Puertas(db).rechazar(
            marca_id, puerta, objeto_tipo, objeto_id,
            motivo=datos.motivo, usuario=datos.usuario, idioma=datos.idioma,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/marcas/{marca_id}/puertas/expirar")
def expirar_puertas(marca_id: int, idioma: str = "es", db: Session = Depends(get_db)):
    """Sin respuesta a las PUERTA_EXPIRA_HORAS: pasa a caducado."""
    _asegurar_marca(db, marca_id)
    n = Puertas(db).expirar_vencidos(marca_id, idioma=idioma)
    return {"caducados": n}


@app.post("/api/marcas/{marca_id}/paquetes")
def exportar_paquete(
    marca_id: int, publicacion_id: int, pieza_id: int | None = None,
    idioma: str = "es", db: Session = Depends(get_db),
):
    """Exporta el paquete (pieza + texto + hashtags + hora). Sin publicar."""
    _asegurar_marca(db, marca_id)
    from .servicios.paquete import exportar_paquete, paquete_salida

    try:
        paquete = exportar_paquete(db, marca_id, publicacion_id, idioma=idioma, pieza_id=pieza_id)
    except ValueError as exc:
        # P16: una pieza bloqueada no se puede exportar.
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if paquete is None:
        raise HTTPException(status_code=422, detail="La publicacion debe estar aprobada.")
    return paquete_salida(paquete)


@app.get("/api/marcas/{marca_id}/paquetes")
def listar_paquetes(marca_id: int, db: Session = Depends(get_db)):
    """Paquetes exportados de la marca (para descargar/copiar)."""
    _asegurar_marca(db, marca_id)
    from .servicios.paquete import paquete_salida

    paquetes = db.query(Paquete).filter(Paquete.marca_id == marca_id).order_by(Paquete.id.desc()).all()
    return [paquete_salida(p) for p in paquetes]


@app.get("/api/marcas/{marca_id}/paquetes/{paquete_id}/descargar")
def descargar_paquete(marca_id: int, paquete_id: int, db: Session = Depends(get_db)):
    """Descarga el paquete como archivo (V1: la carpeta comprimida)."""
    _asegurar_marca(db, marca_id)
    paquete = db.get(Paquete, paquete_id)
    if paquete is None or paquete.marca_id != marca_id:
        raise HTTPException(status_code=404, detail="Paquete no encontrado.")
    from fastapi.responses import FileResponse

    ruta = paquete.ruta
    import os
    import zipfile

    carpeta = ruta
    zip_path = carpeta + ".zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for archivo in os.listdir(carpeta):
            zf.write(os.path.join(carpeta, archivo), archivo)
    return FileResponse(
        zip_path,
        media_type="application/zip",
        filename=f"paquete_{paquete_id}.zip",
    )


@app.get("/api/marcas/{marca_id}/historial")
def historial_marca(marca_id: int, db: Session = Depends(get_db)):
    """Lineas de historial legibles del orquestador (P09)."""
    _asegurar_marca(db, marca_id)
    lineas = db.query(Historial).filter(Historial.marca_id == marca_id).order_by(Historial.id).all()
    return [{"id": h.id, "linea": h.linea, "fecha": h.fecha.isoformat() if h.fecha else None} for h in lineas]


# ------------------------------------------------------------------ P11
def _respuesta_conector(resultado, idioma: str) -> dict:
    """Serializa el resultado de un conector traduciendo los mensajes."""
    from .idiomas import t as _t

    datos = dict(resultado.datos)
    if not resultado.ok:
        datos["error_legible"] = _t(resultado.error_legible, idioma)
    else:
        datos["mensaje"] = _t("paquete_exportado", idioma)
    return {"ok": resultado.ok, "proveedor": resultado.proveedor, **datos}


@app.get("/api/marcas/{marca_id}/redes")
def listar_conectores(marca_id: int, idioma: str = "es", db: Session = Depends(get_db)):
    """Lista de conectores + su estado de conexion (pantalla Redes, P11-5)."""
    _asegurar_marca(db, marca_id)
    from .redes.servicio import conectores_con_estado

    return conectores_con_estado(db, marca_id)


@app.post("/api/marcas/{marca_id}/redes/{conector}/conectar")
def conectar_red(marca_id: int, conector: str, idioma: str = "es", db: Session = Depends(get_db)):
    """Conecta una cuenta. En V1 los conectores V2 devuelven 'no disponible'."""
    _asegurar_marca(db, marca_id)
    from .redes.servicio import ErrorDeRed, conectar_cuenta

    try:
        resultado = conectar_cuenta(db, marca_id, conector)
    except ErrorDeRed as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _respuesta_conector(resultado, idioma)


@app.post("/api/marcas/{marca_id}/redes/{conector}/publicar")
def publicar_en_red(
    marca_id: int, conector: str, datos: PublicarRed, db: Session = Depends(get_db)
):
    """Publica pieza + texto. V1: 'carpeta' exporta a salidas/; el resto no."""
    _asegurar_marca(db, marca_id)
    from .redes.servicio import ErrorDeRed, publicar as publicar_red

    try:
        resultado = publicar_red(
            db, marca_id, conector,
            datos.pieza_id, datos.texto_id,
            programacion=datos.programacion,
        )
    except ErrorDeRed as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _respuesta_conector(resultado, datos.idioma)


@app.get("/api/marcas/{marca_id}/redes/{conector}/comentarios")
def leer_comentarios_red(
    marca_id: int, conector: str, publicacion_id: int,
    idioma: str = "es", db: Session = Depends(get_db),
):
    """Lee comentarios de una publicacion (V1: no disponible)."""
    _asegurar_marca(db, marca_id)
    from .redes.servicio import ErrorDeRed, leer_comentarios as leer

    try:
        resultado = leer(db, marca_id, conector, publicacion_id)
    except ErrorDeRed as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _respuesta_conector(resultado, idioma)


@app.post("/api/marcas/{marca_id}/redes/{conector}/responder")
def responder_comentario_red(
    marca_id: int, conector: str, comentario_id: int, texto: str,
    idioma: str = "es", db: Session = Depends(get_db),
):
    """Responde un comentario (V1: no disponible)."""
    _asegurar_marca(db, marca_id)
    from .redes.servicio import ErrorDeRed, responder_comentario as responder

    try:
        resultado = responder(db, marca_id, conector, comentario_id, texto)
    except ErrorDeRed as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _respuesta_conector(resultado, idioma)


@app.get("/api/marcas/{marca_id}/redes/{conector}/metricas")
def leer_metricas_red(
    marca_id: int, conector: str, publicacion_id: int,
    idioma: str = "es", db: Session = Depends(get_db),
):
    """Lee metricas de una publicacion (V1: no disponible)."""
    _asegurar_marca(db, marca_id)
    from .redes.servicio import ErrorDeRed, leer_metricas as metricas

    try:
        resultado = metricas(db, marca_id, conector, publicacion_id)
    except ErrorDeRed as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return _respuesta_conector(resultado, idioma)


# ------------------------------------------------------------------ P12
@app.get("/api/marcas/{marca_id}/auditoria")
def auditoria_marca(marca_id: int, db: Session = Depends(get_db)):
    """Registro de auditoria: quien aprobo que, cuando y que IA participo."""
    _asegurar_marca(db, marca_id)
    filas = db.query(Aprobacion).filter(Aprobacion.marca_id == marca_id).order_by(Aprobacion.id).all()
    return [
        {
            "id": a.id,
            "puerta": a.puerta,
            "objeto_tipo": a.objeto_tipo,
            "objeto_id": a.objeto_id,
            "decision": a.decision,
            "nota": a.nota,
            "usuario": a.usuario,
            "ia_participo": a.ia_participo,
            "fecha": a.fecha.isoformat() if a.fecha else None,
        }
        for a in filas
    ]


@app.delete("/api/marcas/{marca_id}/datos")
def borrar_datos(marca_id: int, idioma: str = "es", db: Session = Depends(get_db)):
    """Borra los datos de la marca (P12-9): comentarios, boveda, historial..."""
    _asegurar_marca(db, marca_id)
    from .servicios.datos_marca import borrar_datos_marca

    return borrar_datos_marca(db, marca_id, idioma=idioma)


# ------------------------------------------------------------------ P15
@app.get("/api/marcas/{marca_id}/chat")
def leer_chat(marca_id: int, db: Session = Depends(get_db)):
    """Mensajes del chat de UNA marca (aislamiento P01-5)."""
    _asegurar_marca(db, marca_id)
    from .servicios.chat import listar_mensajes

    return listar_mensajes(db, marca_id)


@app.post("/api/marcas/{marca_id}/chat", status_code=201)
def enviar_chat(marca_id: int, datos: ChatMensajeCrear, db: Session = Depends(get_db)):
    """Guarda el mensaje del usuario y responde el asistente (P15).

    Sin texto y sin imagen se rechaza (422). La imagen se valida como en
    P12-2; si es invalida, se rechaza con el mensaje legible y no se guarda
    nada (no deja mensajes a medias).
    """
    _asegurar_marca(db, marca_id)
    from .servicios.chat import enviar_mensaje

    imagen_bytes = (
        _decodificar_base64(datos.imagen_base64) if datos.imagen_base64 else None
    )
    try:
        return enviar_mensaje(
            db,
            marca_id,
            texto=datos.texto,
            imagen_bytes=imagen_bytes,
            idioma=datos.idioma,
        )
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ------------------------------------------------------------------ P16
def _pieza_asegurada(db: Session, pieza_id: int, marca_id: int) -> Pieza:
    pieza = db.get(Pieza, pieza_id)
    if pieza is None:
        raise HTTPException(status_code=404, detail="Pieza no encontrada.")
    if marca_id and pieza.marca_id != marca_id:
        raise HTTPException(status_code=404, detail="Pieza no encontrada para esta marca.")
    return pieza


@app.get("/api/lista-bloqueo")
def listar_lista_bloqueo(db: Session = Depends(get_db)):
    """Palabras de bloqueo (P16): marcas, personajes, famosos, artistas."""
    from .models import ListaBloqueo

    filas = db.query(ListaBloqueo).order_by(ListaBloqueo.id).all()
    return [
        {
            "id": f.id,
            "tipo": f.tipo,
            "termino": f.termino,
            "nota": f.nota,
            "nivel_riesgo": f.nivel_riesgo,
            "alias": f.alias or [],
            "dominio": f.dominio,
        }
        for f in filas
    ]


@app.post("/api/lista-bloqueo", status_code=201)
def agregar_lista_bloqueo(datos: ListaBloqueoCrear, db: Session = Depends(get_db)):
    from .models import ListaBloqueo

    fila = ListaBloqueo(tipo=datos.tipo, termino=datos.termino.strip(), nota=datos.nota)
    db.add(fila)
    db.commit()
    db.refresh(fila)
    return {"id": fila.id, "tipo": fila.tipo, "termino": fila.termino, "nota": fila.nota}


@app.delete("/api/lista-bloqueo/{termino_id}")
def borrar_lista_bloqueo(termino_id: int, db: Session = Depends(get_db)):
    from .models import ListaBloqueo

    fila = db.get(ListaBloqueo, termino_id)
    if fila is None:
        raise HTTPException(status_code=404, detail="Termino no encontrado.")
    db.delete(fila)
    db.commit()
    return {"ok": True}


@app.get("/api/marcas/{marca_id}/lista-permitida")
def listar_lista_permitida(marca_id: int, db: Session = Depends(get_db)):
    _asegurar_marca(db, marca_id)
    from .models import ListaPermitida

    filas = db.query(ListaPermitida).filter(ListaPermitida.marca_id == marca_id).order_by(ListaPermitida.id).all()
    return [{"id": f.id, "termino": f.termino} for f in filas]


@app.post("/api/marcas/{marca_id}/lista-permitida", status_code=201)
def agregar_lista_permitida(marca_id: int, datos: ListaPermitidaCrear, db: Session = Depends(get_db)):
    _asegurar_marca(db, marca_id)
    from .models import ListaPermitida

    fila = ListaPermitida(marca_id=marca_id, termino=datos.termino.strip())
    db.add(fila)
    db.commit()
    db.refresh(fila)
    return {"id": fila.id, "termino": fila.termino}


@app.delete("/api/marcas/{marca_id}/lista-permitida/{termino_id}")
def borrar_lista_permitida(marca_id: int, termino_id: int, db: Session = Depends(get_db)):
    _asegurar_marca(db, marca_id)
    from .models import ListaPermitida

    fila = db.get(ListaPermitida, termino_id)
    if fila is None or fila.marca_id != marca_id:
        raise HTTPException(status_code=404, detail="Termino no encontrado.")
    db.delete(fila)
    db.commit()
    return {"ok": True}


@app.post("/api/piezas/{pieza_id}/revisar")
def revisar_pieza_ruta(pieza_id: int, marca_id: int = 0, db: Session = Depends(get_db)):
    """Corre el Revisor de Originalidad sobre una pieza (P16 Parte 3)."""
    pieza = _pieza_asegurada(db, pieza_id, marca_id)
    from .servicios.originalidad import revisar_pieza

    return revisar_pieza(db, pieza, idioma="es")


@app.get("/api/piezas/{pieza_id}/revision")
def leer_revision(pieza_id: int, marca_id: int = 0, db: Session = Depends(get_db)):
    _pieza_asegurada(db, pieza_id, marca_id)
    from .models import RevisionOriginalidad

    revision = (
        db.query(RevisionOriginalidad)
        .filter(RevisionOriginalidad.pieza_id == pieza_id)
        .order_by(RevisionOriginalidad.id.desc())
        .first()
    )
    if revision is None:
        raise HTTPException(status_code=404, detail="Sin revision para esta pieza.")
    from .servicios.originalidad import _revision_salida

    return _revision_salida(revision)


@app.post("/api/piezas/{pieza_id}/revision/decision")
def decidir_revision_ruta(
    pieza_id: int, datos: RevisionDecision, marca_id: int = 0, db: Session = Depends(get_db)
):
    _pieza_asegurada(db, pieza_id, marca_id)
    from .models import RevisionOriginalidad

    revision = (
        db.query(RevisionOriginalidad)
        .filter(RevisionOriginalidad.pieza_id == pieza_id)
        .order_by(RevisionOriginalidad.id.desc())
        .first()
    )
    if revision is None:
        raise HTTPException(status_code=404, detail="Sin revision para esta pieza.")
    from .servicios.originalidad import decidir_revision

    actualizada = decidir_revision(db, revision.id, datos.decision, datos.razon)
    if actualizada is None:
        raise HTTPException(status_code=422, detail="Decision invalida.")
    return actualizada


@app.get("/api/piezas/{pieza_id}/procedencia")
def leer_procedencia_ruta(pieza_id: int, marca_id: int = 0, db: Session = Depends(get_db)):
    _pieza_asegurada(db, pieza_id, marca_id)
    from .servicios.originalidad import leer_procedencia

    proc = leer_procedencia(db, pieza_id)
    if proc is None:
        raise HTTPException(status_code=404, detail="Sin procedencia para esta pieza.")
    return proc


# ------------------------------------------------------------------ P16B (Context.dev)
@app.get("/api/context-dev/creditos")
def context_dev_creditos(db: Session = Depends(get_db)):
    """Creditos de Context.dev usados y restantes (el programa los cuenta)."""
    from datetime import datetime, timedelta, timezone

    from .models import MarcaReferencia
    from .servicios.context_dev import creditos_consumidos, creditos_restantes

    cfg = get_config().settings
    # Recordatorio semestral (Paso 6 P16B): solo aviso, no corre solo.
    ultima = db.query(MarcaReferencia).order_by(MarcaReferencia.fecha_consulta.desc()).first()
    ultima_iso = ultima.fecha_consulta.isoformat() if ultima and ultima.fecha_consulta else None
    requiere = True
    if ultima and ultima.fecha_consulta:
        fc = ultima.fecha_consulta
        if fc.tzinfo is None:
            fc = fc.replace(tzinfo=timezone.utc)  # SQLite no guarda la zona.
        dias = (datetime.now(timezone.utc) - fc).days
        requiere = dias > 180
    return {
        "usados": round(creditos_consumidos(db), 2),
        "restantes": round(creditos_restantes(db), 2),
        "max": cfg.context_dev_creditos_max,
        "tope_duro": cfg.context_dev_creditos_tope_duro,
        "brand_costo": cfg.context_dev_brand_costo,
        "search_costo": cfg.context_dev_search_costo,
        "modo_simulado": get_config().modo_simulado,
        "clave_presente": bool(cfg.context_dev_api_key),
        "ultima_revision": ultima_iso,
        "requiere_revision": requiere,
    }


@app.post("/api/lista-bloqueo/semilla/importar")
def importar_semilla(datos: SemillaImportar, db: Session = Depends(get_db)):
    """Importa un CSV de marcas semilla a la lista_bloqueo (P16B)."""
    from .servicios.context_dev import importar_semilla as importar

    if len(datos.contenido.encode("utf-8")) > get_config().settings.csv_max_bytes:
        raise HTTPException(status_code=422, detail="CSV demasiado grande.")
    try:
        resumen = importar(db, datos.contenido)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not resumen["total"]:
        raise HTTPException(status_code=422, detail="CSV vacio o sin filas con fuente.")
    return resumen


@app.post("/api/lista-bloqueo/semilla/enriquecer")
def enriquecer_semilla(datos: SemillaEnriquecer, db: Session = Depends(get_db)):
    """Enriquece la semilla consultando Context.dev (exige approved para gastar)."""
    from .servicios.context_dev import enriquecer

    try:
        return enriquecer(db, limite=datos.limite, aprobado_gasto=datos.aprobado_gasto)
    except Exception as exc:
        from .servicios.context_dev import ErrorContextDev

        if isinstance(exc, ErrorContextDev):
            raise HTTPException(status_code=409, detail=exc.mensaje) from exc
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@app.get("/api/marcas-referencia")
def listar_marcas_referencia(categoria: str = "", db: Session = Depends(get_db)):
    """Lista las marcas de referencia enriquecidas (P16B)."""
    from .models import MarcaReferencia

    consulta = db.query(MarcaReferencia)
    if categoria:
        consulta = consulta.filter(MarcaReferencia.categoria.ilike(f"%{categoria}%"))
    marcas = consulta.order_by(MarcaReferencia.nombre).all()
    return [
        {
            "id": m.id,
            "nombre": m.nombre,
            "alias": m.alias or [],
            "dominio": m.dominio,
            "categoria": m.categoria,
            "industria": m.industria,
            "pais": m.pais,
            "colores": m.colores or [],
            "huella_logo": m.huella_logo,
            "nivel_riesgo": m.nivel_riesgo,
            "fuente": m.fuente,
            "fecha_consulta": m.fecha_consulta.isoformat() if m.fecha_consulta else None,
        }
        for m in marcas
    ]


@app.post("/api/marcas/nombre/verificar")
def verificar_nombre(datos: NombreVerificar, db: Session = Depends(get_db)):
    """Verifica un nombre de marca contra la lista y Context.dev (P16B paso 4)."""
    from .servicios.context_dev import verificar_nombre as verificar

    try:
        return verificar(db, datos.nombre, aprobado_gasto=datos.aprobado_gasto)
    except Exception as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


# ------------------------------------------------------------------ P18 proyectos
def _proyecto_salida(p, subcarpetas=None) -> dict:
    from .servicios.proyectos import SUBCARPETAS

    return {
        "id": p.id,
        "marca_id": p.marca_id,
        "nombre": p.nombre,
        "nombre_limpio": p.nombre_limpio,
        "tipo": p.tipo,
        "estado": p.estado,
        "carpeta_ruta": p.carpeta_ruta,
        "plataformas": p.plataformas or [],
        "cantidad": p.cantidad,
        "formato": getattr(p, "formato", "") or "",
        "idea": p.idea,
        "brief_id": p.brief_id,
        "gasto_creditos": p.gasto_creditos,
        "gasto_dinero": p.gasto_dinero,
        "subcarpetas": subcarpetas if subcarpetas is not None else SUBCARPETAS.get(p.tipo, []),
        "creado_en": p.creado_en.isoformat() if p.creado_en else None,
    }


@app.post("/api/marcas/{marca_id}/proyectos", status_code=201)
def crear_proyecto(marca_id: int, datos: ProyectoCrear, db: Session = Depends(get_db)):
    """Crea el proyecto y su carpeta (P18). Sin gasto real en este paso."""
    _asegurar_marca(db, marca_id)
    from .servicios.proyectos import crear_proyecto as crear

    try:
        p = crear(
            db, marca_id, nombre=datos.nombre, tipo=datos.tipo,
            plataformas=datos.plataformas, cantidad=datos.cantidad, formato=datos.formato,
            carpeta_base=datos.carpeta_base,
            idea=datos.idea, brief_id=datos.brief_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _proyecto_salida(p)


@app.get("/api/marcas/{marca_id}/proyectos")
def listar_proyectos(marca_id: int, estado: str = "", tipo: str = "", db: Session = Depends(get_db)):
    """Lista de proyectos de la marca (P18)."""
    _asegurar_marca(db, marca_id)
    from .servicios.proyectos import asegurar_importado, listar_proyectos as listar

    asegurar_importado(db, marca_id)  # migra lo preexistente si hace falta.
    return [_proyecto_salida(p) for p in listar(db, marca_id, estado, tipo)]


@app.get("/api/proyectos/{proyecto_id}")
def obtener_proyecto(proyecto_id: int, db: Session = Depends(get_db)):
    """Proyecto, subcarpetas y estado de cada paso (P18)."""
    from .servicios.proyectos import obtener_proyecto as obtener

    p = obtener(db, proyecto_id)
    if p is None:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    import os

    carpetas = []
    raiz = p.carpeta_ruta
    if raiz and os.path.isdir(raiz):
        carpetas = sorted(d for d in os.listdir(raiz) if os.path.isdir(os.path.join(raiz, d)))
    return _proyecto_salida(p, subcarpetas=carpetas)


@app.post("/api/proyectos/{proyecto_id}/duplicar", status_code=201)
def duplicar_proyecto(proyecto_id: int, datos: ProyectoDuplicar, db: Session = Depends(get_db)):
    """Copia brief y referencias a un proyecto nuevo (otro tipo, P18)."""
    from .servicios.proyectos import duplicar_proyecto as duplicar

    try:
        p = duplicar(db, proyecto_id, datos.tipo)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _proyecto_salida(p)


@app.post("/api/proyectos/{proyecto_id}/referencias", status_code=201)
def guardar_referencias_proyecto(proyecto_id: int, datos: ProyectoReferencias, db: Session = Depends(get_db)):
    """Guarda imagenes de referencia en 01_referencias del proyecto (P18)."""
    from .servicios.proyectos import guardar_referencias

    try:
        return guardar_referencias(db, proyecto_id, [i.model_dump() for i in datos.items])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/abrir-carpeta")
def abrir_carpeta_proyecto(proyecto_id: int, db: Session = Depends(get_db)):
    """Abre la carpeta del proyecto en el explorador (solo local, P18)."""
    from .servicios.proyectos import abrir_carpeta

    ruta = abrir_carpeta(db, proyecto_id)
    if ruta is None:
        raise HTTPException(status_code=404, detail="Carpeta no encontrada.")
    return {"ruta": ruta}


@app.post("/api/proyectos/{proyecto_id}/archivar")
def archivar_proyecto(proyecto_id: int, db: Session = Depends(get_db)):
    """Archiva el proyecto (P18)."""
    from .servicios.proyectos import archivar_proyecto as archivar

    if not archivar(db, proyecto_id):
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return {"ok": True}


@app.delete("/api/proyectos/{proyecto_id}")
def borrar_proyecto(proyecto_id: int, nombre: str = "", db: Session = Depends(get_db)):
    """Borra el proyecto: exige escribir su nombre y mueve la carpeta a la papelera (P18)."""
    from .servicios.proyectos import borrar_proyecto as borrar

    try:
        borrado = borrar(db, proyecto_id, nombre)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not borrado:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado.")
    return {"ok": True}


@app.post("/api/proyectos/{proyecto_id}/restaurar")
def restaurar_proyecto(proyecto_id: int, db: Session = Depends(get_db)):
    """Deshace el borrado: devuelve la carpeta desde la papelera (P18)."""
    from .servicios.proyectos import restaurar_proyecto as restaurar

    if not restaurar(db, proyecto_id):
        raise HTTPException(status_code=404, detail="Proyecto no encontrado o no esta en la papelera.")
    return {"ok": True}


# ------------------------------------------------------------------ P21 carpeta elegible
@app.get("/api/ajustes/carpeta-proyectos")
def ver_carpeta_ajuste(db: Session = Depends(get_db)):
    """Carpeta base actual de proyectos (Ajustes, P21)."""
    from .servicios.proyectos import carpeta_default, obtener_carpeta_base

    ruta = obtener_carpeta_base(db)
    return {
        "ruta": str(ruta),
        "es_default": str(ruta) == str(carpeta_default()),
        "existe": ruta.exists(),
    }


@app.put("/api/ajustes/carpeta-proyectos")
def guardar_carpeta_ajuste(datos: CarpetaAjuste, db: Session = Depends(get_db)):
    """Guarda la carpeta elegida en la base (tabla ajuste, no .env) (P21)."""
    from .servicios.proyectos import guardar_carpeta_base

    try:
        ruta = guardar_carpeta_base(db, datos.ruta)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ruta": str(ruta)}


@app.post("/api/ajustes/carpeta-proyectos/restablecer")
def restablecer_carpeta_ajuste(db: Session = Depends(get_db)):
    """Vuelve a la carpeta del programa (storage/proyectos/) (P21)."""
    from .servicios.proyectos import restablecer_carpeta_base

    return {"ruta": str(restablecer_carpeta_base(db))}


def _es_local(request: Request) -> bool:
    cliente = request.client.host if request.client else ""
    return cliente in ("127.0.0.1", "::1", "localhost")


@app.post("/api/sistema/elegir-carpeta")
def elegir_carpeta_sistema(request: Request):
    """Abre el dialogo de Windows (tkinter) en este equipo, solo local (P21)."""
    if not _es_local(request):
        raise HTTPException(status_code=403, detail="Solo en este equipo.")
    try:
        import tkinter
        from tkinter import filedialog

        raiz = tkinter.Tk()
        raiz.withdraw()
        raiz.attributes("-topmost", True)
        ruta = filedialog.askdirectory(parent=raiz, title="Elige donde guardar los proyectos")
        raiz.destroy()
    except Exception:
        raise HTTPException(status_code=501, detail="Sin ventana de carpetas: pega la ruta a mano.")
    return {"ruta": ruta or ""}


@app.post("/api/sistema/abrir-carpeta")
def abrir_carpeta_sistema(request: Request, datos: CarpetaAbrir):
    """Abre una carpeta en el Explorador de este equipo, solo local (P21)."""
    from pathlib import Path as _Path

    if not _es_local(request):
        raise HTTPException(status_code=403, detail="Solo en este equipo.")
    ruta = _Path(datos.ruta)
    if not ruta.is_dir():
        raise HTTPException(status_code=404, detail="La carpeta no existe.")
    import os

    try:
        os.startfile(str(ruta))  # noqa: S606 - solo local
    except Exception as exc:
        raise HTTPException(status_code=500, detail="No pude abrir la carpeta.") from exc
    return {"ok": True}


# ------------------------------------------------------------------ P22 formulario
@app.get("/api/formulario-proyecto/borrador")
def ver_borrador_formulario(db: Session = Depends(get_db)):
    """Borrador guardado del formulario de nuevo proyecto (P22)."""
    from .servicios.formulario_proyecto import obtener_borrador

    return {"formulario": obtener_borrador(db)}


@app.put("/api/formulario-proyecto/borrador")
def guardar_borrador_formulario(datos: FormularioBorrador, db: Session = Depends(get_db)):
    """Guarda el borrador del formulario (auto-guardado cada 5 s, P22)."""
    from .servicios.formulario_proyecto import guardar_borrador

    guardar_borrador(db, datos.formulario)
    return {"ok": True}


@app.post("/api/formulario-proyecto/validar")
def validar_formulario_proyecto(datos: FormularioIn, db: Session = Depends(get_db)):
    """Errores por campo del formulario (P22)."""
    from .servicios.formulario_proyecto import validar_formulario

    return {"errores": validar_formulario(datos.formulario, db)}


@app.post("/api/formulario-proyecto/crear")
def crear_formulario_proyecto(datos: FormularioIn, db: Session = Depends(get_db)):
    """Crea proyecto + brief + escenas/lista y abre la Guia en el Paso 2 (P22)."""
    from .servicios.formulario_proyecto import crear_desde_formulario

    try:
        res = crear_desde_formulario(db, datos.formulario, aprobado_gasto=datos.aprobado_gasto)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if res.get("errores"):
        raise HTTPException(status_code=422, detail=res["errores"])
    return res


@app.post("/api/formulario-proyecto/ayuda")
def ayuda_formulario_proyecto(datos: FormularioAyuda, db: Session = Depends(get_db)):
    """Agente 'Ayudame a llenarlo': llena campos sin crear nada (P22)."""
    from .servicios.formulario_proyecto import ayuda

    return ayuda(
        db, datos.formulario, datos.mensaje,
        aprobado_gasto=datos.aprobado_gasto,
    )


# ------------------------------------------------------------------ P19 guia
def _guia_ok(fn):
    """Envuelve una funcion de la guia: ValueError -> 422."""
    def envolver(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    return envolver


@app.get("/api/proyectos/{proyecto_id}/guia")
def guia_estado(proyecto_id: int, db: Session = Depends(get_db)):
    """Estado de la guia (paso actual, resumen, lista activa). P19."""
    from .servicios.guia import estado_guia

    try:
        return estado_guia(db, proyecto_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/guia/idea")
def guia_idea(proyecto_id: int, datos: GuiaIdea, db: Session = Depends(get_db)):
    """Paso 1: guarda la idea y devuelve la siguiente pregunta o el resumen."""
    from .servicios.guia import guardar_idea

    try:
        return guardar_idea(db, proyecto_id, datos.texto)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/guia/respuesta")
def guia_respuesta(proyecto_id: int, datos: GuiaRespuesta, db: Session = Depends(get_db)):
    """Paso 1: guarda una respuesta y devuelve la siguiente pregunta o resumen."""
    from .servicios.guia import guardar_respuesta

    try:
        return guardar_respuesta(db, proyecto_id, datos.clave, datos.valor)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/guia/plan")
def guia_plan(proyecto_id: int, datos: GuiaPlan, db: Session = Depends(get_db)):
    """Paso 2: propone plan y costo estimado."""
    from .servicios.guia import armar_plan

    try:
        return armar_plan(db, proyecto_id, datos.resumen, datos.cantidad)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/lista")
def guia_lista(proyecto_id: int, datos: GuiaLista, db: Session = Depends(get_db)):
    """Paso 3: escribe la lista de prompts (version 1)."""
    from .servicios.guia import crear_lista

    try:
        return crear_lista(db, proyecto_id, datos.plan, aprobado_gasto=datos.aprobado_gasto)
    except ValueError as exc:
        codigo = 422 if "IA_REAL_SIN_APROBAR" in str(exc) else 404
        raise HTTPException(status_code=codigo, detail=str(exc)) from exc


@app.patch("/api/proyectos/{proyecto_id}/lista/{fila_id}")
def guia_editar_fila(proyecto_id: int, fila_id: int, datos: GuiaFilaEditar, db: Session = Depends(get_db)):
    """Edita una celda de la lista (editable). Si esta congelada, version nueva."""
    from .servicios.guia import editar_fila

    cambios = {k: v for k, v in datos.model_dump().items() if v is not None}
    try:
        return editar_fila(db, proyecto_id, fila_id, cambios)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/lista/filas", status_code=201)
def guia_agregar_fila(proyecto_id: int, datos: GuiaFilaAgregar, db: Session = Depends(get_db)):
    """Agrega una fila al final de la lista (P19)."""
    from .servicios.guia import agregar_fila

    try:
        return agregar_fila(db, proyecto_id, datos.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.delete("/api/proyectos/{proyecto_id}/lista/{fila_id}")
def guia_eliminar_fila(proyecto_id: int, fila_id: int, db: Session = Depends(get_db)):
    """Borra una fila y renumera la lista (P19)."""
    from .servicios.guia import eliminar_fila

    try:
        return eliminar_fila(db, proyecto_id, fila_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/lista/{fila_id}/mover")
def guia_mover_fila(proyecto_id: int, fila_id: int, datos: GuiaFilaMover, db: Session = Depends(get_db)):
    """Sube o baja una fila en la lista (P19)."""
    from .servicios.guia import mover_fila

    try:
        return mover_fila(db, proyecto_id, fila_id, datos.direccion)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/lista/{fila_id}/rehacer")
def guia_rehacer_fila(proyecto_id: int, fila_id: int, db: Session = Depends(get_db)):
    """Pide otra version de la fila (P19)."""
    from .servicios.guia import rehacer_fila

    try:
        return rehacer_fila(db, proyecto_id, fila_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/lista/aprobar")
def guia_aprobar_lista(proyecto_id: int, datos: GuiaListaAprobar, db: Session = Depends(get_db)):
    """Congela la lista si ninguna fila esta marcada por el Revisor (P19)."""
    from .servicios.guia import aprobar_lista

    try:
        return aprobar_lista(db, proyecto_id, datos.version)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/partes/baratas/aprobar")
def guia_aprobar_baratas(proyecto_id: int, db: Session = Depends(get_db)):
    """Aprueba SOLO las partes de costo 0 (nunca las de pago). P19."""
    from .servicios.guia import aprobar_baratas

    try:
        return aprobar_baratas(db, proyecto_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/partes/{numero}/generar")
def guia_generar_parte(proyecto_id: int, numero: int, datos: GuiaParteGenerar, db: Session = Depends(get_db)):
    """Genera UNA parte (imagen + puntajes + continuidad). Solo en orden."""
    from .servicios.guia import generar_parte

    try:
        return generar_parte(db, proyecto_id, numero, datos.aprobado_gasto)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/partes/{numero}/aprobar")
def guia_aprobar_parte(proyecto_id: int, numero: int, db: Session = Depends(get_db)):
    """Aprueba la parte: solo pasa a la siguiente si la anterior esta aprobada."""
    from .servicios.guia import aprobar_parte

    try:
        return aprobar_parte(db, proyecto_id, numero)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/pausar")
def guia_pausar(proyecto_id: int, db: Session = Depends(get_db)):
    """Guarda donde quedo (pausa)."""
    from .servicios.guia import pausar

    try:
        return pausar(db, proyecto_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/reanudar")
def guia_reanudar(proyecto_id: int, db: Session = Depends(get_db)):
    """Vuelve exacto al paso donde quedo."""
    from .servicios.guia import reanudar

    try:
        return reanudar(db, proyecto_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/proyectos/{proyecto_id}/guia/retroceder")
def guia_retroceder(proyecto_id: int, datos: GuiaRetroceder, db: Session = Depends(get_db)):
    """Vuelve a una etapa anterior de la Guia (p. ej. Lista -> Plan)."""
    from .servicios.guia import retroceder

    try:
        return retroceder(db, proyecto_id, datos.paso)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ------------------------------------------------------------------ calendario
def _evento_salida(e) -> dict:
    return {
        "id": e.id, "marca_id": e.marca_id, "titulo": e.titulo,
        "fecha": str(e.fecha), "plataforma": e.plataforma, "nota": e.nota,
    }


@app.get("/api/marcas/{marca_id}/calendario/eventos")
def listar_eventos(marca_id: int, db: Session = Depends(get_db)):
    """Eventos del calendario de la marca (usar el calendario de verdad)."""
    from .models import EventoCalendario

    _asegurar_marca(db, marca_id)
    filas = (
        db.query(EventoCalendario)
        .filter(EventoCalendario.marca_id == marca_id)
        .order_by(EventoCalendario.fecha, EventoCalendario.id)
        .all()
    )
    return [_evento_salida(e) for e in filas]


@app.post("/api/marcas/{marca_id}/calendario/eventos", status_code=201)
def crear_evento(marca_id: int, datos: CalendarioEventoIn, db: Session = Depends(get_db)):
    """Crea un evento en el calendario de la marca."""
    from datetime import date as _date

    from .models import EventoCalendario

    _asegurar_marca(db, marca_id)
    titulo = (datos.titulo or "").strip()
    if not titulo:
        raise HTTPException(status_code=422, detail="Falta el titulo del evento.")
    try:
        fecha = _date.fromisoformat((datos.fecha or "").strip())
    except ValueError:
        raise HTTPException(status_code=422, detail="La fecha no es valida.")
    evento = EventoCalendario(
        marca_id=marca_id, titulo=titulo[:200], fecha=fecha,
        plataforma=(datos.plataforma or "").strip()[:60], nota=(datos.nota or "").strip(),
    )
    db.add(evento)
    db.commit()
    db.refresh(evento)
    return _evento_salida(evento)


@app.delete("/api/marcas/{marca_id}/calendario/eventos/{evento_id}")
def borrar_evento(marca_id: int, evento_id: int, db: Session = Depends(get_db)):
    """Borra un evento del calendario de la marca."""
    from .models import EventoCalendario

    _asegurar_marca(db, marca_id)
    evento = db.get(EventoCalendario, evento_id)
    if evento is None or evento.marca_id != marca_id:
        raise HTTPException(status_code=404, detail="Evento no encontrado.")
    db.delete(evento)
    db.commit()
    return {"ok": True}


@app.post("/api/proyectos/{proyecto_id}/paquete")
def guia_paquete(proyecto_id: int, db: Session = Depends(get_db)):
    """Paso final: arma 09_paquete y marca el proyecto exportado."""
    from .servicios.guia import paquete

    try:
        return paquete(db, proyecto_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# ------------------------------------------------------------------ P15 asistente
@app.post("/api/asistente-marca/sesiones", status_code=201)
def crear_sesion_asistente(datos: SesionCrear, db: Session = Depends(get_db)):
    """Crea una sesion del asistente de marca (primer mensaje incluido)."""
    from .servicios.asistente_marca import crear_sesion

    return crear_sesion(db, idioma=datos.idioma)


@app.post("/api/asistente-marca/sesiones/{sesion_id}/mensaje")
def mensaje_asistente(sesion_id: int, datos: MensajeAsistente, db: Session = Depends(get_db)):
    from .servicios.asistente_marca import procesar_mensaje

    try:
        return procesar_mensaje(
            db, sesion_id, texto=datos.texto, accion=datos.accion, idioma=datos.idioma,
            aprobado_gasto=datos.aprobado_gasto,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/asistente-marca/sesiones/{sesion_id}")
def ver_sesion_asistente(sesion_id: int, db: Session = Depends(get_db)):
    from .servicios.asistente_marca import obtener_sesion

    sesion = obtener_sesion(db, sesion_id)
    if sesion is None:
        raise HTTPException(status_code=404, detail="Sesion no encontrada.")
    return sesion


@app.post("/api/asistente-marca/sesiones/{sesion_id}/personaje/candidatos")
def candidatos_asistente(sesion_id: int, datos: CandidatosSolicitud, db: Session = Depends(get_db)):
    """Genera hasta 3 candidatos de ancla. Exige `aprobado_gasto` (P02)."""
    from .servicios.asistente_marca import generar_candidatos

    try:
        resultado = generar_candidatos(db, sesion_id, datos.aprobado_gasto, datos.idioma)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if not resultado.get("ok"):
        raise HTTPException(status_code=409, detail=resultado["error_legible"])
    return resultado


@app.post("/api/asistente-marca/sesiones/{sesion_id}/personaje/elegir")
def elegir_candidato_asistente(sesion_id: int, datos: CandidatoElegir, db: Session = Depends(get_db)):
    from .servicios.asistente_marca import elegir_candidato

    try:
        return elegir_candidato(db, sesion_id, datos.ruta)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/asistente-marca/sesiones/{sesion_id}/crear")
def crear_marca_asistente(sesion_id: int, datos: CrearMarcaAsistente, db: Session = Depends(get_db)):
    """Crea la marca con lo reunido en los 8 pasos (reutiliza P03)."""
    from .servicios.asistente_marca import crear_marca

    try:
        resultado = crear_marca(db, sesion_id, idioma=datos.idioma)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return resultado


def _asegurar_marca(db: Session, marca_id: int) -> None:
    if db.get(Marca, marca_id) is None:
        raise HTTPException(status_code=404, detail="Marca no encontrada")


@app.get("/api/archivo")
def servir_archivo(ruta: str):
    """Sirve un archivo generado para mostrarlo en el frontend.

    Solo permite medios dentro de la boveda, `storage/` (imagenes reales y
    de proyectos) o `dataset/simulado/` (imagenes simuladas). Nunca bases de
    datos ni archivos de configuracion.
    """
    from fastapi.responses import FileResponse

    from .config import PROJECT_ROOT as _PR
    from .servicios.boveda import _raiz as _raiz_boveda

    raices = [
        _raiz_boveda().resolve(),
        (_PR / "storage").resolve(),
        (_PR / "dataset" / "simulado").resolve(),
    ]
    try:
        destino = Path(ruta).resolve()
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Ruta invalida.") from exc
    if destino.suffix.lower() in {".db", ".env", ".key", ".pem", ".sqlite"}:
        raise HTTPException(status_code=403, detail="Ruta fuera de la boveda.")
    if not any(destino.is_relative_to(r) for r in raices):
        raise HTTPException(status_code=403, detail="Ruta fuera de la boveda.")
    if not destino.exists() or not destino.is_file():
        raise HTTPException(status_code=404, detail="Archivo no encontrado.")
    media = "image/png"
    if destino.suffix.lower() in {".jpg", ".jpeg"}:
        media = "image/jpeg"
    elif destino.suffix.lower() in {".mp4", ".webm"}:
        media = "video/mp4"
    return FileResponse(str(destino), media_type=media)


@app.get("/api/marcas/{marca_id}/conteo", response_model=dict[str, int])
def conteo_por_marca(marca_id: int, db: Session = Depends(get_db)) -> dict[str, int]:
    """Utilitario para verificar aislamiento (P01, criterio de listo)."""
    _asegurar_marca(db, marca_id)
    return {
        "trabajos": contar_por_marca(db, Trabajo, marca_id),
        "consumos": contar_por_marca(db, Consumo, marca_id),
    }
