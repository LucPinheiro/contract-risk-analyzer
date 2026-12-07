"""Textos informativos compartidos por la pantalla y la ficha PDF (SPEC §8).

No intervienen en ninguna decisión: los pesos y la clasificación del riesgo viven solo en la API.
"""

DESCRIPCION_CLAUSULAS: dict[str, str] = {
    "cross-default": (
        "Si el acreditado deja de pagar otra deuda, este préstamo también se considera "
        "incumplido. Riesgo de contagio."
    ),
    "cambio de control": (
        "Si cambia quién controla la empresa (compra o fusión), el banco puede renegociar o "
        "exigir la devolución."
    ),
    "vencimiento anticipado": (
        "El banco puede exigir de inmediato todo lo pendiente si se produce un supuesto pactado."
    ),
    "garantía hipotecaria": (
        "El préstamo se garantiza con un inmueble cuya valoración y ejecución hay que revisar."
    ),
}

AVISO_TRIAJE = (
    "Triaje automático: prioriza la revisión; no aprueba ni deniega operaciones."
)
AVISO_AFILIACION = (
    "Proyecto personal de demostración, no afiliado a ninguna entidad financiera. "
    "Contratos de ejemplo ficticios."
)


def describir_plazo(meses: int) -> str:
    """'60 meses (5 años)' o '10 meses'."""
    if meses and meses % 12 == 0:
        anos = meses // 12
        return f"{meses} meses ({anos} año{'s' if anos != 1 else ''})"
    return f"{meses} meses"
