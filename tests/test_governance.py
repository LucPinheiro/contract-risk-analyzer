"""Tests unitarios: la regla de gobernanza vive en el esquema y el extractor mock es coherente."""

import pytest
from pydantic import ValidationError

from app.analyzer import (
    ContratoInvalidoError,
    MockExtractor,
    clasificar_riesgo,
    calcular_riesgo,
    verificar_evidencias,
    extraer_importe,
    extraer_plazo_meses,
    extraer_tipo_interes,
    _normalizar,
)
from app.schemas import AnalisisContratoResponse, ContratoRequest, ExtraccionContrato


def _respuesta(**overrides):
    base = dict(
        id_operacion="OP-1",
        importe_euros=500_000.0,
        plazo_meses=12,
        tipo_interes="FIJO 4%",
        clausulas_criticas=[],
        nivel_riesgo="BAJO",
        requiere_revision_humana=False,
        motivo_revision=None,
        modo_ejecucion="mock",
    )
    base.update(overrides)
    return AnalisisContratoResponse(**base)


# --- Regla de gobernanza en el esquema ----------------------------------------------
def test_gobernanza_fuerza_revision_si_riesgo_alto_aunque_extractor_diga_false():
    r = _respuesta(nivel_riesgo="ALTO", requiere_revision_humana=False)
    assert r.requiere_revision_humana is True
    assert r.motivo_revision == "Nivel de riesgo ALTO"


def test_gobernanza_fuerza_revision_si_importe_supera_umbral():
    r = _respuesta(importe_euros=1_000_000.01)
    assert r.requiere_revision_humana is True
    assert "1.000.000,01 €" in r.motivo_revision


def test_gobernanza_ambos_motivos():
    r = _respuesta(nivel_riesgo="ALTO", importe_euros=5_000_000.0)
    assert r.motivo_revision.startswith("Nivel de riesgo ALTO; Importe 5.000.000,00 €")


def test_gobernanza_umbral_exacto_no_dispara():
    r = _respuesta(importe_euros=1_000_000.0)
    assert r.requiere_revision_humana is False
    assert r.motivo_revision is None


def test_gobernanza_nunca_desescala_peticion_del_extractor():
    r = _respuesta(nivel_riesgo="MEDIO", requiere_revision_humana=True)
    assert r.requiere_revision_humana is True
    assert r.motivo_revision == "Revisión solicitada por el extractor"


def test_gobernanza_es_idempotente():
    r = _respuesta(nivel_riesgo="ALTO", importe_euros=2_000_000.0)
    r2 = AnalisisContratoResponse.model_validate(r.model_dump())
    assert r2 == r


def test_esquema_rechaza_nivel_riesgo_invalido():
    with pytest.raises(ValidationError):
        _respuesta(nivel_riesgo="CRITICO")


def test_request_rechaza_texto_corto_y_campos_extra():
    with pytest.raises(ValidationError):
        ContratoRequest(texto_contrato="corto")
    with pytest.raises(ValidationError):
        ContratoRequest(texto_contrato="x" * 30, campo_extra="no")


# --- Extractor mock -----------------------------------------------------------------
@pytest.mark.parametrize(
    "texto, esperado",
    [
        ("importe de 2.500.000,00 €", 2_500_000.0),
        ("importe de 750.000 euros", 750_000.0),
        ("EUR 1.200.000", 1_200_000.0),
        ("€ 300.000", 300_000.0),
        ("un importe de 2,5 millones de euros", 2_500_000.0),
        ("tramo A de 400.000 € y tramo B de 900.000 €", 900_000.0),  # se toma el mayor
        ("sin cifras monetarias", None),
        # E1 — punto decimal y separadores de estilo inglés (SPEC §3, v0.6.2)
        ("importe de 1000.00 €", 1_000.0),
        ("importe de 2500000.50 euros", 2_500_000.5),
        ("importe de 2,500,000.00 €", 2_500_000.0),
        ("importe de 1,000.50 €", 1_000.5),
        ("importe de 1.000,50 €", 1_000.5),
        ("importe de 1000,5 euros", 1_000.5),
        ("importe de 1,000 €", 1_000.0),
        ("EUR 1000.00", 1_000.0),
        ("importe de 12.5 millones de euros", 12_500_000.0),
    ],
)
def test_extraer_importe(texto, esperado):
    assert extraer_importe(texto) == esperado


def test_plazo_ignora_referencia_euribor():
    t = _normalizar("Tipo Euríbor a 12 meses + 1,75%, con un plazo de cinco (5) años.")
    assert extraer_plazo_meses(t) == 60


def test_tipo_interes():
    assert extraer_tipo_interes(_normalizar("Euríbor a 3 meses + 0,95 %")) == "EURIBOR 3M + 0,95%"
    assert extraer_tipo_interes(_normalizar("tipo de interés fijo del 4,25%")) == "FIJO 4,25%"
    assert extraer_tipo_interes(_normalizar("sin tipo")) == "NO_DETECTADO"


