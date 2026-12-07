"""Ficha de triaje en PDF (SPEC §8.5).

Se genera a partir de la respuesta de la API, sin volver a analizar nada y sin el texto del
contrato. No depende de Streamlit para poder probarse con pytest.
"""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos

from api_client import formatear_euros
from textos import AVISO_AFILIACION, AVISO_TRIAJE, DESCRIPCION_CLAUSULAS, describir_plazo

# Paleta (la misma que la interfaz): azul marino corporativo genérico, sin marcas.
NAVY = (11, 31, 58)
AZUL = (29, 95, 168)
AZUL_CLARO = (156, 195, 238)
TEXTO = (16, 34, 63)
GRIS = (90, 107, 133)
BORDE = (217, 224, 234)
ROJO, ROJO_FONDO = (158, 28, 28), (253, 236, 236)
VERDE, VERDE_FONDO = (31, 92, 58), (232, 245, 238)
COLOR_RIESGO = {"BAJO": VERDE, "MEDIO": (138, 83, 0), "ALTO": ROJO}

ANCHO = 180  # A4 (210 mm) menos márgenes de 15 mm
ICONO = Path(__file__).resolve().parent / "assets" / "icono.svg"  # logomarca (SPEC §8.4)


def _latin1(texto: object) -> str:
    """Las fuentes estándar del PDF solo cubren Latin-1: '€' → 'EUR' y el resto se sustituye."""
    limpio = str(texto).replace("€", "EUR").replace("—", "-").replace("–", "-")
    return limpio.encode("latin-1", "replace").decode("latin-1")


def nombre_archivo(id_operacion: str, momento: datetime) -> str:
    """ficha_triaje_<id>_<AAAAMMDD-HHMM>.pdf, con el id limitado a caracteres seguros."""
    seguro = re.sub(r"[^A-Za-z0-9_-]", "_", id_operacion)
    return f"ficha_triaje_{seguro}_{momento.strftime('%Y%m%d-%H%M')}.pdf"


class _Ficha(FPDF):
    def footer(self) -> None:
        self.set_y(-18)
        self.set_draw_color(*BORDE)
        self.line(15, self.get_y(), 195, self.get_y())
        self.set_y(-16)
        self.set_font("Helvetica", "", 7.5)
        self.set_text_color(*GRIS)
        self.multi_cell(
            ANCHO - 20,
            3.6,
            _latin1(f"Documento generado automáticamente por Contract Risk Analyzer (PoC). "
                    f"{AVISO_TRIAJE} {AVISO_AFILIACION}"),
        )
        self.set_xy(175, -16)
        self.cell(20, 3.6, f"Pág. {self.page_no()}", align="R")


def _titulo_seccion(pdf: FPDF, texto: str) -> None:
    pdf.ln(4)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(*GRIS)
    pdf.cell(ANCHO, 5, _latin1(texto.upper()), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1)


