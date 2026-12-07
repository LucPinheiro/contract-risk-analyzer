"""Tests de la API (SPEC §6). Usan fastapi.testclient.TestClient (HTTPX)."""

import json
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient

from app import analyzer
from app.main import app

ENDPOINT = "/api/v1/analizar-contrato"
OLLAMA_URL = "http://ollama-test:11434"
OLLAMA_MODELO = "qwen2.5:7b"

CONTRATO_BAJO_500K = (
    "Contrato de préstamo bilateral por importe de 500.000,00 € a un plazo de 36 meses, "
    "tipo de interés Euríbor a 12 meses + 1,50%. Amortización lineal trimestral."
)
CONTRATO_BAJO_2_5M = (
    "Contrato de préstamo corporativo por importe de 2.500.000 euros a un plazo de 5 años, "
    "tipo fijo del 3,90%. Amortización bullet a vencimiento."
)
CONTRATO_ALTO_800K = (
    "Préstamo sindicado por importe de EUR 800.000 a un plazo de 48 meses, tipo de interés "
    "Euríbor a 6 meses + 2,25%. Se pacta una cláusula de Cross-Default con otras deudas del "
    "acreditado, una cláusula de Cambio de Control y supuestos de Vencimiento Anticipado."
)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("APP_MODE", "mock")
    return TestClient(app)


@pytest.fixture
def client_ollama(monkeypatch):
    monkeypatch.setenv("APP_MODE", "ollama")
    monkeypatch.setenv("OLLAMA_BASE_URL", OLLAMA_URL)
    monkeypatch.setenv("OLLAMA_MODEL", OLLAMA_MODELO)
    return TestClient(app)


@pytest.fixture
def client_anthropic(monkeypatch):
    monkeypatch.setenv("APP_MODE", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    return TestClient(app)


def _respuesta_ollama(contenido: dict | str) -> MagicMock:
    """Simula el httpx.Response de POST /api/chat con stream=false."""
    if isinstance(contenido, dict):
        contenido = json.dumps(contenido)
    resp = MagicMock(status_code=200)
    resp.raise_for_status.return_value = None
    resp.json.return_value = {
        "model": OLLAMA_MODELO,
        "message": {"role": "assistant", "content": contenido},
        "done": True,
    }
    return resp


# ======================================================================================
# Modo MOCK
# ======================================================================================
# T1 -----------------------------------------------------------------------------------
def test_health_ok(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["modo"] == "mock"
    assert "modelo" not in body


# R1 -----------------------------------------------------------------------------------
def test_raiz_redirige_a_docs(client):
    resp = client.get("/", follow_redirects=False)
    assert resp.status_code == 307
    assert resp.headers["location"] == "/docs"


# R2 -----------------------------------------------------------------------------------
def test_favicon_png_e_ico_devuelven_la_logomarca(client):
    for ruta in ("/favicon.png", "/favicon.ico"):
        resp = client.get(ruta)
        assert resp.status_code == 200
        assert resp.headers["content-type"] == "image/png"
        assert resp.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_favicon_no_aparece_en_el_esquema(client):
    rutas = client.get("/openapi.json").json()["paths"]
    assert "/favicon.png" not in rutas and "/favicon.ico" not in rutas


def test_docs_y_redoc_usan_favicon_propio(client):
    for ruta in ("/docs", "/redoc"):
        resp = client.get(ruta)
        assert resp.status_code == 200
        assert 'href="/favicon.png"' in resp.text
        assert "fastapi.tiangolo.com/img/favicon" not in resp.text


# T2 -----------------------------------------------------------------------------------
def test_riesgo_bajo_importe_menor_umbral_no_requiere_revision(client):
    resp = client.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_500K, "id_operacion": "OP-T2"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["id_operacion"] == "OP-T2"
    assert body["importe_euros"] == 500_000.0
    assert body["plazo_meses"] == 36
    assert body["tipo_interes"] == "EURIBOR 12M + 1,50%"
    assert body["clausulas_criticas"] == []
    assert body["nivel_riesgo"] == "BAJO"
    assert body["requiere_revision_humana"] is False
    assert body["motivo_revision"] is None
    assert body["modo_ejecucion"] == "mock"


# T3 -----------------------------------------------------------------------------------
def test_riesgo_bajo_importe_mayor_umbral_requiere_revision(client):
    resp = client.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_2_5M})
    assert resp.status_code == 200
    body = resp.json()
    assert body["importe_euros"] == 2_500_000.0
    assert body["plazo_meses"] == 60
    assert body["tipo_interes"] == "FIJO 3,90%"
    assert body["nivel_riesgo"] == "BAJO"
    assert body["requiere_revision_humana"] is True
    assert "umbral" in body["motivo_revision"]
    assert "ALTO" not in body["motivo_revision"]
    assert body["id_operacion"].startswith("OP-")


