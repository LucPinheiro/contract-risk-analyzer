"""Interfaz web del Contract Risk Analyzer (SPEC §8).

Solo presenta datos: el análisis y la regla de gobernanza los aplica la API.
Ejecutar desde la carpeta ui/: streamlit run app.py
"""

from __future__ import annotations

import base64
from datetime import datetime
from html import escape
from pathlib import Path

import streamlit as st

from api_client import (
    ErrorAPI,
    analizar_pdf,
    analizar_texto,
    formatear_euros,
    obtener_estado,
)
from ficha_pdf import generar_ficha_pdf, nombre_archivo
from textos import AVISO_AFILIACION, DESCRIPCION_CLAUSULAS

# --------------------------------------------------------------------------------------
# Contenido estático (informativo: no interviene en ninguna decisión)
# --------------------------------------------------------------------------------------
EJEMPLOS = {
    "Préstamo sindicado con cláusulas críticas": (
        "Contrato de préstamo corporativo por importe de 2.500.000,00 € a un plazo de 60 meses, "
        "tipo de interés Euríbor a 12 meses + 1,75%. Incluye cláusula de cross-default, cambio "
        "de control y vencimiento anticipado."
    ),
    "Préstamo bilateral sin cláusulas críticas": (
        "Préstamo bilateral por importe de 500.000 euros a un plazo de 3 años, tipo fijo del "
        "4,25%. Amortización lineal trimestral."
    ),
    "Financiación con garantía hipotecaria": (
        "Financiación por importe de 850.000 € a un plazo de 84 meses, tipo de interés Euríbor "
        "a 6 meses + 2,10%. Se constituye garantía hipotecaria sobre la nave industrial del "
        "acreditado."
    ),
}

CLASE_RIESGO = {"BAJO": "bajo", "MEDIO": "medio", "ALTO": "alto"}

# Logomarca del producto (SPEC §8.4)
ASSETS = Path(__file__).resolve().parent / "assets"
ICONO_SRC = "data:image/svg+xml;base64," + base64.b64encode(
    (ASSETS / "icono.svg").read_bytes()
).decode("ascii")

CSS = """
<style>
  /* Escala para pantallas grandes (p. ej. 4K al 100 %): Streamlit dimensiona en rem. */
  @media (min-width: 1800px) { html { font-size: 20px; } }
  @media (min-width: 2600px) { html { font-size: 26px; } }
  @media (min-width: 3400px) { html { font-size: 32px; } }
  [data-testid="stMainBlockContainer"] { max-width: 60rem; padding-top: 1.5rem; }
  [data-testid="stHeader"] { background: transparent; }

  .cra-header {
    background: linear-gradient(120deg, #0B1F3A 0%, #12335F 60%, #1D5FA8 100%);
    color: #fff; border-radius: 10px; padding: 1.4rem 1.6rem; margin-bottom: 1.2rem;
    display: flex; justify-content: space-between; align-items: flex-end; gap: 1rem;
    flex-wrap: wrap; box-shadow: 0 4px 14px rgba(11, 31, 58, .18);
  }
  .cra-brand { display: flex; align-items: center; gap: 1.1rem; }
  .cra-logo { width: 3.6rem; height: 3.6rem; flex-shrink: 0; border-radius: .85rem;
              box-shadow: 0 0 0 1px rgba(255, 255, 255, .22); }
  .cra-kicker { font-size: .75rem; letter-spacing: .08em; text-transform: uppercase;
                color: #9CC3EE; font-weight: 600; }
  .cra-title { font-size: 1.75rem; font-weight: 700; line-height: 1.2; margin: .2rem 0; }
  .cra-sub { font-size: .9rem; color: #C9D8EC; }

  .cra-section { font-size: .78rem; letter-spacing: .06em; text-transform: uppercase;
                 color: #5A6B85; font-weight: 700; margin: 1.4rem 0 .6rem; }

  .cra-op { display: flex; justify-content: space-between; align-items: baseline;
            flex-wrap: wrap; gap: .5rem; margin-bottom: .8rem; }
  .cra-op-id { font-size: 1.25rem; font-weight: 700; color: #10223F; }
  .cra-op-meta { font-size: .8rem; color: #5A6B85; }

  .cra-decision { border-radius: 8px; padding: 1rem 1.2rem; border-left: 6px solid;
                  margin-bottom: 1rem; }
  .cra-decision.review { background: #FDECEC; border-color: #C62828; }
  .cra-decision.ok { background: #E8F5EE; border-color: #2E7D4F; }
  .cra-decision-title { font-weight: 700; font-size: 1.05rem; }
  .cra-decision.review .cra-decision-title { color: #9E1C1C; }
  .cra-decision.ok .cra-decision-title { color: #1F5C3A; }
  .cra-decision ul { margin: .4rem 0 0 1.1rem; padding: 0; color: #3A4A63; font-size: .9rem; }

  .cra-kpis { display: grid; grid-template-columns: repeat(4, 1fr); gap: .75rem; }
  @media (max-width: 900px) { .cra-kpis { grid-template-columns: repeat(2, 1fr); } }
  .cra-kpi { background: #fff; border: 1px solid #D9E0EA; border-radius: 8px;
             padding: .85rem 1rem; }
  .cra-kpi-label { font-size: .72rem; text-transform: uppercase; letter-spacing: .05em;
                   color: #5A6B85; font-weight: 600; }
  .cra-kpi-value { font-size: 1.3rem; font-weight: 700; color: #10223F; margin-top: .25rem;
                   overflow-wrap: anywhere; }
  .cra-kpi-value.sm { font-size: 1.02rem; line-height: 1.9rem; }
  .cra-kpi-note { font-size: .75rem; color: #5A6B85; }

  .cra-pill { display: inline-block; padding: .15rem .7rem; border-radius: 999px;
              font-weight: 700; font-size: 1rem; }
  .cra-pill.bajo { background: #E8F5EE; color: #1F5C3A; }
  .cra-pill.medio { background: #FFF4E0; color: #8A5300; }
  .cra-pill.alto { background: #FDECEC; color: #9E1C1C; }

  .cra-clause { background: #fff; border: 1px solid #D9E0EA; border-radius: 8px;
                padding: .7rem 1rem; margin-bottom: .5rem; }
  .cra-clause-name { font-weight: 700; color: #10223F; }
  .cra-clause-desc { font-size: .85rem; color: #5A6B85; }
  .cra-empty { color: #5A6B85; font-style: italic; }


  .cra-footer { margin-top: 2.5rem; padding-top: 1rem; border-top: 1px solid #D9E0EA;
                font-size: .75rem; color: #7A8AA3; text-align: center; }
</style>
"""

