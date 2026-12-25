"""Conexion a la base de datos.

Regla P00-5: en modo simulado no se llama a ninguna IA de pago; la base de
datos local (SQLite) si se usa siempre. `DATABASE_URL` acepta rutas relativas
a la raiz del proyecto (P01, punto 3).
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import PROJECT_ROOT, get_config


class Base(DeclarativeBase):
    """Base declarativa para todos los modelos ORM."""


def _resolver_url(database_url: str) -> str:
    """Convierte rutas sqlite relativas en absolutas (relativas a la raiz).

    `sqlite:///./storage/marcaviva.db` -> ruta absoluta bajo PROJECT_ROOT.
    """
    prefix = "sqlite:///"
    if not database_url.startswith(prefix):
        return database_url

    ruta = database_url[len(prefix):]
    if ruta.startswith("/") and Path(ruta).is_absolute():
        return database_url

    # Normaliza separadores de Windows y quita "./" o ".\\"
    ruta = ruta.replace("\\", "/").lstrip("./")
    absoluta = (PROJECT_ROOT / ruta).resolve()
    # SQLite en Windows necesita barras normales o dobles backslash.
    return f"sqlite:///{absoluta.as_posix()}"


_engine: Engine | None = None
_SessionLocal: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Motor unico del proceso. Crea la carpeta de storage si hace falta."""
    global _engine
    if _engine is None:
        url = _resolver_url(get_config().settings.database_url)
        if url.startswith("sqlite:///"):
            db_path = url[len("sqlite:///"):]
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        _engine = create_engine(
            url,
            # SQLite por defecto no permite usar la misma conexion en hilos.
            connect_args={"check_same_thread": False} if url.startswith("sqlite") else {},
            future=True,
        )
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _SessionLocal
    if _SessionLocal is None:
        _SessionLocal = sessionmaker(bind=get_engine(), autoflush=False, expire_on_commit=False)
    return _SessionLocal


def get_db() -> Iterator[Session]:
    """Dependencia de FastAPI: entrega una sesion por peticion."""
    db = get_session_factory()()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Crea todas las tablas si no existen. Idempotente."""
    from . import models  # noqa: F401  (registra los modelos)

    Base.metadata.create_all(bind=get_engine())
    _migrar_columnas()


def _migrar_columnas() -> None:
    """Agrega columnas nuevas a tablas ya creadas (P12).

    `create_all` no anade columnas a tablas existentes, asi que esto cubre las
    que se sumaron despues de la primera creacion sin rehacer la base.
    """
    from sqlalchemy import inspect, text

    engine = get_engine()
    inspector = inspect(engine)
    if not inspector.has_table("marca") or not inspector.has_table("aprobacion"):
        return
    columnas_marca = {c["name"] for c in inspector.get_columns("marca")}
    columnas_aprobacion = {c["name"] for c in inspector.get_columns("aprobacion")}
    columnas_proyecto = (
        {c["name"] for c in inspector.get_columns("proyecto")} if inspector.has_table("proyecto") else set()
    )
    columnas_toma = (
        {c["name"] for c in inspector.get_columns("toma")} if inspector.has_table("toma") else set()
    )
    columnas_lista_fila = (
        {c["name"] for c in inspector.get_columns("lista_fila")} if inspector.has_table("lista_fila") else set()
    )
    with engine.begin() as conn:
        if "consentimiento_fecha" not in columnas_marca:
            conn.execute(text("ALTER TABLE marca ADD COLUMN consentimiento_fecha DATETIME"))
        if "ia_participo" not in columnas_aprobacion:
            conn.execute(text("ALTER TABLE aprobacion ADD COLUMN ia_participo VARCHAR(60) DEFAULT ''"))
        if columnas_proyecto and "formato" not in columnas_proyecto:
            conn.execute(text("ALTER TABLE proyecto ADD COLUMN formato VARCHAR(10) DEFAULT ''"))
        if columnas_toma and "continuidad_detalle" not in columnas_toma:
            conn.execute(text("ALTER TABLE toma ADD COLUMN continuidad_detalle JSON"))
        if columnas_lista_fila and "continuidad_detalle" not in columnas_lista_fila:
            conn.execute(text("ALTER TABLE lista_fila ADD COLUMN continuidad_detalle JSON"))


def reset_db() -> None:
    """Solo para pruebas: cierra motores y permite recrear todo."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
