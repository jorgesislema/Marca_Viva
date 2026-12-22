"""Constantes de dominio de MarcaViva.

Regla P00: los estados son un vocabulario cerrado. No se inventan valores
fuera de estos conjuntos. El resto de modulos importa desde aqui y nunca
define sus propias cadenas de estado.
"""

# Estados de brief y pieza (P01, punto 4)
ESTADOS_CONTENIDO = frozenset(
    {
        "borrador",
        "esperando_puerta_1",
        "esperando_puerta_2",
        "esperando_puerta_3",
        "aprobado",
        "rechazado",
        "caducado",
        "publicado_manual",
    }
)

# Estados de la cola de trabajos (P01, punto 6)
ESTADOS_TRABAJO = frozenset(
    {
        "en_cola",
        "corriendo",
        "ok",
        "error",
        "escalado",
    }
)

# Tipos de pieza (P01, tabla pieza)
TIPOS_PIEZA = frozenset(
    {
        "imagen",
        "secuencia",
        "video",
        "texto",
    }
)

# Unidades de consumo (P01, tabla consumo)
UNIDADES_CONSUMO = frozenset(
    {
        "imagen",
        "video",
        "token",
    }
)

# Puertas de aprobacion humana (P00, regla 4)
PUERTAS_APROBACION = frozenset({1, 2, 3})

# Decisiones de una puerta de aprobacion
DECISIONES_APROBACION = frozenset({"aprobado", "rechazado"})


def sql_in(valores: frozenset[str]) -> str:
    """Convierte un conjunto de cadenas en una tupla SQL valida.

    `frozenset({"a", "b"})` -> `('a', 'b')`. Se usa en los CHECK CONSTRAINT
    para que el DDL generado sea SQL valido (no `frozenset({...})`).
    """
    items = ", ".join(repr(v) for v in sorted(valores))
    return f"({items})"