st.set_page_config(
    page_title="Contract Risk Analyzer",
    page_icon=str(ASSETS / "favicon.png"),
    layout="centered",
)
st.markdown(CSS, unsafe_allow_html=True)


def _html(fragmento: str) -> None:
    """Pinta HTML propio. Se compacta en una línea: en Markdown, una línea vacía o indentada
    dentro de un bloque HTML lo cortaría y el resto se vería como código."""
    compacto = " ".join(linea.strip() for linea in fragmento.splitlines() if linea.strip())
    st.markdown(compacto, unsafe_allow_html=True)


# --------------------------------------------------------------------------------------
# Estado del servicio: solo se muestra si la API no responde (SPEC §8.1)
# --------------------------------------------------------------------------------------
@st.cache_data(ttl=15, show_spinner=False)
def _estado() -> dict | str:
    try:
        return obtener_estado()
    except ErrorAPI as exc:
        return exc.mensaje


with st.sidebar:
    st.markdown("### Gobernanza")
    st.caption(
        "Revisión humana **obligatoria** si el riesgo es **ALTO**, si el importe supera "
        "**1.000.000 €** o si el modelo y las reglas discrepan en el importe. "
        "La decisión la toma el servicio; esta pantalla solo la muestra."
    )
    st.markdown("### Niveles de riesgo")
    st.caption(
        "Miden la **complejidad contractual** (cláusulas críticas), no el importe: "
        "🟢 BAJO · 🟠 MEDIO · 🔴 ALTO."
    )


# --------------------------------------------------------------------------------------
# Cabecera
# --------------------------------------------------------------------------------------
_html(
    f"""<div class="cra-header">
          <div class="cra-brand">
            <img class="cra-logo" src="{ICONO_SRC}" alt="">
            <div>
              <div class="cra-kicker">Corporate &amp; Investment Banking · Riesgos</div>
              <div class="cra-title">Contract Risk Analyzer</div>
              <div class="cra-sub">Triaje de contratos de préstamo corporativo.
                Prioriza la revisión; no aprueba ni deniega operaciones.</div>
            </div>
          </div>
        </div>"""
)

estado = _estado()
if not isinstance(estado, dict):
    # El detalle técnico (URL interna, causa) no se muestra al analista.
    st.error(
        "**El servicio de análisis no está disponible en este momento.** "
        "Inténtalo de nuevo en unos minutos; si el problema continúa, avisa a soporte."
    )
    if st.button("Reintentar conexión"):
        _estado.clear()
        st.rerun()


# --------------------------------------------------------------------------------------
# Solicitud
# --------------------------------------------------------------------------------------
def _cargar_ejemplo() -> None:
    st.session_state.texto = EJEMPLOS[st.session_state.ejemplo]


if "texto" not in st.session_state:
    st.session_state.texto = next(iter(EJEMPLOS.values()))

