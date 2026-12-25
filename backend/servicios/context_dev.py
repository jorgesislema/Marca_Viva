"""Context.dev (P16B): lista semilla de marcas a evitar y su gasto.

El programa lleva su PROPIA cuenta de creditos (Context.dev no expone un
endpoint de gasto acumulado; solo el saldo en Billing y `key_metadata` /
`X-Credits-Used` por request). Costos leidos de la documentacion oficial el
2026-12-24: POST /v1/brand = 10 creditos; GET /v1/brand/search = 1 credito
(gratis en Pro+). Reglas:

- Nunca se pasa `CONTEXT_DEV_CREDITOS_TOPE_DURO` (5000).
- Sin `approved` se detiene en `CONTEXT_DEV_CREDITOS_MAX` (4000); para pasar
  de 4000 a 5000 hace falta un nuevo `approved`.
- Un `402 USAGE_EXCEEDED` para todo y avisa.
- En modo simulado usa `dataset/originalidad/context_dev_ejemplo.json`
  (inventado, costo 0).
- NO se descargan logos reales (P00/P16): solo se guardan colores; la huella
  de logo queda vacia y anotada en `docs_internas/proveedores.md`.
"""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from ..config import PROJECT_ROOT, get_config
from ..idiomas import t
from ..models import ContextDevCredito, ListaBloqueo, MarcaReferencia

GASTO_SIN_APROBAR = "GASTO_SIN_APROBAR"
PROVEEDOR = "context_dev"

# Categorias con nivel de riesgo alto (marcas muy conocidas o franquicias).
_CATEGORIAS_ALTO = (
    "bebida", "comida", "moda", "tecnologia", "banco", "retail", "auto",
    "franquicia", "estudio", "juego", "anime", "caricatura", "deporte",
    "cine", "musica",
)


class ErrorContextDev(Exception):
    """Error de Context.dev con una clave i18n y un mensaje legible."""

    def __init__(self, mensaje: str, clave: str = "context_dev_error"):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.clave = clave


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _cfg() -> Any:
    return get_config().settings


def _es_simulado() -> bool:
    return get_config().modo_simulado


# ------------------------------------------------------------- creditos
def creditos_consumidos(db: Any) -> float:
    """Creditos de Context.dev ya usados (suma de `cantidad` del libro)."""
    from sqlalchemy import func, select

    total = db.scalar(
        select(func.coalesce(func.sum(ContextDevCredito.cantidad), 0.0))
    )
    return float(total or 0.0)


def creditos_restantes(db: Any) -> float:
    """Creditos que quedan hasta el tope duro (nunca negativo)."""
    return max(0.0, _cfg().context_dev_creditos_tope_duro - creditos_consumidos(db))


def _registrar_creditos(
    db: Any,
    cantidad: float,
    costo: float,
    clave: str,
    detalle: str,
    saldo_reporte: float | None = None,
) -> None:
    db.add(
        ContextDevCredito(
            cantidad=cantidad,
            costo=costo,
            clave=clave[:300],
            detalle=detalle[:200],
            saldo_reporte=saldo_reporte,
        )
    )


def _verificar_tope(db: Any, costo: float, aprobado_gasto: bool, idioma: str) -> None:
    """Lanza ErrorContextDev si el gasto pasaria el limite permitido."""
    cfg = _cfg()
    usados = creditos_consumidos(db)
    # Con `approved` se puede llegar hasta el tope duro; sin el, hasta el tope normal.
    limite = cfg.context_dev_creditos_tope_duro if aprobado_gasto else cfg.context_dev_creditos_max
    if usados + costo > limite:
        if usados + costo > cfg.context_dev_creditos_tope_duro:
            raise ErrorContextDev(t("context_dev_tope_duro", idioma), "context_dev_tope_duro")
        raise ErrorContextDev(t("context_dev_limite", idioma), "context_dev_limite")


# ------------------------------------------------------------- datos simulados
def _ejemplo() -> dict[str, Any]:
    ruta = PROJECT_ROOT / "dataset" / "originalidad" / "context_dev_ejemplo.json"
    if not ruta.exists():
        return {"marcas": [], "autocompletar": []}
    try:
        import json

        return json.loads(ruta.read_text(encoding="utf-8"))
    except Exception:
        return {"marcas": [], "autocompletar": []}


