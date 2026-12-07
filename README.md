<p align="center">
  <img src="ui/assets/logo.svg" alt="Contract Risk Analyzer" width="380">
</p>

<p align="center">
  <strong>Triaje automatizado de contratos de préstamo corporativo con IA local y revisión humana obligatoria.</strong>
</p>

<p align="center">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-1D5FA8">
  <img alt="FastAPI" src="https://img.shields.io/badge/API-FastAPI-0B1F3A">
  <img alt="Streamlit" src="https://img.shields.io/badge/UI-Streamlit-0B1F3A">
  <img alt="Ollama" src="https://img.shields.io/badge/LLM-Ollama%20(local)-0B1F3A">
  <img alt="Docker Compose" src="https://img.shields.io/badge/deploy-Docker%20Compose-1D5FA8">
  <img alt="Spec-First" src="https://img.shields.io/badge/método-Spec--First-F2A93B">
  <img alt="Claude Code" src="https://img.shields.io/badge/desarrollado%20con-Claude%20Code-F2A93B">
</p>

> **Aviso:** proyecto personal con fines formativos y de portfolio (PoC). No está afiliado a
> ninguna entidad financiera ni usa información interna de ninguna. Los contratos de ejemplo son
> ficticios.

## Qué es

Una herramienta de **triaje** para equipos de **Corporate & Investment Banking (CIB)**: un analista
de riesgos, de admisión o de middle office **pega el texto de un contrato de préstamo o sube el
PDF**, y en unos segundos obtiene:

- **Términos económicos:** importe, plazo y tipo de interés.
- **Cláusulas críticas:** cross-default, cambio de control, vencimiento anticipado y garantía
  hipotecaria, cada una explicada en lenguaje llano.
- **Nivel de riesgo** (BAJO / MEDIO / ALTO) según la complejidad contractual.
- **Si el contrato requiere revisión humana obligatoria** y por qué.
- Una **ficha de triaje en PDF** de una página para adjuntar al expediente y firmar la revisión.

**No aprueba ni deniega operaciones:** ordena la cola para que un experto mire primero lo más
arriesgado. La decisión final siempre es de una persona.

Lo usa un empleado desde la interfaz web, pero al ser una API REST también puede integrarse en otros
sistemas (por ejemplo, un gestor documental que analice cada contrato al recibirlo).

## Capturas

<table>
  <tr>
    <td width="50%"><img src="docs/img/formulario.png" alt="Formulario: texto del contrato o PDF"></td>
    <td width="50%"><img src="docs/img/resultado.png" alt="Resultado del triaje con revisión humana obligatoria"></td>
  </tr>
  <tr>
    <td align="center"><sub>Entrada: texto del contrato, PDF o un ejemplo precargado</sub></td>
    <td align="center"><sub>Resultado: decisión de gobernanza, datos, cláusulas y ficha PDF</sub></td>
  </tr>
</table>

Ejemplo de ficha generada: [`docs/ejemplo_ficha_triaje.pdf`](docs/ejemplo_ficha_triaje.pdf).

## Por qué es interesante

- **IA on-premise (Zero Data Leakage).** Con Ollama el modelo corre en la máquina o en un servidor
  propio: el contrato no sale de la infraestructura. Clave en CIB, donde los contratos contienen
  información confidencial y a veces privilegiada.
- **El LLM no decide solo.** Un modelo pequeño (`llama3.2:3b`) se equivoca: suma mal, inventa
  cláusulas o lee `1.000,00 €` como un millón. Por eso su salida pasa por **controles
  deterministas** antes de llegar al analista:
  - una cláusula del LLM solo cuenta si **cita una frase literal** que existe en el contrato;
  - se **contrasta con un extractor por reglas**: unión de cláusulas e importe verificado;
  - si los importes discrepan más de un 1 %, se informa el de las reglas y **la revisión humana pasa
    a ser obligatoria**;
  - el **nivel de riesgo lo calcula el código**, nunca el modelo.
- **Gobernanza imposible de saltar.** La regla Human-in-the-loop vive en el esquema Pydantic de la
  respuesta: ningún extractor ni proveedor puede devolver un resultado que la incumpla.