def generar_ficha_pdf(r: dict, momento: datetime) -> bytes:
    """Devuelve el PDF de la ficha de triaje para una respuesta de la API."""
    pdf = _Ficha(format="A4")
    pdf.set_margins(15, 15, 15)
    pdf.set_auto_page_break(True, margin=24)
    pdf.set_title(_latin1(f"Ficha de triaje {r['id_operacion']}"))
    pdf.set_author("Contract Risk Analyzer (PoC)")
    pdf.add_page()

    # 1. Cabecera -----------------------------------------------------------------------
    pdf.set_fill_color(*NAVY)
    pdf.rect(0, 0, 210, 30, "F")
    pdf.image(str(ICONO), x=15, y=7, w=16, h=16)
    pdf.set_xy(35, 8)
    pdf.set_font("Helvetica", "B", 7.5)
    pdf.set_text_color(*AZUL_CLARO)
    pdf.cell(ANCHO - 20, 4, _latin1("CORPORATE & INVESTMENT BANKING · RIESGOS"))
    pdf.set_xy(35, 13)
    pdf.set_font("Helvetica", "B", 17)
    pdf.set_text_color(255, 255, 255)
    pdf.cell(100, 9, _latin1("Ficha de triaje de contrato"))
    pdf.set_font("Helvetica", "", 9)
    pdf.set_xy(135, 15)
    pdf.cell(60, 6, "Contract Risk Analyzer", align="R")
    pdf.set_y(36)

    # 2. Operación ----------------------------------------------------------------------
    pdf.set_text_color(*TEXTO)
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(110, 7, _latin1(f"Operación {r['id_operacion']}"))
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*GRIS)
    pdf.cell(70, 7, _latin1(f"Análisis: {momento.strftime('%d/%m/%Y %H:%M')}"), align="R",
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(3)

    # 3. Decisión de gobernanza ---------------------------------------------------------
    revision = r["requiere_revision_humana"]
    motivos = [m for m in (r.get("motivo_revision") or "").split("; ") if m]
    if not revision:
        motivos = ["No se cumple ninguna condición de la regla de gobernanza."]
    color, fondo = (ROJO, ROJO_FONDO) if revision else (VERDE, VERDE_FONDO)
    # Un motivo largo (p. ej. una discrepancia de importe) puede ocupar varias líneas.
    pdf.set_font("Helvetica", "", 9)
    lineas = sum(
        len(pdf.multi_cell(ANCHO - 12, 5, _latin1(f"- {m}"), dry_run=True, output="LINES"))
        for m in motivos
    )
    alto_caja = 11 + 5 * lineas
    y0 = pdf.get_y()
    pdf.set_fill_color(*fondo)
    pdf.rect(15, y0, ANCHO, alto_caja, "F")
    pdf.set_fill_color(*color)
    pdf.rect(15, y0, 1.6, alto_caja, "F")
    pdf.set_xy(20, y0 + 3)
    pdf.set_font("Helvetica", "B", 11)
    pdf.set_text_color(*color)
    titulo = "REVISIÓN HUMANA OBLIGATORIA" if revision else "NO REQUIERE REVISIÓN HUMANA"
    pdf.cell(ANCHO - 10, 5, _latin1(titulo), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*TEXTO)
    for motivo in motivos:
        pdf.set_x(22)
        pdf.multi_cell(ANCHO - 12, 5, _latin1(f"- {motivo}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_y(y0 + alto_caja + 2)

    # 4. Datos económicos y riesgo -------------------------------------------------------
    _titulo_seccion(pdf, "Datos del contrato")
    nivel = r["nivel_riesgo"]
    filas = [
        ("Importe", _latin1(formatear_euros(r["importe_euros"])), TEXTO),
        ("Plazo", _latin1(describir_plazo(r["plazo_meses"])), TEXTO),
        ("Tipo de interés", _latin1(r["tipo_interes"]), TEXTO),
        ("Nivel de riesgo", _latin1(nivel), COLOR_RIESGO.get(nivel, TEXTO)),
    ]
    pdf.set_draw_color(*BORDE)
    for etiqueta, valor, color_valor in filas:
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*GRIS)
        pdf.cell(55, 8, _latin1(etiqueta), border="B")
        pdf.set_font("Helvetica", "B", 10.5)
        pdf.set_text_color(*color_valor)
        pdf.cell(ANCHO - 55, 8, valor, border="B", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 7.5)
    pdf.set_text_color(*GRIS)
    pdf.cell(ANCHO, 5, _latin1("El nivel de riesgo mide la complejidad contractual "
                               "(cláusulas críticas), no el importe."),
             new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # 5. Cláusulas -----------------------------------------------------------------------
    _titulo_seccion(pdf, "Cláusulas críticas detectadas")
    if r["clausulas_criticas"]:
        for clausula in r["clausulas_criticas"]:
            pdf.set_font("Helvetica", "B", 10)
            pdf.set_text_color(*TEXTO)
            pdf.cell(ANCHO, 5.5, _latin1(clausula), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.set_font("Helvetica", "", 8.5)
            pdf.set_text_color(*GRIS)
            pdf.multi_cell(ANCHO, 4.3, _latin1(DESCRIPCION_CLAUSULAS.get(clausula, "")),
                           new_x=XPos.LMARGIN, new_y=YPos.NEXT)
            pdf.ln(1.5)
    else:
        pdf.set_font("Helvetica", "I", 9.5)
        pdf.set_text_color(*GRIS)
        pdf.cell(ANCHO, 6, _latin1("Ninguna cláusula crítica detectada."),
                 new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # 6. Firma del revisor ---------------------------------------------------------------
    if revision:
        _titulo_seccion(pdf, "Revisión humana")
        y0 = pdf.get_y()
        pdf.set_draw_color(*BORDE)
        pdf.rect(15, y0, ANCHO, 30)
        pdf.set_font("Helvetica", "", 9)
        pdf.set_text_color(*TEXTO)
        for i, etiqueta in enumerate(["Revisado por:", "Fecha:", "Conclusión:"]):
            pdf.set_xy(19, y0 + 4 + i * 8.5)
            pdf.cell(28, 5, _latin1(etiqueta))
            pdf.set_draw_color(*BORDE)
            pdf.line(48, y0 + 9 + i * 8.5, 190, y0 + 9 + i * 8.5)
        pdf.set_y(y0 + 32)

    # 7. Trazabilidad --------------------------------------------------------------------
    _titulo_seccion(pdf, "Trazabilidad")
    pdf.set_font("Helvetica", "", 8.5)
    pdf.set_text_color(*GRIS)
    pdf.multi_cell(
        ANCHO,
        4.3,
        _latin1(f"Identificador: {r['id_operacion']} · Modo de ejecución del análisis: "
                f"{r['modo_ejecucion']} · Generado: {momento.strftime('%d/%m/%Y %H:%M')}. "
                "El documento no incluye el texto del contrato."),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )

    return bytes(pdf.output())