def _colores_de_perfil(perfil: dict[str, Any]) -> list[str]:
    """Extrae hasta 5 colores hex del perfil.

    Real (Context.dev): `colors` dict con `palette[]` y `primary/background/text`.
    Simulado: lista plana en `colores`. Ambos se aceptan.
    """
    colores: list[str] = []
    planos = perfil.get("colores")
    if isinstance(planos, list):
        for c in planos:
            if isinstance(c, str) and c not in colores:
                colores.append(c)
    colors = perfil.get("colors")
    if isinstance(colors, dict):
        for c in colors.get("palette") or []:
            hexv = (c or {}).get("hex")
            if hexv and hexv not in colores:
                colores.append(hexv)
        for clave in ("primary", "background", "text"):
            hexv = colors.get(clave)
            if hexv and hexv not in colores:
                colores.append(hexv)
    return colores[:5]


def _industria_a_texto(valor: Any) -> str:
    """Convierte la industria de Context.dev a texto legible.

    Real: lista de dicts `[{industry, subindustry}, ...]` (campo `industries`).
    Simulado: string plano (campo `industria`). Ambos se aceptan.
    """
    if not valor:
        return ""
    if isinstance(valor, str):
        return valor
    if isinstance(valor, list):
        partes: list[str] = []
        for item in valor:
            if isinstance(item, dict):
                ind = (item.get("industry") or "").strip()
                sub = (item.get("subindustry") or "").strip()
                if ind and sub:
                    partes.append(f"{ind} ({sub})")
                elif ind:
                    partes.append(ind)
                elif sub:
                    partes.append(sub)
            elif isinstance(item, str) and item.strip():
                partes.append(item.strip())
        return "; ".join(partes)
    if isinstance(valor, dict):
        ind = (valor.get("industry") or "").strip()
        sub = (valor.get("subindustry") or "").strip()
        return f"{ind} ({sub})" if ind and sub else ind or sub or ""
    return str(valor)


def _primera_industria(valor: Any) -> str:
    """La primera industria (para `categoria`). Acepta lista de dicts o string."""
    if isinstance(valor, list) and valor:
        primera = valor[0]
        if isinstance(primera, dict):
            return (primera.get("industry") or "").strip()
        if isinstance(primera, str):
            return primera.strip()
        return ""
    if isinstance(valor, str):
        return valor.strip()
    return ""


def _pais_a_texto(valor: Any) -> str:
    """Pais desde `address.country_code` (real) o `pais` (simulado)."""
    if not valor:
        return ""
    if isinstance(valor, dict):
        return str(
            valor.get("country_code") or valor.get("country") or valor.get("name") or ""
        ).strip()
    return str(valor).strip()


# ------------------------------------------------------------- cliente (HTTP)
def _buscar_marca_http(dominio: str) -> dict[str, Any]:
    """Consulta real POST /v1/brand. Lanza ErrorContextDev en errores de gasto."""
    import httpx

    cfg = _cfg()
    if not cfg.context_dev_api_key:
        raise ErrorContextDev(t("context_dev_sin_clave", "es"), "context_dev_sin_clave")

    url = f"{cfg.context_dev_base_url.rstrip('/')}/brand"
    headers = {"Authorization": f"Bearer {cfg.context_dev_api_key}", "Content-Type": "application/json"}
    cuerpo = {"type": "by_domain", "domain": dominio}
    reintentos = max(1, cfg.max_reintentos)
    for intento in range(reintentos):
        try:
            resp = httpx.post(url, json=cuerpo, headers=headers, timeout=60)
        except Exception as exc:  # red caida
            if intento == reintentos - 1:
                raise ErrorContextDev(f"Context.dev inalcanzable: {exc}", "context_dev_error") from exc
            continue

        if resp.status_code == 402:
            raise ErrorContextDev(t("context_dev_agotado", "es"), "context_dev_agotado")
        if resp.status_code in (401, 403):
            # La clave no tiene permiso `data:execute` (o no es valida).
            # Context.dev NO cobra por errores de autenticacion/permiso.
            raise ErrorContextDev(t("context_dev_permiso", "es"), "context_dev_permiso")
        if resp.status_code in (400, 404):
            return {"ok": False, "motivo": "not_found", "creditos": 0.0, "perfil": {}}
        if resp.status_code == 429 or resp.status_code >= 500:
            if intento == reintentos - 1:
                raise ErrorContextDev(t("context_dev_error", "es"), "context_dev_error")
            continue

        datos = resp.json()
        perfil = datos.get("brand") or {}
        # Context.dev reporta creditos por request (X-Credits-Used) y saldo.
        # Si el header no viene, se usa el costo documentado como respaldo
        # (para no subestimar el tope duro).
        try:
            usados_header = float(resp.headers.get("X-Credits-Used", 0) or 0)
        except (TypeError, ValueError):
            usados_header = 0.0
        if usados_header <= 0:
            usados_header = float(cfg.context_dev_brand_costo)
        meta = datos.get("key_metadata") or {}
        saldo = meta.get("credits_remaining")
        try:
            saldo = float(saldo) if saldo is not None else None
        except (TypeError, ValueError):
            saldo = None
        return {
            "ok": True,
            "perfil": perfil,
            "creditos": usados_header or 0.0,
            "saldo_reporte": saldo,
        }
    raise ErrorContextDev(t("context_dev_error", "es"), "context_dev_error")