- **Confidencialidad.** El texto del contrato no se registra en logs ni se persiste; la ficha PDF
  tampoco lo incluye.
- **Spec-First y trazabilidad.** [`SPEC.md`](SPEC.md) es la fuente de verdad; cada requisito está
  enlazado con su test (SPEC §6). 114 tests, sin red ni Ollama.

## Cómo funciona

```mermaid
flowchart LR
    A["Texto o PDF"] --> B["API FastAPI"]
    B --> M{"APP_MODE"}
    M -- "mock" --> R["Extractor por reglas"]
    M -- "ollama / anthropic" --> L["LLM"]
    L --> V["Verificación de citas literales"]
    V --> C["Contraste con reglas: cláusulas e importe"]
    R --> N["Nivel de riesgo calculado por código"]
    C --> N
    N --> G["Regla de gobernanza (Pydantic)"]
    G --> J["Respuesta JSON"]
    J --> U["UI Streamlit y ficha PDF"]
```

### Regla de gobernanza (Human-in-the-loop)

`requiere_revision_humana = true` si se cumple **cualquiera** de estas condiciones:

| Condición | Motivo que se muestra |
|---|---|
| `nivel_riesgo == "ALTO"` | Nivel de riesgo ALTO |
| `importe_euros > 1.000.000 €` | Importe X superior al umbral de 1.000.000,00 € |
| El importe del LLM y el de las reglas discrepan > 1 % (modos LLM) | Discrepancia en el importe: LLM X frente a extracción por reglas Y |

La regla solo puede **escalar** a revisión, nunca rebajarla. El riesgo mide la **complejidad
contractual**, no el importe: cada cláusula suma puntos (cross-default 2, cambio de control 2,
vencimiento anticipado 1, garantía hipotecaria 1); ≥ 3 es ALTO, ≥ 1 es MEDIO. Detalle en
[`SPEC.md` §3 y §4](SPEC.md).

## Inicio rápido (Docker)

