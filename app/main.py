"""API FastAPI del Contract Risk Analyzer (SPEC §2)."""

from __future__ import annotations

import io
import logging
from pathlib import Path
from typing import Annotated, Optional

from dotenv import load_dotenv
from fastapi import FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.openapi.docs import get_redoc_html, get_swagger_ui_html
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import ValidationError
from pypdf import PdfReader

from . import __version__
from .analyzer import (
    ContratoInvalidoError,
    LLMProviderError,
    analizar_contrato,
    get_app_mode,
    get_ollama_model,
)
from .schemas import AnalisisContratoResponse, ContratoRequest

load_dotenv()  # Carga .env si existe; las variables ya definidas en el entorno tienen prioridad.

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger("contract_risk_analyzer")

app = FastAPI(
    title="Contract Risk Analyzer — CIB (PoC)",
    description=(
        "Triaje automatizado de contratos de préstamo corporativo: extracción de términos "
        "económicos, detección de cláusulas críticas y regla de gobernanza Human-in-the-loop."
    ),
    version=__version__,
    # /docs y /redoc se definen abajo para poner la logomarca como favicon (SPEC §2).
    docs_url=None,
    redoc_url=None,
)

FAVICON = Path(__file__).resolve().parent / "static" / "favicon.png"


@app.get("/", include_in_schema=False)
def raiz() -> RedirectResponse:
    """La URL base lleva a la documentación interactiva (Swagger UI)."""
    return RedirectResponse(url="/docs")