# T4 -----------------------------------------------------------------------------------
def test_clausulas_criticas_riesgo_alto_requiere_revision(client):
    resp = client.post(ENDPOINT, json={"texto_contrato": CONTRATO_ALTO_800K})
    assert resp.status_code == 200
    body = resp.json()
    assert body["importe_euros"] == 800_000.0  # por debajo del umbral: la regla salta por riesgo
    assert body["plazo_meses"] == 48
    assert set(body["clausulas_criticas"]) == {"cross-default", "cambio de control", "vencimiento anticipado"}
    assert body["nivel_riesgo"] == "ALTO"
    assert body["requiere_revision_humana"] is True
    assert body["motivo_revision"] == "Nivel de riesgo ALTO"


# T5a ----------------------------------------------------------------------------------
def test_texto_demasiado_corto_devuelve_422(client):
    resp = client.post(ENDPOINT, json={"texto_contrato": "demasiado corto"})
    assert resp.status_code == 422


def test_campo_obligatorio_ausente_devuelve_422(client):
    resp = client.post(ENDPOINT, json={"id_operacion": "OP-1"})
    assert resp.status_code == 422


# T6 / T7 ------------------------------------------------------------------------------
def test_contrato_sin_importe_devuelve_400(client):
    texto = "Contrato de préstamo corporativo a un plazo de 24 meses sin importe definido."
    resp = client.post(ENDPOINT, json={"texto_contrato": texto})
    assert resp.status_code == 400
    assert "importe" in resp.json()["detail"]


def test_importe_exactamente_en_umbral_no_requiere_revision(client):
    texto = "Préstamo por importe de 1.000.000,00 € a un plazo de 24 meses, tipo fijo del 4%."
    resp = client.post(ENDPOINT, json={"texto_contrato": texto})
    assert resp.status_code == 200
    assert resp.json()["requiere_revision_humana"] is False


# E2 -----------------------------------------------------------------------------------
def test_importe_con_punto_decimal_dispara_revision(client):
    """Antes de la v0.6.2 '2500000.50 euros' se leía como 50 € y el contrato no se marcaba."""
    texto = "Préstamo corporativo por importe de 2500000.50 euros a un plazo de 36 meses, tipo fijo del 4%."
    resp = client.post(ENDPOINT, json={"texto_contrato": texto})
    assert resp.status_code == 200
    body = resp.json()
    assert body["importe_euros"] == 2_500_000.5
    assert body["requiere_revision_humana"] is True


# ======================================================================================
# Modo OLLAMA (LLM local) — simulado con unittest.mock.patch
# ======================================================================================
def test_health_modo_ollama_muestra_modelo(client_ollama):
    body = client_ollama.get("/health").json()
    assert body["modo"] == "ollama"
    assert body["modelo"] == OLLAMA_MODELO


# O1 -----------------------------------------------------------------------------------
def test_ollama_respuesta_exitosa_aplica_regla_importe(client_ollama):
    """El modelo local dice riesgo BAJO, pero el importe > 1 M€ obliga a revisión (Pydantic)."""
    salida_modelo = {
        "importe_euros": 2_500_000.0,
        "plazo_meses": 60,
        "tipo_interes": "FIJO 3,90%",
        "clausulas_criticas": [],
        "nivel_riesgo": "BAJO",
    }
    with patch("app.analyzer.httpx.post", return_value=_respuesta_ollama(salida_modelo)) as mock_post:
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_2_5M})

    assert resp.status_code == 200
    body = resp.json()
    assert body["modo_ejecucion"] == "ollama"
    assert body["importe_euros"] == 2_500_000.0
    assert body["nivel_riesgo"] == "BAJO"
    assert body["requiere_revision_humana"] is True
    assert "umbral" in body["motivo_revision"]

    # Contrato con Ollama: POST {base}/api/chat, format=json, stream=false
    mock_post.assert_called_once()
    url = mock_post.call_args.args[0]
    payload = mock_post.call_args.kwargs["json"]
    assert url == f"{OLLAMA_URL}/api/chat"
    assert payload["model"] == OLLAMA_MODELO
    assert payload["format"] == "json"
    assert payload["stream"] is False
    assert payload["messages"][0]["role"] == "system"
    assert CONTRATO_BAJO_2_5M in payload["messages"][1]["content"]


