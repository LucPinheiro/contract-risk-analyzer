"""Cliente HTTP de la API para la interfaz web (SPEC §8).

No depende de Streamlit para poder probarse con pytest. No aplica reglas de negocio:
solo envía peticiones y traduce los errores a mensajes legibles.
"""

from __future__ import annotations

import os
from typing import Any, Optional

import httpx


class ErrorAPI(Exception):
    """Error al llamar a la API, con un mensaje listo para mostrar al usuario."""

    def __init__(self, mensaje: str, status_code: Optional[int] = None) -> None:
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status_code = status_code


def api_url() -> str:
    return os.getenv("API_URL", "http://localhost:8000").rstrip("/")


def api_timeout() -> float:
    try:
        return float(os.getenv("API_TIMEOUT_SECONDS", "180"))
    except ValueError:
        return 180.0


def formatear_euros(importe: float) -> str:
    """Formato español: 2.500.000,00 €."""
    return f"{importe:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def _mensaje_error(resp: httpx.Response) -> str:
    try:
        detalle = resp.json().get("detail")
    except ValueError:
        detalle = None
    if isinstance(detalle, list):  # 422 de FastAPI: un error por campo
        partes = []
        for error in detalle:
            campo = ".".join(str(x) for x in error.get("loc", []) if x not in ("body", "query"))
            partes.append(f"{campo}: {error.get('msg', '')}" if campo else str(error.get("msg", "")))
        return "Petición no válida — " + "; ".join(partes)
    if detalle:
        return str(detalle)
    return f"La API respondió con HTTP {resp.status_code}."


def _llamar(
    metodo: str, ruta: str, client: Optional[httpx.Client] = None, **kwargs: Any
) -> dict:
    propio = client is None
    if propio:
        client = httpx.Client(base_url=api_url(), timeout=api_timeout())
    try:
        resp = client.request(metodo, ruta, **kwargs)
    except httpx.TimeoutException as exc:
        raise ErrorAPI(
            f"La API no respondió a tiempo ({api_timeout():.0f} s). Con un LLM local el "
            "análisis puede tardar; inténtalo de nuevo o sube API_TIMEOUT_SECONDS."
        ) from exc
    except httpx.HTTPError as exc:
        raise ErrorAPI(
            f"No se puede conectar con la API en {api_url()}. ¿Está arrancada?"
        ) from exc
    finally:
        if propio:
            client.close()

    if resp.status_code != 200:
        raise ErrorAPI(_mensaje_error(resp), resp.status_code)
    return resp.json()


def _id(id_operacion: Optional[str]) -> Optional[str]:
    id_operacion = (id_operacion or "").strip()
    return id_operacion or None


def obtener_estado(client: Optional[httpx.Client] = None) -> dict:
    """GET /health."""
    return _llamar("GET", "/health", client)


def analizar_texto(
    texto: str, id_operacion: Optional[str] = None, client: Optional[httpx.Client] = None
) -> dict:
    """POST /api/v1/analizar-contrato."""
    cuerpo: dict[str, Any] = {"texto_contrato": texto}
    if _id(id_operacion):
        cuerpo["id_operacion"] = _id(id_operacion)
    return _llamar("POST", "/api/v1/analizar-contrato", client, json=cuerpo)


def analizar_pdf(
    nombre: str,
    contenido: bytes,
    id_operacion: Optional[str] = None,
    client: Optional[httpx.Client] = None,
) -> dict:
    """POST /api/v1/analizar-pdf (multipart/form-data)."""
    datos = {"id_operacion": _id(id_operacion)} if _id(id_operacion) else None
    archivos = {"file": (nombre, contenido, "application/pdf")}
    return _llamar("POST", "/api/v1/analizar-pdf", client, files=archivos, data=datos)
