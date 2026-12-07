"""Tests del cliente HTTP de la interfaz web (SPEC §8, U1 y U2).

Usan httpx.MockTransport: no necesitan Streamlit, ni la API arrancada, ni red.
"""

import json

import httpx
import pytest

from ui.api_client import (
    ErrorAPI,
    analizar_pdf,
    analizar_texto,
    formatear_euros,
    obtener_estado,
)

RESPUESTA_OK = {
    "id_operacion": "CIB-UI-0001",
    "importe_euros": 2500000.0,
    "plazo_meses": 60,
    "tipo_interes": "FIJO 3,90%",
    "clausulas_criticas": [],
    "nivel_riesgo": "BAJO",
    "requiere_revision_humana": True,
    "motivo_revision": "Importe 2.500.000,00 € superior al umbral de 1.000.000,00 €",
    "modo_ejecucion": "mock",
}


def _cliente(manejador) -> httpx.Client:
    return httpx.Client(base_url="http://api-test", transport=httpx.MockTransport(manejador))


# U1 -----------------------------------------------------------------------------------
def test_analizar_texto_envia_json_al_endpoint_correcto():
    peticiones = []

    def manejador(req: httpx.Request) -> httpx.Response:
        peticiones.append(req)
        return httpx.Response(200, json=RESPUESTA_OK)

    resultado = analizar_texto("texto del contrato", "  CIB-UI-0001 ", client=_cliente(manejador))

    assert resultado == RESPUESTA_OK
    req = peticiones[0]
    assert req.method == "POST"
    assert req.url.path == "/api/v1/analizar-contrato"
    assert json.loads(req.content) == {
        "texto_contrato": "texto del contrato",
        "id_operacion": "CIB-UI-0001",
    }


def test_analizar_texto_omite_id_operacion_vacio():
    cuerpos = []

    def manejador(req: httpx.Request) -> httpx.Response:
        cuerpos.append(json.loads(req.content))
        return httpx.Response(200, json=RESPUESTA_OK)

    analizar_texto("texto del contrato", "   ", client=_cliente(manejador))
    assert cuerpos == [{"texto_contrato": "texto del contrato"}]


def test_analizar_pdf_envia_multipart_con_tipo_pdf():
    peticiones = []

    def manejador(req: httpx.Request) -> httpx.Response:
        peticiones.append(req)
        return httpx.Response(200, json=RESPUESTA_OK)

    analizar_pdf("contrato.pdf", b"%PDF-1.4 ...", "CIB-UI-0001", client=_cliente(manejador))

    req = peticiones[0]
    assert req.url.path == "/api/v1/analizar-pdf"
    assert req.headers["content-type"].startswith("multipart/form-data")
    cuerpo = req.read()
    assert b'filename="contrato.pdf"' in cuerpo
    assert b"Content-Type: application/pdf" in cuerpo
    assert b"%PDF-1.4 ..." in cuerpo
    assert b'name="id_operacion"' in cuerpo and b"CIB-UI-0001" in cuerpo


def test_analizar_pdf_sin_id_no_envia_campo():
    cuerpos = []

    def manejador(req: httpx.Request) -> httpx.Response:
        cuerpos.append(req.read())
        return httpx.Response(200, json=RESPUESTA_OK)

    analizar_pdf("contrato.pdf", b"%PDF-1.4", None, client=_cliente(manejador))
    assert b'name="id_operacion"' not in cuerpos[0]


def test_obtener_estado():
    def manejador(req: httpx.Request) -> httpx.Response:
        assert req.url.path == "/health"
        return httpx.Response(200, json={"status": "ok", "modo": "mock"})

    assert obtener_estado(client=_cliente(manejador))["modo"] == "mock"


# U2 -----------------------------------------------------------------------------------
@pytest.mark.parametrize("codigo", [400, 502])
def test_error_con_detail_texto(codigo):
    def manejador(req: httpx.Request) -> httpx.Response:
        return httpx.Response(codigo, json={"detail": "El archivo PDF está vacío."})

    with pytest.raises(ErrorAPI) as exc:
        analizar_texto("x" * 30, client=_cliente(manejador))
    assert exc.value.status_code == codigo
    assert exc.value.mensaje == "El archivo PDF está vacío."


def test_error_422_lista_un_mensaje_por_campo():
    detalle = [
        {"loc": ["body", "texto_contrato"], "msg": "String should have at least 20 characters"},
        {"loc": ["body", "id_operacion"], "msg": "String should have at most 64 characters"},
    ]

    def manejador(req: httpx.Request) -> httpx.Response:
        return httpx.Response(422, json={"detail": detalle})

    with pytest.raises(ErrorAPI) as exc:
        analizar_texto("corto", client=_cliente(manejador))
    assert exc.value.status_code == 422
    assert "texto_contrato: String should have at least 20 characters" in exc.value.mensaje
    assert "id_operacion: String should have at most 64 characters" in exc.value.mensaje


def test_error_sin_json():
    def manejador(req: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="Internal Server Error")

    with pytest.raises(ErrorAPI) as exc:
        obtener_estado(client=_cliente(manejador))
    assert "HTTP 500" in exc.value.mensaje


def test_api_no_accesible():
    def manejador(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("conexión rechazada", request=req)

    with pytest.raises(ErrorAPI) as exc:
        obtener_estado(client=_cliente(manejador))
    assert "No se puede conectar con la API" in exc.value.mensaje
    assert exc.value.status_code is None


def test_timeout():
    def manejador(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("lento", request=req)

    with pytest.raises(ErrorAPI) as exc:
        analizar_texto("x" * 30, client=_cliente(manejador))
    assert "no respondió a tiempo" in exc.value.mensaje


def test_formatear_euros():
    assert formatear_euros(2500000) == "2.500.000,00 €"
    assert formatear_euros(999.5) == "999,50 €"