_html('<div class="cra-section">Nueva solicitud de análisis</div>')
with st.container(border=True):
    id_operacion = st.text_input(
        "Identificador de la operación",
        max_chars=64,
        placeholder="Opcional · p. ej. CIB-2026-0042 (si se deja vacío se genera uno)",
    )
    tab_texto, tab_pdf = st.tabs(["Texto del contrato", "Documento PDF"])

    with tab_texto:
        st.selectbox(
            "Cargar un contrato de ejemplo",
            options=list(EJEMPLOS),
            key="ejemplo",
            on_change=_cargar_ejemplo,
        )
        texto = st.text_area("Texto del contrato", key="texto", height=150)
        if st.button("Analizar contrato", type="primary", key="btn_texto"):
            with st.spinner("Analizando contrato…"):
                try:
                    st.session_state.resultado = analizar_texto(texto, id_operacion)
                    st.session_state.error = None
                except ErrorAPI as exc:
                    st.session_state.resultado, st.session_state.error = None, exc.mensaje
            st.session_state.momento = datetime.now()

    with tab_pdf:
        archivo = st.file_uploader(
            "Contrato en PDF con capa de texto (los escaneados sin OCR no se pueden analizar)",
            type=["pdf"],
        )
        if st.button("Analizar PDF", type="primary", key="btn_pdf", disabled=archivo is None):
            with st.spinner(f"Extrayendo y analizando {archivo.name}…"):
                try:
                    st.session_state.resultado = analizar_pdf(
                        archivo.name, archivo.getvalue(), id_operacion
                    )
                    st.session_state.error = None
                except ErrorAPI as exc:
                    st.session_state.resultado, st.session_state.error = None, exc.mensaje
            st.session_state.momento = datetime.now()


# --------------------------------------------------------------------------------------
# Resultado
# --------------------------------------------------------------------------------------
def _plazo(meses: int) -> tuple[str, str]:
    if meses and meses % 12 == 0:
        anos = meses // 12
        return f"{meses} meses", f"{anos} año{'s' if anos != 1 else ''}"
    return f"{meses} meses", ""


def _mostrar_resultado(r: dict) -> None:
    momento: datetime = st.session_state.get("momento") or datetime.now()
    _html('<div class="cra-section">Resultado del triaje</div>')

    _html(
        f"""<div class="cra-op">
              <div class="cra-op-id">Operación {escape(r["id_operacion"])}</div>
              <div class="cra-op-meta">Analizado {escape(momento.strftime("%d/%m/%Y %H:%M"))}</div>
            </div>"""
    )

    if r["requiere_revision_humana"]:
        motivos = [m for m in (r.get("motivo_revision") or "").split("; ") if m]
        items = "".join(f"<li>{escape(m)}</li>" for m in motivos)
        _html(
            f"""<div class="cra-decision review">
                  <div class="cra-decision-title">⚠ Revisión humana obligatoria</div>
                  <ul>{items}</ul>
                </div>"""
        )
    else:
        _html(
            """<div class="cra-decision ok">
                 <div class="cra-decision-title">✓ No requiere revisión humana</div>
                 <ul><li>No se cumple ninguna condición de la regla de gobernanza.</li></ul>
               </div>"""
        )

    plazo, plazo_nota = _plazo(r["plazo_meses"])
    nivel = r["nivel_riesgo"]
    _html(
        f"""<div class="cra-kpis">
              <div class="cra-kpi"><div class="cra-kpi-label">Importe</div>
                <div class="cra-kpi-value">{escape(formatear_euros(r["importe_euros"]))}</div></div>
              <div class="cra-kpi"><div class="cra-kpi-label">Plazo</div>
                <div class="cra-kpi-value">{escape(plazo)}</div>
                <div class="cra-kpi-note">{escape(plazo_nota)}</div></div>
              <div class="cra-kpi"><div class="cra-kpi-label">Tipo de interés</div>
                <div class="cra-kpi-value sm">{escape(r["tipo_interes"])}</div></div>
              <div class="cra-kpi"><div class="cra-kpi-label">Nivel de riesgo</div>
                <div class="cra-kpi-value">
                  <span class="cra-pill {CLASE_RIESGO.get(nivel, "")}">{escape(nivel)}</span>
                </div></div>
            </div>"""
    )

    _html('<div class="cra-section">Cláusulas críticas detectadas</div>')
    if r["clausulas_criticas"]:
        _html(
            "".join(
                f"""<div class="cra-clause">
                      <div class="cra-clause-name">{escape(c)}</div>
                      <div class="cra-clause-desc">{escape(DESCRIPCION_CLAUSULAS.get(c, ""))}</div>
                    </div>"""
                for c in r["clausulas_criticas"]
            )
        )
    else:
        _html(
            '<div class="cra-empty">Ninguna cláusula crítica detectada.</div>'
        )

    # Ficha para adjuntar al expediente o remitir a Legal / Riesgos (SPEC §8.5).
    st.download_button(
        "Descargar ficha de triaje (PDF)",
        data=generar_ficha_pdf(r, momento),
        file_name=nombre_archivo(r["id_operacion"], momento),
        mime="application/pdf",
        icon=":material/picture_as_pdf:",
        type="primary",
    )


if st.session_state.get("error"):
    st.error(st.session_state.error)
if st.session_state.get("resultado"):
    _mostrar_resultado(st.session_state.resultado)

_html(f'<div class="cra-footer">{escape(AVISO_AFILIACION)}</div>')