@app.get("/favicon.png", include_in_schema=False)
@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Logomarca del producto (SPEC §8.4). /favicon.ico es la ruta que piden los navegadores."""
    return FileResponse(FAVICON, media_type="image/png")


@app.get("/docs", include_in_schema=False)
def documentacion_swagger() -> HTMLResponse:
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} · Documentación",
        swagger_favicon_url="/favicon.png",
    )


@app.get("/redoc", include_in_schema=False)
def documentacion_redoc() -> HTMLResponse:
    return get_redoc_html(
        openapi_url=app.openapi_url,
        title=f"{app.title} · ReDoc",
        redoc_favicon_url="/favicon.png",
    )


@app.get("/health", tags=["Operaciones"], summary="Estado del servicio y modo activo")
def health() -> dict:
    modo = get_app_mode()
    estado = {
        "status": "ok",
        "servicio": "contract-risk-analyzer",
        "version": __version__,
        "modo": modo,
    }
    if modo == "ollama":
        estado["modelo"] = get_ollama_model()
    return estado


@app.post(
    "/api/v1/analizar-contrato",
    response_model=AnalisisContratoResponse,
    status_code=status.HTTP_200_OK,
    tags=["Análisis"],
    summary="Analiza un contrato de préstamo corporativo",
    responses={
        400: {"description": "Contrato insuficiente: no se identifica importe o plazo"},
        422: {"description": "Petición mal formada (validación del esquema)"},
        502: {"description": "Error de comunicación con el proveedor LLM (Ollama local o Anthropic)"},
    },
)
def analizar(request: ContratoRequest) -> AnalisisContratoResponse:
    # Función síncrona: FastAPI la ejecuta en un threadpool, así las llamadas
    # bloqueantes a los SDK de LLM no bloquean el event loop.
    return _ejecutar_analisis(request)


# --------------------------------------------------------------------------------------
# Análisis desde PDF (SPEC §2.3)
# --------------------------------------------------------------------------------------
MIME_PDF_ADMITIDOS: frozenset[str] = frozenset(
    {"application/pdf", "application/x-pdf", "application/octet-stream"}
)
FIRMA_PDF = b"%PDF-"
MSG_PDF_INVALIDO = "El archivo no es un PDF válido o está corrupto."
MSG_PDF_SIN_TEXTO = (
    "El PDF no contiene texto extraíble suficiente (¿es un documento escaneado sin OCR?)."
)


def _error_400(detalle: str) -> HTTPException:
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=detalle)


def _validar_archivo_pdf(file: UploadFile) -> None:
    """Comprueba extensión y Content-Type antes de leer el contenido."""
    nombre = file.filename or ""
    if not nombre.lower().endswith(".pdf"):
        raise _error_400(f"El archivo debe tener extensión .pdf (recibido: '{nombre}').")
    mime = (file.content_type or "").split(";")[0].strip().lower()
    if mime not in MIME_PDF_ADMITIDOS:
        raise _error_400(
            f"Tipo de contenido no admitido: '{mime or 'desconocido'}'. Se espera application/pdf."
        )


def _extraer_texto_pdf(contenido: bytes) -> tuple[str, int]:
    """Extrae el texto de todas las páginas. Devuelve (texto, número de páginas)."""
    if not contenido:
        raise _error_400("El archivo PDF está vacío.")
    if not contenido.lstrip().startswith(FIRMA_PDF):
        raise _error_400(MSG_PDF_INVALIDO)
    try:
        reader = PdfReader(io.BytesIO(contenido))
        if reader.is_encrypted and not reader.decrypt(""):
            raise _error_400("El PDF está protegido con contraseña.")
        paginas = [pagina.extract_text() or "" for pagina in reader.pages]
    except HTTPException:
        raise
    except Exception as exc:  # pypdf lanza distintos tipos ante PDFs dañados
        raise _error_400(MSG_PDF_INVALIDO) from exc
    return "\n".join(paginas).strip(), len(paginas)


@app.post(
    "/api/v1/analizar-pdf",
    response_model=AnalisisContratoResponse,
    status_code=status.HTTP_200_OK,
    tags=["Análisis"],
    summary="Analiza un contrato de préstamo corporativo en PDF",
    responses={
        400: {
            "description": (
                "Archivo no PDF, vacío, corrupto, cifrado o sin texto extraíble; "
                "o contrato insuficiente (sin importe o plazo)"
            )
        },
        422: {"description": "Petición mal formada (falta `file` o `id_operacion` inválido)"},
        502: {"description": "Error de comunicación con el proveedor LLM (Ollama local o Anthropic)"},
    },
)
def analizar_pdf(
    file: Annotated[UploadFile, File(description="Contrato en formato PDF (con capa de texto).")],
    id_operacion: Annotated[
        Optional[str],
        Form(max_length=64, description="Identificador de la operación (opcional)."),
    ] = None,
) -> AnalisisContratoResponse:
    _validar_archivo_pdf(file)
    texto, num_paginas = _extraer_texto_pdf(file.file.read())

    try:
        request = ContratoRequest(texto_contrato=texto, id_operacion=id_operacion)
    except ValidationError as exc:
        # id_operacion ya lo valida Form(max_length=64): aquí solo puede fallar el texto.
        raise _error_400(MSG_PDF_SIN_TEXTO) from exc

    logger.info("PDF recibido id=%s paginas=%d", request.id_operacion, num_paginas)
    return _ejecutar_analisis(request)


# --------------------------------------------------------------------------------------
# Flujo común de análisis + mapeo de excepciones de dominio a HTTP (SPEC §5.5)
# --------------------------------------------------------------------------------------
def _ejecutar_analisis(request: ContratoRequest) -> AnalisisContratoResponse:
    try:
        resultado = analizar_contrato(request)
    except ContratoInvalidoError as exc:
        logger.info("Contrato insuficiente (id=%s): %s", request.id_operacion, exc)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except LLMProviderError as exc:
        logger.error("Fallo del proveedor LLM (id=%s): %s", request.id_operacion, exc)
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    logger.info(
        "Análisis OK id=%s riesgo=%s revision_humana=%s modo=%s",
        resultado.id_operacion,
        resultado.nivel_riesgo,
        resultado.requiere_revision_humana,
        resultado.modo_ejecucion,
    )
    return resultado