# C1 -----------------------------------------------------------------------------------
def test_ollama_riesgo_infravalorado_se_eleva_y_exige_revision(client_ollama):
    """Caso real con llama3.2:3b: 3 cláusulas (2 + 2 + 1 = 5 puntos) y el modelo dice MEDIO.

    Con importe < 1 M€, sin la consolidación (SPEC §3.1) el contrato no se marcaría.
    """
    salida_modelo = {
        "importe_euros": 800_000.0,
        "plazo_meses": 48,
        "tipo_interes": "EURIBOR 6M + 2,25%",
        "clausulas_criticas": ["cross-default", "cambio de control", "vencimiento anticipado"],
        "evidencias": {
            "cross-default": "Se pacta una cláusula de Cross-Default con otras deudas del acreditado",
            "cambio de control": "una cláusula de Cambio de Control",
            "vencimiento anticipado": "supuestos de Vencimiento Anticipado",
        },
        "nivel_riesgo": "MEDIO",
    }
    with patch("app.analyzer.httpx.post", return_value=_respuesta_ollama(salida_modelo)):
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": CONTRATO_ALTO_800K})

    assert resp.status_code == 200
    body = resp.json()
    assert body["nivel_riesgo"] == "ALTO"
    assert body["requiere_revision_humana"] is True
    assert body["motivo_revision"] == "Nivel de riesgo ALTO"


# X1 -----------------------------------------------------------------------------------
def test_ollama_omite_clausulas_e_importe_se_contrasta_con_reglas(client_ollama):
    """El modelo no ve ninguna cláusula y lee 80.000 € en vez de 800.000 € (SPEC §3.2)."""
    salida_modelo = {
        "importe_euros": 80_000.0,
        "plazo_meses": 48,
        "tipo_interes": "EURIBOR 6M + 2,25%",
        "clausulas_criticas": [],
        "nivel_riesgo": "BAJO",
    }
    with patch("app.analyzer.httpx.post", return_value=_respuesta_ollama(salida_modelo)):
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": CONTRATO_ALTO_800K})

    assert resp.status_code == 200
    body = resp.json()
    assert body["clausulas_criticas"] == ["vencimiento anticipado", "cambio de control", "cross-default"]
    assert body["nivel_riesgo"] == "ALTO"
    assert body["importe_euros"] == 800_000.0
    assert body["requiere_revision_humana"] is True
    assert body["motivo_revision"] == (
        "Nivel de riesgo ALTO; Discrepancia en el importe: LLM 80.000,00 € frente a "
        "extracción por reglas 800.000,00 €"
    )


# X4 -----------------------------------------------------------------------------------
def test_ollama_importe_con_ceros_de_mas_muestra_el_del_texto(client_ollama):
    """Caso real con llama3.2:3b: '1.000,00 €' leído como 1.000.000 € (SPEC §3.2, v0.6.3)."""
    texto = (
        "Contrato de préstamo corporativo por importe de 1.000,00 € a un plazo de 60 meses, tipo "
        "de interés Euríbor a 12 meses + 1,75%. Incluye cláusula de cross-default, cambio de "
        "control y vencimiento anticipado."
    )
    salida_modelo = {
        "importe_euros": 1_000_000.0,
        "plazo_meses": 60,
        "tipo_interes": "EURIBOR 12M + 1,75%",
        "clausulas_criticas": ["cross-default", "cambio de control", "vencimiento anticipado"],
        "nivel_riesgo": "ALTO",
    }
    with patch("app.analyzer.httpx.post", return_value=_respuesta_ollama(salida_modelo)):
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": texto})

    assert resp.status_code == 200
    body = resp.json()
    assert body["importe_euros"] == 1_000.0
    assert body["nivel_riesgo"] == "ALTO"
    assert body["requiere_revision_humana"] is True
    assert body["motivo_revision"] == (
        "Nivel de riesgo ALTO; Discrepancia en el importe: LLM 1.000.000,00 € frente a "
        "extracción por reglas 1.000,00 €"
    )


