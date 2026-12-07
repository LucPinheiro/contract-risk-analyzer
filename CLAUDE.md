# CLAUDE.md — Contract Risk Analyzer

Instrucciones para Claude Code en este repositorio. Se leen al inicio de cada sesión.

## Qué es
API FastAPI de triaje de contratos de préstamo corporativo (CIB) + interfaz Streamlit en `ui/`.
Fuente de verdad: [`SPEC.md`](SPEC.md). Idioma del código, comentarios, mensajes de error y
documentación: **español**.

## Metodología Spec-First (obligatoria)
Cualquier cambio de comportamiento sigue este orden, sin saltarse pasos:
1. Actualizar `SPEC.md`: sección afectada, **historial de cambios** y versión de la spec.
2. Implementar en `app/` (o `ui/`).
3. Añadir o ajustar tests y su fila en la tabla de trazabilidad de SPEC §6.
4. Ejecutar `pytest -v` y dejarlo en verde.
5. Actualizar `README.md` si cambia el uso.

Para un cambio de la API, sube también `__version__` en `app/__init__.py` y los ejemplos de
`/health` en SPEC y README. Usa el comando `/spec-change` para guiar este flujo.

## Invariantes que no se pueden romper
- **Gobernanza (SPEC §4):** `requiere_revision_humana = true` si `nivel_riesgo == "ALTO"` o
  `importe_euros > 1.000.000`. Vive en `AnalisisContratoResponse` (`@model_validator`), solo escala
  y es idempotente. No la muevas ni la dupliques en otro sitio.
- **Modos LLM (SPEC §3.1 y §3.2):** una cláusula del LLM solo cuenta si cita una frase literal del
  contrato; las que detectan las reglas cuentan siempre. El `nivel_riesgo` lo calcula el código a
  partir de las cláusulas finales, nunca el LLM. Ante discrepancia de importe, revisión obligatoria.
- **La UI no aplica reglas de negocio** (SPEC §8): solo muestra lo que devuelve la API.
- **Confidencialidad:** nunca registrar en logs ni persistir el texto de un contrato ni el contenido
  de un PDF. Solo `id_operacion`, número de páginas y resultado.
- **Fail-safe:** un `APP_MODE` desconocido cae a `mock`; nunca se llama a un tercero por error.
- Ninguna API key en el código, en los mensajes de error ni en los logs.

## Comandos
- Tests: `pytest -v` (desde la raíz, con `.venv` activado y `pip install -r requirements-dev.txt`).
  No necesitan Ollama ni red.
- API local: `uvicorn app.main:app --reload --port 8000`
- UI local: `cd ui` y `streamlit run app.py` (desde `ui/` para que cargue el tema de `ui/.streamlit/config.toml`)
- Docker: `docker compose up -d --build` (API en `API_PORT`, por defecto 8000; UI en `UI_PORT`, 8501)
- Windows: crear el entorno con `py -3.12 -m venv .venv` (`python` puede ser una versión < 3.11).

## Convenciones de tests
- Los modos LLM se prueban **sin red**: `patch("app.analyzer.httpx.post", ...)` para Ollama y
  `monkeypatch` de `_invocar_proveedor` para Anthropic.
- Los datos simulados del LLM deben ser coherentes con el texto del contrato del test; si no, el
  contraste con reglas (§3.2) añadirá una discrepancia de importe.
- Los PDFs de prueba se generan en memoria (`_pdf_en_memoria` en `tests/test_api.py`).
- Cada test nuevo lleva su identificador (T*, O*, P*, C*, X*, U*…) en SPEC §6.

## No hacer
- No añadir dependencias sin reflejarlas en `requirements.txt` (o `ui/requirements.txt`) y en SPEC.
- No relajar la regla de gobernanza para que pase un test: si un test falla, el problema está en el
  código o en el dato de prueba.
- No usar marcas ni datos reales de entidades: es un proyecto personal, no afiliado a ningún banco.