def _buscar_marca_simulado(dominio: str) -> dict[str, Any]:
    """Busca en el ejemplo inventado. Costo 0 en modo simulado."""
    datos = _ejemplo()
    for marca in datos.get("marcas", []):
        if (marca.get("dominio") or "").lower() == (dominio or "").lower():
            return {"ok": True, "perfil": marca, "creditos": 0.0, "saldo_reporte": None}
    return {"ok": False, "motivo": "not_found", "creditos": 0.0, "perfil": {}}


def buscar_marca(db: Any, dominio: str, aprobado_gasto: bool, idioma: str = "es") -> dict[str, Any]:
    """Consulta una marca por dominio. Aplica tope de creditos antes de gastar."""
    if not dominio.strip():
        raise ErrorContextDev(t("context_dev_sin_dominio", idioma), "context_dev_sin_dominio")
    costo = _cfg().context_dev_brand_costo
    _verificar_tope(db, costo, aprobado_gasto, idioma)
    resultado = _buscar_marca_simulado(dominio) if _es_simulado() else _buscar_marca_http(dominio)
    _registrar_creditos(
        db, resultado.get("creditos", 0.0), 0.0, dominio, "brand",
        resultado.get("saldo_reporte"),
    )
    return resultado


def autocompletar(db: Any, nombre: str, aprobado_gasto: bool, idioma: str = "es") -> dict[str, Any]:
    """Sugerencias de marca (GET /v1/brand/search). Cuesta 1 credito (o 0 simulado)."""
    if not nombre.strip():
        return {"ok": True, "resultados": [], "creditos": 0.0}
    costo = _cfg().context_dev_search_costo
    _verificar_tope(db, costo, aprobado_gasto, idioma)
    if _es_simulado():
        datos = _ejemplo()
        resultados = [
            m for m in datos.get("autocompletar", [])
            if nombre.lower() in (m.get("nombre", "") or "").lower()
            or nombre.lower() in (m.get("dominio", "") or "").lower()
        ]
        _registrar_creditos(db, 0.0, 0.0, nombre, "search", None)
        return {"ok": True, "resultados": resultados, "creditos": 0.0}

    import httpx

    cfg = _cfg()
    if not cfg.context_dev_api_key:
        raise ErrorContextDev(t("context_dev_sin_clave", idioma), "context_dev_sin_clave")
    url = f"{cfg.context_dev_base_url.rstrip('/')}/brand/search"
    headers = {"Authorization": f"Bearer {cfg.context_dev_api_key}"}
    resp = httpx.get(url, params={"query": nombre}, headers=headers, timeout=30)
    if resp.status_code == 402:
        raise ErrorContextDev(t("context_dev_agotado", idioma), "context_dev_agotado")
    if resp.status_code >= 500:
        raise ErrorContextDev(t("context_dev_error", idioma), "context_dev_error")
    datos = resp.json() if resp.status_code == 200 else {}
    resultados = datos.get("results") or datos.get("data") or []
    _registrar_creditos(db, float(resp.headers.get("X-Credits-Used", 0) or 0), 0.0, nombre, "search", None)
    return {"ok": True, "resultados": resultados, "creditos": 0.0}