# V1 -----------------------------------------------------------------------------------
def test_ollama_clausula_inventada_se_descarta(client_ollama):
    """Caso real con llama3.2:3b: inventa 'vencimiento anticipado' en un contrato sin cláusulas
    y lo clasifica MEDIO. Sin cita verificable, se descarta y el riesgo es BAJO (SPEC §3.1)."""
    salida_modelo = {
        "importe_euros": 500_000.0,
        "plazo_meses": 36,
        "tipo_interes": "EURIBOR 12M + 1,50%",
        "clausulas_criticas": ["vencimiento anticipado"],
        "evidencias": {"vencimiento anticipado": "El banco podrá declarar el vencimiento anticipado"},
        "nivel_riesgo": "MEDIO",
    }
    with patch("app.analyzer.httpx.post", return_value=_respuesta_ollama(salida_modelo)):
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_500K})

    assert resp.status_code == 200
    body = resp.json()
    assert body["clausulas_criticas"] == []
    assert body["nivel_riesgo"] == "BAJO"
    assert body["requiere_revision_humana"] is False
    assert "evidencias" not in body  # dato interno: no forma parte de la API


# O2 -----------------------------------------------------------------------------------
def test_ollama_connect_error_devuelve_502(client_ollama):
    with patch("app.analyzer.httpx.post", side_effect=httpx.ConnectError("Connection refused")):
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_500K})

    assert resp.status_code == 502
    detalle = resp.json()["detail"]
    assert "Ollama" in detalle and "no disponible" in detalle
    assert OLLAMA_URL in detalle


# O3 -----------------------------------------------------------------------------------
def test_ollama_timeout_devuelve_502(client_ollama):
    with patch("app.analyzer.httpx.post", side_effect=httpx.ReadTimeout("timed out")):
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_500K})
    assert resp.status_code == 502
    assert "timeout" in resp.json()["detail"]


def test_ollama_json_mal_formado_devuelve_502(client_ollama):
    with patch("app.analyzer.httpx.post", return_value=_respuesta_ollama("{importe: 2.5M, ...")):
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_500K})
    assert resp.status_code == 502
    assert "JSON" in resp.json()["detail"]


def test_ollama_modelo_no_descargado_devuelve_502(client_ollama):
    peticion = httpx.Request("POST", f"{OLLAMA_URL}/api/chat")
    respuesta_404 = httpx.Response(404, request=peticion)
    with patch("app.analyzer.httpx.post", return_value=respuesta_404):
        resp = client_ollama.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_500K})
    assert resp.status_code == 502
    assert f"ollama pull {OLLAMA_MODELO}" in resp.json()["detail"]


# ======================================================================================
# Modo ANTHROPIC (preparado) — sin red
# ======================================================================================
def test_anthropic_sin_api_key_devuelve_502(monkeypatch):
    monkeypatch.setenv("APP_MODE", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    resp = TestClient(app).post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_500K})
    assert resp.status_code == 502
    assert "ANTHROPIC_API_KEY" in resp.json()["detail"]


def test_anthropic_fallo_conexion_devuelve_502(client_anthropic, monkeypatch):
    def fallo(self, texto):
        raise ConnectionError("timeout simulado")

    monkeypatch.setattr(analyzer.AnthropicExtractor, "_invocar_proveedor", fallo)
    resp = client_anthropic.post(ENDPOINT, json={"texto_contrato": CONTRATO_BAJO_500K})
    assert resp.status_code == 502
    assert "clave-de-prueba" not in resp.text  # no se filtra la API key


def test_anthropic_respuesta_valida_aplica_gobernanza(client_anthropic, monkeypatch):
    """Aunque el LLM no pida revisión, la regla la fuerza por riesgo ALTO."""
    monkeypatch.setattr(
        analyzer.AnthropicExtractor,
        "_invocar_proveedor",
        lambda self, t: (
            '```json\n{"importe_euros": 800000, "plazo_meses": 48, "tipo_interes": "EURIBOR 6M + 2,25%",'
            ' "clausulas_criticas": ["cross-default", "cambio de control"],'
            ' "evidencias": {"cross-default": "Se pacta una cláusula de Cross-Default con otras deudas",'
            ' "cambio de control": "una cláusula de Cambio de Control"}, "nivel_riesgo": "ALTO"}\n```'
        ),
    )
    resp = client_anthropic.post(ENDPOINT, json={"texto_contrato": CONTRATO_ALTO_800K})
    assert resp.status_code == 200
    body = resp.json()
    assert body["modo_ejecucion"] == "anthropic"
    assert body["requiere_revision_humana"] is True
    assert body["motivo_revision"] == "Nivel de riesgo ALTO"


# ======================================================================================
# Análisis desde PDF (SPEC §2.3) — modo MOCK
# ======================================================================================
ENDPOINT_PDF = "/api/v1/analizar-pdf"