@pytest.mark.parametrize("puntuacion, nivel", [(0, "BAJO"), (1, "MEDIO"), (2, "MEDIO"), (3, "ALTO"), (6, "ALTO")])
def test_clasificar_riesgo(puntuacion, nivel):
    assert clasificar_riesgo(puntuacion) == nivel


def test_mock_detecta_clausulas_sin_tildes_y_sinonimos():
    texto = (
        "Prestamo por 600.000 euros a 24 meses con garantia hipotecaria e "
        "incumplimiento cruzado (cross default)."
    )
    ext = MockExtractor().extraer(texto)
    assert ext.clausulas_criticas == ["garantía hipotecaria", "cross-default"]
    assert ext.nivel_riesgo == "ALTO"  # 1 + 2 = 3


def test_mock_sin_plazo_lanza_contrato_invalido():
    with pytest.raises(ContratoInvalidoError):
        MockExtractor().extraer("Préstamo por importe de 600.000 euros sin plazo pactado.")


# --- Normalización de salidas de LLM (ExtraccionContrato) ---------------------------


@pytest.mark.parametrize(
    "valor, esperado",
    [("2.500.000,00 €", 2_500_000.0), ("2.500.000", 2_500_000.0), ("750.000", 750_000.0),
     ("1500000.5", 1_500_000.5), (1_200_000, 1_200_000.0)],
)
def test_extraccion_llm_normaliza_importe(valor, esperado):
    ext = ExtraccionContrato(importe_euros=valor, plazo_meses=12, nivel_riesgo="BAJO")
    assert ext.importe_euros == esperado


def test_extraccion_llm_normaliza_riesgo_y_clausulas():
    ext = ExtraccionContrato(
        importe_euros=100_000,
        plazo_meses=12,
        nivel_riesgo=" alto ",
        tipo_interes="",
        clausulas_criticas=["Garantia Hipotecaria", "Cross Default", "pari passu", "cross-default"],
    )
    assert ext.nivel_riesgo == "ALTO"
    assert ext.tipo_interes == "NO_DETECTADO"
    assert ext.clausulas_criticas == ["garantía hipotecaria", "cross-default"]


# C2 — Riesgo calculado por el código (SPEC §3.1) ----------------------------------------
def _extraccion(clausulas, nivel, evidencias=None):
    return ExtraccionContrato(
        importe_euros=500_000.0,
        plazo_meses=12,
        clausulas_criticas=clausulas,
        evidencias=evidencias or {},
        nivel_riesgo=nivel,
    )


@pytest.mark.parametrize(
    "clausulas, propuesto, esperado",
    [
        (["cross-default", "cambio de control", "vencimiento anticipado"], "MEDIO", "ALTO"),
        (["cross-default", "garantía hipotecaria"], "BAJO", "ALTO"),  # 2 + 1 = 3
        (["vencimiento anticipado"], "BAJO", "MEDIO"),
        (["cross-default"], "MEDIO", "MEDIO"),  # coherente
        ([], "ALTO", "BAJO"),  # sin cláusulas no hay base para ALTO (cambio de la v0.7.0)
        (["vencimiento anticipado"], "ALTO", "MEDIO"),
    ],
)
def test_nivel_se_calcula_siempre_desde_las_clausulas(clausulas, propuesto, esperado):
    assert calcular_riesgo(_extraccion(clausulas, propuesto), "ollama").nivel_riesgo == esperado


def test_nivel_no_cuenta_dos_veces_una_clausula_repetida():
    ext = _extraccion(["vencimiento anticipado", "vencimiento anticipado"], "BAJO")
    assert calcular_riesgo(ext, "ollama").nivel_riesgo == "MEDIO"  # 1 punto, no 2


# V1–V3 — Verificación de la cita literal (SPEC §3.1) -------------------------------------
TEXTO_V = (
    "Préstamo por importe de 600.000 € a un plazo de 24 meses. Si el accionista mayoritario "
    "deja de ostentar el control de la Sociedad, el Banco podrá exigir el reembolso."
)


def test_verificar_clausula_sin_cita_se_descarta():
    ext = _extraccion(["vencimiento anticipado"], "MEDIO")
    assert verificar_evidencias(ext, TEXTO_V, "ollama").clausulas_criticas == []


def test_verificar_cita_que_no_esta_en_el_texto_se_descarta():
    ext = _extraccion(
        ["vencimiento anticipado"],
        "MEDIO",
        {"vencimiento anticipado": "El banco podrá declarar el vencimiento anticipado del préstamo"},
    )
    assert verificar_evidencias(ext, TEXTO_V, "ollama").clausulas_criticas == []


def test_verificar_clausula_parafraseada_con_cita_se_conserva():
    """V2: las reglas no ven 'cambio de control' aquí; el LLM sí, y lo cita literalmente."""
    ext = _extraccion(
        ["cambio de control"],
        "MEDIO",
        {"cambio de control": "Si el accionista mayoritario deja de ostentar el control de la Sociedad"},
    )
    assert verificar_evidencias(ext, TEXTO_V, "ollama").clausulas_criticas == ["cambio de control"]


