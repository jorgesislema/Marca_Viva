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
    """Agrega las columnas del modelo que falten en tablas ya creadas (P12+).

    `create_all` no anade columnas a tablas existentes: sin esto, una base
    creada antes (p. ej. sin `pieza.proyecto_id` de P18) responde 500
    "no such column". Recorre el modelo y agrega cada columna ausente con un
    default compatible, sin rehacer la base ni perder datos.
    """
    from sqlalchemy import inspect, text
    from sqlalchemy.types import Boolean, DateTime, Float, Integer, String

    engine = get_engine()
    inspector = inspect(engine)
    if not inspector.has_table("marca"):
        return
    with engine.begin() as conn:
        for tabla in Base.metadata.sorted_tables:
            if not inspector.has_table(tabla.name):
                continue
            existentes = {c["name"] for c in inspector.get_columns(tabla.name)}
            for col in tabla.columns:
                if col.name in existentes:
                    continue
                tipo = col.type.compile(engine.dialect)
                valor = col.default.arg if col.default is not None else None
                literal: str | None = None
                if isinstance(valor, bool):
                    literal = "1" if valor else "0"
                elif isinstance(valor, (int, float)):
                    literal = str(valor)
                elif isinstance(valor, str):
                    literal = "'" + valor.replace("'", "''") + "'"
                if literal is None:
                    if isinstance(col.type, DateTime):
                        literal = "CURRENT_TIMESTAMP"
                    elif isinstance(col.type, String):
                        literal = "''"
                    elif isinstance(col.type, (Integer, Float, Boolean)):
                        literal = "0"
                    elif "JSON" in tipo.upper():
                        literal = "'{}'"
                sentencia = f'ALTER TABLE "{tabla.name}" ADD COLUMN "{col.name}" {tipo}'
                if not col.nullable:
                    sentencia += " NOT NULL"
                if literal is not None:
                    sentencia += f" DEFAULT {literal}"
                try:
                    conn.execute(text(sentencia))
                except Exception:
                    # Una columna exotica no debe impedir que la app arranque.
                    continue


def reset_db() -> None:
    """Solo para pruebas: cierra motores y permite recrear todo."""
    global _engine, _SessionLocal
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionLocal = None