Requisitos: Docker y, para usar IA real, [Ollama](https://ollama.com) arrancado en el host con el
modelo descargado (`ollama pull llama3.2:3b`).

```powershell
git clone https://github.com/<tu-usuario>/contract-risk-analyzer.git
```

```powershell
cd contract-risk-analyzer
```

```powershell
docker compose up -d --build
```

| Servicio | URL |
|---|---|
| Interfaz web | <http://localhost:8501> |
| API (Swagger UI) | <http://localhost:8000/docs> |

Sin Ollama, arranca en modo `mock` (extractor por reglas, sin IA):

```powershell
$env:APP_MODE="mock"; docker compose up -d --build
```

## Índice

1. [Instalación local](#1-instalación-local)
2. [Arrancar la API](#2-arrancar-la-api)
3. [Usar la API](#3-usar-la-api)
4. [Modos de ejecución](#4-modos-de-ejecución)
5. [Tests](#5-tests)
6. [Interfaz web](#6-interfaz-web-streamlit)
7. [Docker en detalle](#7-docker-en-detalle)
8. [Desarrollo asistido por IA (Claude Code)](#8-desarrollo-asistido-por-ia-claude-code)
9. [Limitaciones conocidas](#9-limitaciones-conocidas)
10. [Estructura del repositorio](#10-estructura-del-repositorio)

## 1. Instalación local

Requisitos: Python 3.11 o superior.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

> Usa el lanzador `py -3.12` (o `py -3.11`): si tienes varias versiones instaladas, `python` puede
> apuntar a una anterior a 3.11. Si PowerShell bloquea el script de activación, ejecuta una vez
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

**Linux / macOS (bash)**

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

`requirements.txt` tiene lo que necesita la API; `requirements-dev.txt` añade `fpdf2` para los
tests de la ficha PDF. Por defecto `.env` contiene `APP_MODE=mock`: no hace falta ninguna API key
para empezar.

## 2. Arrancar la API

```bash
uvicorn app.main:app --reload --port 8000
```

- Swagger UI: <http://localhost:8000/docs> (la URL base `/` redirige aquí)
- ReDoc: <http://localhost:8000/redoc>

## 3. Usar la API

| Método | Ruta | Qué hace |
|---|---|---|
| `GET` | `/health` | Estado del servicio, versión y modo activo |
| `POST` | `/api/v1/analizar-contrato` | Analiza un contrato enviado como texto (JSON) |
| `POST` | `/api/v1/analizar-pdf` | Analiza un contrato en PDF (`multipart/form-data`) |

**Health check**

```bash
curl -s http://localhost:8000/health
# {"status":"ok","servicio":"contract-risk-analyzer","version":"0.4.1","modo":"mock"}
```

**Contrato de riesgo ALTO (requiere revisión humana)**

```bash
curl -s -X POST http://localhost:8000/api/v1/analizar-contrato \
  -H "Content-Type: application/json" \
  -d '{
        "id_operacion": "CIB-2026-0042",
        "texto_contrato": "Contrato de préstamo corporativo por importe de 2.500.000,00 € a un plazo de 60 meses, tipo de interés Euríbor a 12 meses + 1,75%. Incluye cláusula de cross-default, cambio de control y vencimiento anticipado."
      }'
```

```json
{
  "id_operacion": "CIB-2026-0042",
  "importe_euros": 2500000.0,
  "plazo_meses": 60,
  "tipo_interes": "EURIBOR 12M + 1,75%",
  "clausulas_criticas": ["vencimiento anticipado", "cambio de control", "cross-default"],
  "nivel_riesgo": "ALTO",
  "requiere_revision_humana": true,
  "motivo_revision": "Nivel de riesgo ALTO; Importe 2.500.000,00 € superior al umbral de 1.000.000,00 €",
  "modo_ejecucion": "mock"
}
```

**Contrato de riesgo BAJO por debajo del umbral (no requiere revisión)**

```bash
curl -s -X POST http://localhost:8000/api/v1/analizar-contrato \
  -H "Content-Type: application/json" \
  -d '{"texto_contrato": "Préstamo bilateral por importe de 500.000 euros a un plazo de 3 años, tipo fijo del 4,25%."}'
```

**Errores**

```bash
# 422: texto demasiado corto
curl -s -X POST http://localhost:8000/api/v1/analizar-contrato \
  -H "Content-Type: application/json" -d '{"texto_contrato": "corto"}'

# 400: no se identifica el importe
curl -s -X POST http://localhost:8000/api/v1/analizar-contrato \
  -H "Content-Type: application/json" \
  -d '{"texto_contrato": "Contrato de préstamo a un plazo de 24 meses sin importe definido."}'
```

> En PowerShell usa `curl.exe` (no `curl`, que es un alias de `Invoke-WebRequest`).

### 3.1 Contrato en PDF

`POST /api/v1/analizar-pdf` recibe el archivo en el campo `file` (obligatorio, `.pdf`) y el campo
opcional `id_operacion`. Extrae el texto de todas las páginas con `pypdf` y lo pasa por **el mismo
análisis y la misma regla de gobernanza**; la respuesta tiene el mismo esquema.

```powershell
curl.exe -s -X POST http://localhost:8000/api/v1/analizar-pdf -F "file=@contrato.pdf;type=application/pdf" -F "id_operacion=CIB-2026-0042"
```

Devuelve **400** con un mensaje claro si el archivo no es un PDF, está vacío, corrupto o protegido
con contraseña, o **no tiene texto extraíble** (un escaneado sin OCR: el servicio no hace OCR).
Detalle en [`SPEC.md` §2.3](SPEC.md).

## 4. Modos de ejecución

| `APP_MODE` | Qué hace | ¿Sale el contrato de tu máquina? | API key |
|---|---|---|---|
| `mock` (defecto) | Extractor determinista (regex) | No | No |
| `ollama` | LLM local vía Ollama + controles deterministas | **No** (solo a `OLLAMA_BASE_URL`) | No |
| `anthropic` | LLM en la nube + controles deterministas (preparado) | Sí | `ANTHROPIC_API_KEY` |

Un valor desconocido de `APP_MODE` cae a `mock`: nunca se llama a un tercero por error.

### 4.1 Modo Ollama: IA real en local

**Por qué importa en CIB.** Los contratos de financiación corporativa contienen información
confidencial (importes, covenants, garantías, operaciones de M&A no públicas). Enviarlos a un LLM en
la nube es una transferencia de datos a un tercero, que exige homologar al proveedor, firmar un DPA,
revisar la residencia de los datos y evaluar el riesgo de proveedor TIC (DORA). Con Ollama **el
contrato no sale de la infraestructura**, no hay API keys ni coste por token, y la versión del
modelo queda fijada y es auditable.

1. Instala Ollama (<https://ollama.com>), arráncalo y descarga un modelo. `llama3.2:3b` es ligero
   (unos 2 GB); `qwen2.5:7b` es más preciso (unos 4–5 GB):

   ```powershell
   ollama pull llama3.2:3b
   ```

2. Configura estas variables **en el archivo `.env`**:

   ```dotenv
   APP_MODE=ollama
   OLLAMA_BASE_URL=http://localhost:11434
   OLLAMA_MODEL=llama3.2:3b
   # OLLAMA_TIMEOUT_SECONDS=120
   ```

   O solo para la sesión actual de PowerShell: `$env:APP_MODE="ollama"`.

3. Arranca la API y comprueba el modo en `/health` (`"modo":"ollama","modelo":"llama3.2:3b"`).

El servicio llama a `POST {OLLAMA_BASE_URL}/api/chat` con `"format": "json"`. El *system prompt*
pide `importe_euros`, `plazo_meses`, `tipo_interes`, `clausulas_criticas`, `nivel_riesgo` y
`evidencias` (la frase literal del contrato que justifica cada cláusula). Después se aplican los
controles de [Por qué es interesante](#por-qué-es-interesante): se descartan las cláusulas sin cita
verificable, se contrasta con las reglas y el nivel de riesgo se recalcula en código.

Si Ollama no está arrancado, tarda más de `OLLAMA_TIMEOUT_SECONDS` (120 s por defecto), el modelo no
está descargado o devuelve un JSON inválido, la API responde **502** con un mensaje que indica la
causa.

> En CPU un modelo puede tardar decenas de segundos por contrato; la primera llamada es más lenta
> porque carga el modelo en memoria.

### 4.2 Modo Anthropic (preparado)

Instala la dependencia opcional (no está en `requirements.txt`) y configura `.env`:

```powershell
pip install anthropic
```

```dotenv
APP_MODE=anthropic
ANTHROPIC_API_KEY=<tu_api_key>
# ANTHROPIC_MODEL=claude-sonnet-5-5
# ANTHROPIC_TIMEOUT_SECONDS=30
```

Sin API key, sin SDK o con fallo del proveedor → **502**.

> ⚠️ En este modo el texto del contrato sale a un tercero. No uses contratos reales sin la
> validación de Seguridad, Protección de Datos y Compliance.

## 5. Tests

Con el entorno virtual activado y `requirements-dev.txt` instalado:

```powershell
pytest -v
```

`pytest.ini` ya define `testpaths` y `pythonpath`. Los modos LLM se prueban **sin red** (con
respuestas simuladas de Ollama y Anthropic), así que no hacen falta Ollama ni API key. Cada test está
enlazado con su requisito en la tabla de trazabilidad de [`SPEC.md` §6](SPEC.md).

| Archivo | Qué cubre |
|---|---|
| `tests/test_api.py` | Endpoints, PDF, modos Ollama y Anthropic, verificación de citas, contraste con reglas |
| `tests/test_governance.py` | Esquema, regla de gobernanza, cálculo de riesgo y formatos de importe |
| `tests/test_ui_client.py` | Cliente HTTP de la interfaz |
| `tests/test_ui_ficha.py` | Ficha de triaje en PDF y logomarca |

## 6. Interfaz web (Streamlit)

La carpeta `ui/` contiene una interfaz con aspecto de herramienta interna de banca corporativa
(paleta azul marino genérica, sin marcas de ninguna entidad):

- **Entrada:** pegar el texto, subir un PDF o cargar uno de los contratos de ejemplo.
- **Resultado:** aviso destacado cuando hace falta revisión humana (con sus motivos), importe,
  plazo, tipo, nivel de riesgo y cláusulas explicadas.
- **Ficha de triaje (PDF):** una página para adjuntar al expediente, con la decisión, los datos, las
  cláusulas, un recuadro de firma del revisor (solo si hace falta revisión) y la trazabilidad.
  **No incluye el texto del contrato.**
- Si la API no responde, muestra un aviso para reintentar, sin detalles técnicos.

La UI **no aplica reglas de negocio**: solo llama a la API y muestra lo que devuelve. Detalle en
[`SPEC.md` §8](SPEC.md).

**En local** (con la API arrancada en el puerto 8000), desde la raíz del proyecto:

```powershell
pip install -r ui/requirements.txt
```

```powershell
cd ui
```

```powershell
streamlit run app.py
```

Se arranca desde `ui/` para que Streamlit cargue el tema de `ui/.streamlit/config.toml`. Si la API
está en otro puerto, indícalo antes con `$env:API_URL="http://localhost:8090"`.

## 7. Docker en detalle

Docker Compose levanta dos servicios, cada uno con su imagen `python:3.11-slim`, usuario sin
privilegios y `HEALTHCHECK`:

| Servicio | URL | Qué es |
|---|---|---|
| `api` | <http://localhost:8000> (redirige a `/docs`) | La API FastAPI |
| `ui` | <http://localhost:8501> | La interfaz Streamlit; habla con la API por la red interna (`http://api:8000`) y arranca cuando la API está sana |

Por defecto la API usa el **Ollama del host** (`http://host.docker.internal:11434`) con el modelo
`llama3.2:3b`.

```powershell
docker ps --filter "name=contract-risk-analyzer"
```

Deben aparecer `api-1` y `ui-1` con estado `healthy`. Para pararlo:

```powershell
docker compose down
```

**Configuración.** Docker Compose lee estas variables del archivo `.env` (o de la terminal):

```dotenv
API_PORT=8000            # Puerto del host de la API; dentro del contenedor siempre 8000
UI_PORT=8501             # Puerto del host de la interfaz; dentro del contenedor siempre 8501
API_TIMEOUT_SECONDS=180  # Timeout de la UI al llamar a la API (un LLM local puede tardar)
APP_MODE=ollama          # mock | ollama | anthropic
OLLAMA_MODEL=llama3.2:3b
```

> Ojo: `.env.example` trae `APP_MODE=mock`. Si copias esa plantilla a `.env`, el contenedor
> arrancará en modo mock salvo que cambies `APP_MODE`.

Para usar otro puerto solo en una ejecución (PowerShell):

```powershell
$env:API_PORT="8090"; docker compose up -d
```

## 8. Desarrollo asistido por IA (Claude Code)

Este repositorio se ha construido con [Claude Code](https://claude.com/claude-code) como asistente
de desarrollo. La IA escribe y ejecuta; **las decisiones de diseño, de riesgo y de alcance las toma
una persona**, y cada cambio queda atado a la SPEC y a un test.

### Cómo está configurado

- **[`CLAUDE.md`](CLAUDE.md):** contexto que Claude Code lee en cada sesión: la metodología
  Spec-First, los invariantes que no puede romper (regla de gobernanza, confidencialidad, fail-safe),
  los comandos y las convenciones de tests.
- **[`/spec-change`](.claude/commands/spec-change.md):** comando propio que guía cualquier cambio
  por el flujo SPEC → código → tests → README, y que se detiene a preguntar si un cambio rebajaría
  la protección de la revisión humana.
- **Los tests como barrera:** ningún cambio se da por terminado sin `pytest -v` en verde.

### Casos reales de este proyecto

| Situación | Qué hizo la IA | Qué decidió la persona |
|---|---|---|
| Con `llama3.2:3b`, un contrato con cross-default, cambio de control y vencimiento anticipado (5 puntos) salía `MEDIO` | Detectó que el modelo fallaba la suma de pesos y que, con un importe < 1 M€, el contrato se habría librado de la revisión humana. Lo reprodujo 3 de 3 veces | Que el riesgo lo calcule el código a partir de las cláusulas, no el modelo (SPEC §3.1) |
| El riesgo seguía dependiendo de las cláusulas que el modelo **dice** ver | Propuso contrastar con el extractor determinista. En la prueba real cazó un «incumplimiento cruzado» que el modelo omitió y un «cambio de control» que el modelo inventó | Unión de cláusulas y revisión obligatoria si los importes discrepan > 1 % (SPEC §3.2) |
| El modelo se inventaba un «vencimiento anticipado» en un contrato sin cláusulas (3 de 3 veces) | Propuso exigir la frase literal del contrato que justifica cada cláusula y verificarla contra el texto | Descartar las cláusulas sin cita verificable (SPEC §3.1) |
| Un contrato de `1.000,00 €` aparecía como `1.000.000 €` | Encontró dos fallos: el extractor por reglas leía mal el punto decimal y el modelo añadía ceros | Admitir ambos formatos decimales e informar el importe de las reglas cuando hay discrepancia (SPEC §3, §3.2) |
| Un test antiguo empezó a fallar tras añadir el contraste | Vio que el dato simulado era incoherente (LLM 300.000 € para un contrato de 500.000 €): el control funcionaba | Corregir el dato de prueba, no relajar la regla |

### Qué no se delega en la IA

- Cambiar la regla de gobernanza o cualquier criterio que decida si un contrato va a revisión humana.
- Elegir proveedor LLM o enviar contratos reales a un tercero.
- Dar por bueno un resultado sin haber visto los tests en verde.

## 9. Limitaciones conocidas

- **Prueba de concepto:** contratos breves y en español; cuatro tipos de cláusula. No sustituye la
  revisión jurídica.
- Se comprueba que la cita del LLM **existe** en el contrato, no que hable realmente de esa cláusula.
- `llama3.2:3b` a menudo no cita de forma literal; en ese caso solo cuentan las cláusulas que detectan
  las reglas. Un modelo mayor (`qwen2.5:7b`) mejora la extracción.
- Si el texto menciona varios importes, el extractor por reglas toma el mayor.
- No hay OCR: un PDF escaneado sin capa de texto se rechaza con un 400.
- Para un uso real con contratos de clientes haría falta la validación de Seguridad, Protección de
  Datos y Validación de Modelos. Contexto regulatorio (EBA/GL/2020/06, EU AI Act, DORA, RGPD) en
  [`SPEC.md` §1.1](SPEC.md).

## 10. Estructura del repositorio

```
contract-risk-analyzer/
├── SPEC.md               # Especificación: fuente de verdad (contratos, reglas, trazabilidad)
├── README.md
├── CLAUDE.md             # Contexto e invariantes para Claude Code
├── .claude/commands/
│   └── spec-change.md    # Comando /spec-change: flujo Spec-First guiado
├── requirements.txt      # Dependencias de la API
├── requirements-dev.txt  # requirements.txt + fpdf2, para ejecutar todos los tests
├── pytest.ini            # testpaths=tests y pythonpath=. (permite importar `app`)
├── .env.example          # Plantilla de variables de entorno; cópiala a .env
├── Dockerfile            # Imagen de la API (python:3.11-slim, uvicorn en el puerto 8000)
├── docker-compose.yml    # Servicios `api` y `ui`
├── .dockerignore
├── .gitignore            # Excluye .venv, .env y cachés
├── app/
│   ├── __init__.py       # Versión de la API
│   ├── schemas.py        # Modelos Pydantic v2 + regla de gobernanza
│   ├── analyzer.py       # Extractores mock / Ollama / Anthropic y controles deterministas
│   ├── main.py           # FastAPI: /health, /api/v1/analizar-contrato, /api/v1/analizar-pdf, /docs
│   └── static/favicon.png
├── ui/                   # Interfaz web Streamlit (servicio aparte)
│   ├── app.py            # Presentación: entrada texto/PDF, ejemplos y resultado
│   ├── api_client.py     # Cliente HTTP de la API (sin Streamlit; se prueba con pytest)
│   ├── ficha_pdf.py      # Ficha de triaje en PDF (fpdf2), sin el texto del contrato
│   ├── textos.py         # Textos compartidos: descripción de cláusulas y avisos
│   ├── assets/           # Logomarca: icono.svg, logo.svg y favicon.png
│   ├── .streamlit/config.toml  # Tema visual
│   ├── requirements.txt
│   └── Dockerfile
├── docs/
│   ├── img/              # Capturas de la interfaz
│   └── ejemplo_ficha_triaje.pdf
└── tests/
    ├── test_api.py
    ├── test_governance.py
    ├── test_ui_client.py
    └── test_ui_ficha.py
```