# ------------------------------------------------------------- semilla (CSV)
def _csv_a_listas(texto: str) -> list[dict[str, str]]:
    reader = csv.DictReader(io.StringIO(texto))
    filas: list[dict[str, str]] = []
    for fila in reader:
        filas.append({(k or "").strip(): (v or "").strip() for k, v in fila.items()})
    return filas


def importar_semilla(db: Any, csv_texto: str, idioma: str = "es") -> dict[str, Any]:
    """Importa el CSV a `lista_bloqueo`. Fila sin `fuente` se descarta."""
    filas = _csv_a_listas(csv_texto)
    por_nombre: dict[str, dict[str, Any]] = {}
    descartadas = 0
    for fila in filas:
        nombre = (fila.get("nombre") or "").strip()
        fuente = (fila.get("fuente") or "").strip()
        if not nombre or not fuente:
            descartadas += 1
            continue
        clave = nombre.lower()
        if clave in por_nombre:
            # Junta alias y mantiene el primer dominio/fuente.
            aliases = [a.strip() for a in (fila.get("alias") or "").split(";") if a.strip()]
            existente = por_nombre[clave]
            for a in aliases:
                if a.lower() != clave and a not in existente["alias"]:
                    existente["alias"].append(a)
            continue
        aliases = [a.strip() for a in (fila.get("alias") or "").split(";") if a.strip()]
        por_nombre[clave] = {
            "nombre": nombre,
            "alias": aliases,
            "dominio": (fila.get("dominio") or "").strip(),
            "categoria": (fila.get("categoria") or "").strip(),
            "pais": (fila.get("pais") or "").strip(),
            "fuente": fuente,
            "fecha_fuente": (fila.get("fecha_fuente") or "").strip(),
        }

    creadas = 0
    actualizadas = 0
    for item in por_nombre.values():
        categoria = item["categoria"].lower()
        nivel = "alto" if any(c in categoria for c in _CATEGORIAS_ALTO) else "medio"
        existente = db.query(ListaBloqueo).filter(ListaBloqueo.termino.ilike(item["nombre"])).first()
        if existente is None:
            db.add(
                ListaBloqueo(
                    tipo="marca",
                    termino=item["nombre"],
                    nota=f"Semilla P16B: {item['fuente']} ({item['fecha_fuente']})",
                    nivel_riesgo=nivel,
                    alias=item["alias"],
                    dominio=item["dominio"],
                )
            )
            creadas += 1
        else:
            existente.alias = list(set((existente.alias or []) + item["alias"]))
            if item["dominio"] and not existente.dominio:
                existente.dominio = item["dominio"]
            if not existente.nota:
                existente.nota = f"Semilla P16B: {item['fuente']} ({item['fecha_fuente']})"
            actualizadas += 1
    db.commit()
    return {"creadas": creadas, "actualizadas": actualizadas, "descartadas": descartadas, "total": creadas + actualizadas}


