"""Tests de la ficha de triaje en PDF (SPEC §8.5, U3).

Generan el PDF en memoria y lo leen con pypdf. No necesitan Streamlit ni la API.
"""

import io
import sys
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader

# Los módulos de la UI se importan entre sí como en su contenedor (desde ui/).
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ui"))

from ficha_pdf import generar_ficha_pdf, nombre_archivo  # noqa: E402

MOMENTO = datetime(2026, 12, 4, 14, 44)

CON_REVISION = {
    "id_operacion": "CIB-2026-0042",
    "importe_euros": 800_000.0,
    "plazo_meses": 60,
    "tipo_interes": "EURIBOR 12M + 1,75%",
    "clausulas_criticas": ["vencimiento anticipado", "cambio de control", "cross-default"],
    "nivel_riesgo": "ALTO",
    "requiere_revision_humana": True,
    "motivo_revision": (
        "Nivel de riesgo ALTO; Discrepancia en el importe: LLM 8.000.000,00 € frente a "
        "extracción por reglas 800.000,00 €"
    ),
    "modo_ejecucion": "ollama",
}
SIN_REVISION = {
    "id_operacion": "OP-1234ABCD5678",
    "importe_euros": 500_000.0,
    "plazo_meses": 10,
    "tipo_interes": "FIJO 4,25%",
    "clausulas_criticas": [],
    "nivel_riesgo": "BAJO",
    "requiere_revision_humana": False,
    "motivo_revision": None,
    "modo_ejecucion": "mock",
}


def _texto(pdf: bytes) -> str:
    lector = PdfReader(io.BytesIO(pdf))
    return "\n".join(pagina.extract_text() for pagina in lector.pages)


def _plano(texto: str) -> str:
    return " ".join(texto.split())


def test_ficha_con_revision_contiene_decision_datos_y_firma():
    pdf = generar_ficha_pdf(CON_REVISION, MOMENTO)
    assert pdf.startswith(b"%PDF-")
    texto = _plano(_texto(pdf))

    assert "Ficha de triaje de contrato" in texto
    assert "Operación CIB-2026-0042" in texto
    assert "04/12/2026 14:44" in texto
    assert "REVISIÓN HUMANA OBLIGATORIA" in texto
    assert "Nivel de riesgo ALTO" in texto
    # '€' no existe en las fuentes estándar del PDF: se escribe EUR.
    assert "LLM 8.000.000,00 EUR frente a extracción por reglas 800.000,00 EUR" in texto
    assert "800.000,00 EUR" in texto
    assert "60 meses (5 años)" in texto
    assert "EURIBOR 12M + 1,75%" in texto
    for clausula in CON_REVISION["clausulas_criticas"]:
        assert clausula in texto
    assert "Riesgo de contagio" in texto  # descripción de cross-default
    assert "Revisado por:" in texto
    assert "Modo de ejecución del análisis: ollama" in texto
    assert "no aprueba ni deniega operaciones" in texto
    assert "no afiliado a ninguna entidad financiera" in texto


def test_ficha_sin_revision_no_pide_firma():
    texto = _plano(_texto(generar_ficha_pdf(SIN_REVISION, MOMENTO)))
    assert "NO REQUIERE REVISIÓN HUMANA" in texto
    assert "Ninguna cláusula crítica detectada" in texto
    assert "10 meses" in texto
    assert "Revisado por:" not in texto


def test_ficha_no_falla_con_caracteres_fuera_de_latin1():
    """La salida del LLM puede traer cualquier carácter; la ficha no debe romperse."""
    raro = dict(CON_REVISION, tipo_interes="EURIBOR 3M + 2% ✓ — 雪", id_operacion="OP—✓")
    pdf = generar_ficha_pdf(raro, MOMENTO)
    assert "EURIBOR 3M + 2%" in _texto(pdf)


def test_ficha_es_una_sola_pagina():
    assert len(PdfReader(io.BytesIO(generar_ficha_pdf(CON_REVISION, MOMENTO))).pages) == 1


ASSETS = Path(__file__).resolve().parent.parent / "ui" / "assets"


def test_logomarca_svg_y_favicon_png():
    """U4: símbolo y logotipo en SVG válido, favicon PNG cuadrado."""
    import xml.etree.ElementTree as ET

    for nombre in ("icono.svg", "logo.svg"):
        raiz = ET.parse(ASSETS / nombre).getroot()
        assert raiz.tag.endswith("svg")
        assert raiz.get("aria-label") == "Contract Risk Analyzer"

    datos = (ASSETS / "favicon.png").read_bytes()
    assert datos.startswith(b"\x89PNG\r\n\x1a\n")
    ancho = int.from_bytes(datos[16:20], "big")
    alto = int.from_bytes(datos[20:24], "big")
    assert ancho == alto >= 64


def test_ficha_incluye_logomarca():
    """U4: la cabecera lleva el símbolo y la ficha sigue en una página.

    fpdf2 dibuja el SVG como trazos vectoriales: se busca el ámbar de la barra alta (#F2A93B),
    color que solo usa la logomarca.
    """
    lector = PdfReader(io.BytesIO(generar_ficha_pdf(CON_REVISION, MOMENTO)))
    assert len(lector.pages) == 1
    contenido = lector.pages[0].get_contents().get_data().decode("latin-1")
    assert "0.949 0.6627 0.2314 rg" in contenido


def test_nombre_archivo_seguro():
    assert nombre_archivo("CIB/2026 0042", MOMENTO) == "ficha_triaje_CIB_2026_0042_20261204-1444.pdf"
    assert nombre_archivo("../../etc", MOMENTO).startswith("ficha_triaje_______etc_")