CONTRATO_PDF_2_5M = (
    "Contrato de prestamo corporativo por importe de 2.500.000 euros a un plazo de 60 meses, "
    "tipo fijo del 3,90%. Amortizacion bullet a vencimiento."
)


def _pdf_en_memoria(texto: str | None) -> bytes:
    """Genera un PDF mínimo válido (1 página, Helvetica). Sin texto si `texto` es None.

    Se escribe a mano para no añadir una dependencia solo para tests; las posiciones
    de la tabla xref se calculan sobre los bytes reales.
    """
    if texto is None:
        stream = b""
    else:
        escapado = texto.replace("\\", "\\\\").replace("(", r"\(").replace(")", r"\)")
        stream = f"BT /F1 10 Tf 40 800 Td ({escapado}) Tj ET".encode("latin-1")
    objetos = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objetos, start=1):
        offsets.append(len(pdf))
        pdf += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    inicio_xref = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objetos) + 1)
    for off in offsets:
        pdf += b"%010d 00000 n \n" % off
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objetos) + 1,
        inicio_xref,
    )
    return bytes(pdf)


# P1 -----------------------------------------------------------------------------------
def test_pdf_valido_importe_mayor_umbral_requiere_revision(client):
    pdf = _pdf_en_memoria(CONTRATO_PDF_2_5M)
    resp = client.post(
        ENDPOINT_PDF,
        files={"file": ("contrato.pdf", pdf, "application/pdf")},
        data={"id_operacion": "CIB-PDF-0001"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id_operacion"] == "CIB-PDF-0001"
    assert body["importe_euros"] == 2_500_000.0
    assert body["plazo_meses"] == 60
    assert body["requiere_revision_humana"] is True
    assert "superior al umbral" in body["motivo_revision"]
    assert body["modo_ejecucion"] == "mock"


def test_pdf_sin_id_operacion_genera_uno(client):
    pdf = _pdf_en_memoria(CONTRATO_PDF_2_5M)
    resp = client.post(ENDPOINT_PDF, files={"file": ("CONTRATO.PDF", pdf, "application/pdf")})
    assert resp.status_code == 200, resp.text
    assert resp.json()["id_operacion"].startswith("OP-")


# P2 -----------------------------------------------------------------------------------
def test_pdf_extension_invalida_devuelve_400(client):
    resp = client.post(
        ENDPOINT_PDF,
        files={"file": ("contrato.txt", CONTRATO_PDF_2_5M.encode(), "text/plain")},
    )
    assert resp.status_code == 400
    assert ".pdf" in resp.json()["detail"]


# P5 -----------------------------------------------------------------------------------
def test_pdf_mime_invalido_devuelve_400(client):
    pdf = _pdf_en_memoria(CONTRATO_PDF_2_5M)
    resp = client.post(ENDPOINT_PDF, files={"file": ("contrato.pdf", pdf, "text/plain")})
    assert resp.status_code == 400
    assert "Tipo de contenido" in resp.json()["detail"]


# P3 -----------------------------------------------------------------------------------
def test_pdf_vacio_devuelve_400(client):
    resp = client.post(ENDPOINT_PDF, files={"file": ("contrato.pdf", b"", "application/pdf")})
    assert resp.status_code == 400
    assert "vacío" in resp.json()["detail"]


@pytest.mark.parametrize(
    "contenido",
    [
        b"esto no es un pdf, solo texto plano con extension .pdf",
        b"%PDF-1.4\n%%basura sin objetos ni xref",
        _pdf_en_memoria(CONTRATO_PDF_2_5M)[:60],  # PDF truncado
    ],
    ids=["sin_firma", "firma_sin_estructura", "truncado"],
)
def test_pdf_corrupto_devuelve_400(client, contenido):
    resp = client.post(
        ENDPOINT_PDF, files={"file": ("contrato.pdf", contenido, "application/pdf")}
    )
    assert resp.status_code == 400
    assert resp.json()["detail"]


# P4 -----------------------------------------------------------------------------------
def test_pdf_sin_texto_devuelve_400(client):
    pdf = _pdf_en_memoria(None)  # como un escaneado sin OCR: página sin capa de texto
    resp = client.post(ENDPOINT_PDF, files={"file": ("escaneado.pdf", pdf, "application/pdf")})
    assert resp.status_code == 400
    assert "OCR" in resp.json()["detail"]


def test_pdf_falta_archivo_devuelve_422(client):
    resp = client.post(ENDPOINT_PDF, data={"id_operacion": "CIB-PDF-0002"})
    assert resp.status_code == 422