# ------------------------------------------------------------- enriquecer
def enriquecer(
    db: Any,
    limite: int = 0,
    aprobado_gasto: bool = False,
    idioma: str = "es",
) -> dict[str, Any]:
    """Consulta Context.dev por cada marca con dominio y guarda `marca_referencia`."""
    cfg = _cfg()
    if not _es_simulado() and not cfg.context_dev_api_key:
        raise ErrorContextDev(t("context_dev_sin_clave", idioma), "context_dev_sin_clave")
    # Regla P16B-3: nada corre sin `approved` (incluso en simulado).
    if not aprobado_gasto:
        return {
            "ok": False,
            "clave": GASTO_SIN_APROBAR,
            "error_legible": t("context_dev_necesita_approved", idioma),
            "procesadas": 0, "con_datos": 0, "sin_resultado": 0,
            "creditos_gastados": round(creditos_consumidos(db), 2),
            "detenido": True,
        }

    ya = {m.dominio.lower() for m in db.query(MarcaReferencia).all() if m.dominio}
    pendientes = (
        db.query(ListaBloqueo)
        .filter(ListaBloqueo.dominio != "", ListaBloqueo.tipo == "marca")
        .all()
    )
    procesadas = 0
    con_datos = 0
    sin_resultado = 0
    creditos = 0.0
    errores: list[str] = []

    for item in pendientes:
        if limite and procesadas >= limite:
            break
        if item.dominio.lower() in ya:
            continue
        try:
            resultado = buscar_marca(db, item.dominio, aprobado_gasto, idioma)
        except ErrorContextDev as exc:
            # Tope alcanzado o agotado: detener toda la corrida.
            db.commit()
            return {
                "ok": False,
                "clave": exc.clave,
                "error_legible": exc.mensaje,
                "procesadas": procesadas,
                "con_datos": con_datos,
                "sin_resultado": sin_resultado,
                "creditos_gastados": round(creditos_consumidos(db), 2),
                "detenido": True,
            }

        # El credito ya se gasto en Context.dev (la consulta ocurrio). Se
        # confirma ANTES de guardar la referencia: si la referencia falla,
        # el gasto no se pierde del libro (es gasto real).
        db.commit()

        procesadas += 1
        creditos += resultado.get("creditos", 0.0)
        if resultado.get("ok") and resultado.get("perfil"):
            try:
                perfil = resultado["perfil"]
                industria = perfil.get("industries") or perfil.get("industria") or ""
                industria_texto = _industria_a_texto(industria)
                categoria_val = _primera_industria(industria) or industria_texto
                ref = MarcaReferencia(
                    nombre=(perfil.get("name") or perfil.get("nombre") or item.termino),
                    alias=item.alias or [],
                    dominio=(perfil.get("domain") or perfil.get("dominio") or item.dominio),
                    categoria=categoria_val[:120] or item.nivel_riesgo,
                    industria=industria_texto[:120],
                    pais=_pais_a_texto(perfil.get("address") or perfil.get("pais") or "") or "",
                    colores=_colores_de_perfil(perfil),
                    huella_logo="",  # NO se descarga logo real (P00/P16).
                    nivel_riesgo=item.nivel_riesgo,
                    fuente="Context.dev",
                    fecha_fuente=(item.nota or "")[:30],
                    fecha_consulta=_ahora(),
                )
                db.add(ref)
                con_datos += 1
            except Exception:
                # No perder el credito ya confirmado: la marca queda sin
                # referencia y la corrida continua.
                sin_resultado += 1
        else:
            sin_resultado += 1
        ya.add(item.dominio.lower())

    db.commit()
    return {
        "ok": True,
        "procesadas": procesadas,
        "con_datos": con_datos,
        "sin_resultado": sin_resultado,
        "creditos_gastados": round(creditos_consumidos(db), 2),
        "detenido": False,
    }


# ------------------------------------------------------------- verificar nombre
def verificar_nombre(
    db: Any,
    nombre: str,
    aprobado_gasto: bool = False,
    idioma: str = "es",
) -> dict[str, Any]:
    """Revisa el nombre contra la lista_bloqueo local y, si hace falta, Context.dev.

    `libre` / `parecido` (con la marca parecida) / `choca` (ya en la lista).
    """
    nombre_l = (nombre or "").strip().lower()
    if not nombre_l:
        return {"resultado": "libre", "coincidencias": []}

    coincidencias = (
        db.query(ListaBloqueo)
        .filter(ListaBloqueo.tipo.in_(["marca", "personaje", "frase"]))
        .all()
    )
    exactas = [c for c in coincidencias if nombre_l == c.termino.lower()]
    if exactas:
        return {"resultado": "choca", "coincidencias": [{"nombre": c.termino, "dominio": c.dominio} for c in exactas[:5]]}

    parecidas = [c for c in coincidencias if nombre_l in c.termino.lower() or c.termino.lower() in nombre_l]
    if parecidas:
        return {"resultado": "parecido", "coincidencias": [{"nombre": c.termino, "dominio": c.dominio} for c in parecidas[:5]]}

    # Local sin coincidencia: si hay clave y saldo, consultar Context.dev.
    if _es_simulado():
        return {"resultado": "libre", "coincidencias": []}
    cfg = _cfg()
    if not cfg.context_dev_api_key:
        return {"resultado": "libre", "coincidencias": []}
    try:
        resp = autocompletar(db, nombre, aprobado_gasto, idioma)
    except ErrorContextDev:
        return {"resultado": "libre", "coincidencias": []}
    resultados = resp.get("resultados") or []
    if resultados:
        return {
            "resultado": "parecido",
            "coincidencias": [{"nombre": r.get("name") or r.get("nombre"), "dominio": r.get("domain") or r.get("dominio")} for r in resultados[:5]],
        }
    return {"resultado": "libre", "coincidencias": []}