def test_verificar_ignora_mayusculas_tildes_puntuacion_y_espacios():
    ext = _extraccion(
        ["cambio de control"],
        "MEDIO",
        {"cambio de control": "«si el ACCIONISTA  mayoritario deja de ostentar el control de la sociedad,»"},
    )
    assert verificar_evidencias(ext, TEXTO_V, "ollama").clausulas_criticas == ["cambio de control"]


def test_verificar_cita_demasiado_corta_no_vale():
    ext = _extraccion(["cambio de control"], "MEDIO", {"cambio de control": "el control"})
    assert verificar_evidencias(ext, TEXTO_V, "ollama").clausulas_criticas == []


def test_evidencias_normaliza_claves_y_descarta_formatos_raros():
    ext = ExtraccionContrato(
        importe_euros=1,
        plazo_meses=1,
        nivel_riesgo="BAJO",
        evidencias={"Cross Default": " frase ", "pari passu": "otra", "cambio de control": 3},
    )
    assert ext.evidencias == {"cross-default": "frase"}
    assert ExtraccionContrato(
        importe_euros=1, plazo_meses=1, nivel_riesgo="BAJO", evidencias=["no", "es", "dict"]
    ).evidencias == {}


# X2 — Contraste con la extracción por reglas (SPEC §3.2) --------------------------------
from app.analyzer import contrastar_con_reglas  # noqa: E402

TEXTO_X = (
    "Préstamo por importe de 600.000 € a un plazo de 24 meses. Se pacta una garantía "
    "hipotecaria sobre el inmueble."
)


def _llm(importe=600_000.0, clausulas=None, nivel="BAJO"):
    return ExtraccionContrato(
        importe_euros=importe, plazo_meses=24, clausulas_criticas=clausulas or [], nivel_riesgo=nivel
    )


def test_contrastar_anade_clausula_omitida_y_reconsolida_riesgo():
    r = contrastar_con_reglas(_llm(), TEXTO_X, "ollama")
    assert r.clausulas_criticas == ["garantía hipotecaria"]
    assert r.nivel_riesgo == "MEDIO"
    assert r.requiere_revision_humana is False


def test_contrastar_descarta_clausula_del_llm_sin_cita():
    """TEXTO_X no menciona ningún cross-default: la cláusula del LLM es inventada."""
    r = contrastar_con_reglas(_llm(clausulas=["cross-default"], nivel="ALTO"), TEXTO_X, "ollama")
    assert r.clausulas_criticas == ["garantía hipotecaria"]
    assert r.nivel_riesgo == "MEDIO"


def test_contrastar_importe_menor_del_llm_se_eleva_y_exige_revision():
    r = contrastar_con_reglas(_llm(importe=60_000.0), TEXTO_X, "ollama")
    assert r.importe_euros == 600_000.0
    assert r.requiere_revision_humana is True
    assert "Discrepancia en el importe" in r.motivo_revision


def test_contrastar_importe_inflado_por_el_llm_informa_el_del_texto_y_exige_revision():
    """X4: el LLM añade ceros (600.000 → 6.000.000). Se informa la cifra del texto."""
    r = contrastar_con_reglas(_llm(importe=6_000_000.0), TEXTO_X, "ollama")
    assert r.importe_euros == 600_000.0
    assert r.requiere_revision_humana is True
    assert "LLM 6.000.000,00 €" in r.motivo_revision
    assert "reglas 600.000,00 €" in r.motivo_revision


def test_contrastar_diferencia_dentro_de_tolerancia_no_es_discrepancia():
    r = contrastar_con_reglas(_llm(importe=600_000.0 * 1.005), TEXTO_X, "ollama")  # 0,5 %
    assert r.requiere_revision_humana is False
    assert r.motivo_revision is None
    assert r.importe_euros == 600_000.0 * 1.005  # sin discrepancia se toma el mayor


def test_contrastar_sin_importe_por_reglas_usa_el_del_llm_sin_aviso():
    texto = "Préstamo de seiscientos mil euros a un plazo de 24 meses sin cláusulas especiales."
    r = contrastar_con_reglas(_llm(importe=600_000.0), texto, "ollama")
    assert r.importe_euros == 600_000.0
    assert r.requiere_revision_humana is False


# X3 -----------------------------------------------------------------------------------
def test_gobernanza_conserva_motivo_del_extractor():
    r = _respuesta(
        nivel_riesgo="ALTO",
        requiere_revision_humana=True,
        motivo_revision="Discrepancia en el importe: X",
    )
    assert r.motivo_revision == "Nivel de riesgo ALTO; Discrepancia en el importe: X"
    # Idempotente: revalidar no duplica motivos.
    r2 = AnalisisContratoResponse.model_validate(r.model_dump())
    assert r2.motivo_revision == r.motivo_revision
