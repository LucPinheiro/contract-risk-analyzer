# SPEC — Contract Risk Analyzer (PoC)

> Metodología: **Spec-First / Spec-Driven Development**. Este documento es la fuente de verdad.
> Cualquier cambio de comportamiento se refleja aquí **antes** de tocar el código o los tests.

| Campo | Valor |
|---|---|
| Servicio | `contract-risk-analyzer` |
| Versión de la spec | `0.7.5` |
| Ámbito | Prueba de Concepto (no productivo). Proyecto personal, no afiliado a ninguna entidad financiera ni basado en información interna. |
| Stack | Python 3.11+, FastAPI, Pydantic v2, Uvicorn, HTTPX, pypdf, python-multipart, pytest |

### Historial de cambios
| Versión | Cambio |
|---|---|
| 0.7.5 | La documentación de la API (`/docs` y `/redoc`) usa la logomarca como favicon, servida en `GET /favicon.png` y `GET /favicon.ico` (§2). Los endpoints de análisis no cambian. API `0.4.1`. |
| 0.7.4 | Interfaz: **logomarca propia** del producto (§8.4) en la cabecera, como favicon y en la ficha PDF. La API no cambia. |
| 0.7.3 | Interfaz: el informe JSON se sustituye por una **ficha de triaje en PDF** (§8.5) para adjuntar al expediente. El JSON sigue disponible en la API para integraciones. La API no cambia. |
| 0.7.2 | Interfaz: el JSON en pantalla se sustituye por un botón «Descargar informe (JSON)» para adjuntar al expediente. La API no cambia. |
| 0.7.1 | Interfaz: se ocultan los detalles técnicos (versión, motor, modelo, endpoint, distintivos de entorno). El estado de la API solo se muestra si no responde. La API no cambia. |
| 0.7.0 | **Cláusulas con evidencia literal** (§3.1): el LLM debe citar la frase del contrato que justifica cada cláusula; las cláusulas sin cita verificable se descartan. El `nivel_riesgo` pasa a calcularlo **siempre el código** a partir de las cláusulas verificadas; ya no se respeta un nivel mayor propuesto por el LLM. Corrige cláusulas inventadas (caso real: «vencimiento anticipado» en un contrato que no la tiene). API `0.4.0`. |
| 0.6.4 | Rediseño de la interfaz (§8.4): aspecto de herramienta interna de banca corporativa, ejemplos precargados y descripción de cada cláusula. La API no cambia. |
| 0.6.3 | §3.2: si el importe del LLM y el de las reglas **discrepan**, se informa el de las reglas (literal en el texto) en lugar del mayor; la revisión humana sigue siendo obligatoria. Corrige que un contrato de 1.000 € se mostrara como 1.000.000 € cuando el LLM añadía ceros. API `0.3.4`. |
| 0.6.2 | **Corrección:** el extractor por reglas leía mal los importes con punto decimal (`1000.00 €` → 0 €; `2500000.50 euros` → 50 €), lo que en modo `mock` podía librar de la revisión humana a un contrato > 1 M€. Se admiten ambos separadores (§3). API `0.3.3`. |
| 0.6.1 | Contexto regulatorio (§1.1) y aviso de no afiliación. Sin cambios de comportamiento. |
| 0.6.0 | **Contraste con la extracción por reglas** en modos LLM (§3.2): unión de cláusulas e importe mayor; una discrepancia de importe obliga a revisión humana. `motivo_revision` conserva el motivo del extractor junto a los de la regla (§4). API `0.3.2`. |
| 0.5.0 | **Consolidación del riesgo en modos LLM** (§3.1): el backend recalcula el nivel a partir de las cláusulas que detecta el modelo y se queda con el mayor. Corrige que un LLM pequeño devolviera `MEDIO` con cláusulas que suman ≥ 3. API `0.3.1`. |
| 0.4.0 | **Interfaz web** con Streamlit (§8) como servicio aparte (`ui`) que consume la API por HTTP. La API no cambia (sigue en `0.3.0`). |
| 0.3.0 | Nuevo endpoint **`POST /api/v1/analizar-pdf`** (`multipart/form-data`): extrae el texto de un PDF con `pypdf` y lo pasa por el mismo flujo de análisis y gobernanza. Nuevas dependencias: `pypdf>=4.0.0` y `python-multipart`. |
| 0.2.0 | Modo **`ollama`** (LLM local on-premise vía HTTPX) y modo **`anthropic`** preparado. `APP_MODE` pasa a admitir `mock` \| `ollama` \| `anthropic`; se retira el modo genérico `llm` y los proveedores Gemini/OpenAI. `/health` informa del modelo Ollama. |
| 0.1.0 | Versión inicial: modo `mock` y modo `llm` genérico. |

---

## 1. Objetivo de negocio (CIB)

En Banca Corporativa y de Inversión, los equipos de Riesgos, Legal y Originación revisan a mano
cada contrato de préstamo corporativo (bilateral o sindicado) para localizar los datos económicos
clave y las cláusulas sensibles. Es un proceso lento, caro y con calidad variable.

La PoC automatiza el **triaje inicial**:

1. **Extrae** los términos económicos: importe del principal (EUR), plazo (meses) y tipo de interés.
2. **Detecta cláusulas críticas**: vencimiento anticipado, cambio de control, garantía hipotecaria y cross-default.
3. **Clasifica** el riesgo contractual en `BAJO`, `MEDIO` o `ALTO`.
4. **Decide si hace falta revisión humana** según una regla de gobernanza obligatoria (sección 4).

Fuera de alcance: decisión de crédito, rating del acreditado, pricing, firma o archivo del contrato.
El servicio **prioriza**; no aprueba ni deniega operaciones.

### 1.1 Contexto regulatorio (orientativo)

El diseño tiene en cuenta el marco europeo, sin pretender ser un análisis jurídico:
- **Directrices EBA sobre concesión y seguimiento de préstamos (EBA/GL/2020/06):** exigen
  gobernanza y trazabilidad cuando se usan modelos automatizados en la concesión. Por eso la
  decisión de revisión humana es una regla explícita, determinista y probada (§4), y la PoC
  **prioriza** sin decidir.
- **Reglamento de IA de la UE:** la evaluación de solvencia de **personas físicas** es un caso de
  alto riesgo. Esta PoC trata préstamos **corporativos** y no decide sobre el crédito, pero adopta
  igualmente supervisión humana, registro de las decisiones del modelo (*warnings* en el log) y
  control de su salida (§3.1, §3.2).
- **DORA:** usar un LLM de un tercero es un riesgo de proveedor TIC; de ahí el modo `ollama`
  on-premise (§5.3) y la validación previa exigida al modo `anthropic` (§5.4).
- **Protección de datos y confidencialidad:** el texto de los contratos no se persiste ni se
  registra (§7).

**Indicadores de éxito de la PoC**
- 100 % de los contratos que cumplen la regla de gobernanza quedan marcados para revisión humana (no negociable).
- Respuesta en modo mock en menos de 100 ms y sin dependencias externas.
- Contrato de API estable: cambiar de modo (`mock` → `ollama` → `anthropic`) no cambia nada para los consumidores.
- Demostrar extracción con IA real **sin que el contrato salga de la infraestructura del banco** (modo `ollama`).

---

## 2. Contratos de interfaz

Base URL local: `http://localhost:8000`. Los cuerpos son `application/json; charset=utf-8`, salvo
la petición de `POST /api/v1/analizar-pdf`, que es `multipart/form-data`.
Documentación interactiva: `/docs` (Swagger UI) y `/openapi.json`. `GET /` redirige (`307`) a
`/docs`, para que abrir la URL base en el navegador lleve a la documentación; no aparece en el
esquema OpenAPI. `/docs` y `/redoc` muestran como favicon la logomarca del producto (§8.4), que la
API sirve en `GET /favicon.png` y `GET /favicon.ico` (`image/png`, fuera del esquema OpenAPI).

### 2.1 `GET /health`

Comprobación de vida y del modo de ejecución activo. No llama al proveedor LLM.

**200 OK — modo `mock` o `anthropic`**
```json
{ "status": "ok", "servicio": "contract-risk-analyzer", "version": "0.4.1", "modo": "mock" }
```

**200 OK — modo `ollama`** (incluye el modelo configurado)
```json
{ "status": "ok", "servicio": "contract-risk-analyzer", "version": "0.4.1", "modo": "ollama", "modelo": "qwen2.5:7b" }
```
`modo` ∈ {`mock`, `ollama`, `anthropic`}. `modelo` solo aparece en modo `ollama`.

### 2.2 `POST /api/v1/analizar-contrato`

**Request — `ContratoRequest`**

| Campo | Tipo | Obligatorio | Restricciones |
|---|---|---|---|
| `texto_contrato` | string | sí | `min_length = 20` (tras quitar espacios de los extremos) |
| `id_operacion` | string \| null | no | Máx. 64 caracteres. Si no llega, el servicio genera `OP-XXXXXXXXXXXX` |

No se admiten campos adicionales (`extra = "forbid"`).

```json
{
  "id_operacion": "CIB-2026-0042",
  "texto_contrato": "Contrato de préstamo corporativo por importe de 2.500.000,00 € a un plazo de 60 meses, tipo de interés Euríbor a 12 meses + 1,75%. Incluye cláusula de cross-default y vencimiento anticipado."
}
```

**Response 200 — `AnalisisContratoResponse`**

| Campo | Tipo | Descripción |
|---|---|---|
| `id_operacion` | string | Identificador de la operación (recibido o generado) |
| `importe_euros` | number (float, ≥ 0) | Importe del principal en euros |
| `plazo_meses` | integer (≥ 0) | Plazo total en meses |
| `tipo_interes` | string | Ej. `EURIBOR 12M + 1,75%`, `FIJO 4,25%`, `NO_DETECTADO` |
| `clausulas_criticas` | array[string] | Subconjunto de: `vencimiento anticipado`, `cambio de control`, `garantía hipotecaria`, `cross-default` |
| `nivel_riesgo` | `"BAJO"` \| `"MEDIO"` \| `"ALTO"` | Clasificación de riesgo contractual |
| `requiere_revision_humana` | boolean | **Lo fija la regla de gobernanza** (sección 4) |
| `motivo_revision` | string \| null | Por qué se requiere revisión; `null` si no se requiere |
| `modo_ejecucion` | string | `mock`, `ollama` o `anthropic` |

```json
{
  "id_operacion": "CIB-2026-0042",
  "importe_euros": 2500000.0,
  "plazo_meses": 60,
  "tipo_interes": "EURIBOR 12M + 1,75%",
  "clausulas_criticas": ["vencimiento anticipado", "cross-default"],
  "nivel_riesgo": "ALTO",
  "requiere_revision_humana": true,
  "motivo_revision": "Nivel de riesgo ALTO; Importe 2.500.000,00 € superior al umbral de 1.000.000,00 €",
  "modo_ejecucion": "mock"
}
```

### 2.3 `POST /api/v1/analizar-pdf`

Analiza un contrato recibido como **archivo PDF**. El servicio extrae el texto de todas las páginas
con `pypdf.PdfReader`, las une con saltos de línea y construye un `ContratoRequest`. A partir de ahí
el flujo es **idéntico** al de §2.2: `analizar_contrato` → `AnalisisContratoResponse` → regla de
gobernanza (§4). El modo de ejecución (`mock`, `ollama`, `anthropic`) se aplica igual.

**Request — `multipart/form-data`**

| Campo | Tipo | Obligatorio | Restricciones |
|---|---|---|---|
| `file` | archivo (`UploadFile`) | sí | Extensión `.pdf` (sin distinguir mayúsculas). `Content-Type` ∈ {`application/pdf`, `application/x-pdf`, `application/octet-stream`}. El contenido debe empezar por la firma `%PDF-` |
| `id_operacion` | string | no | Máx. 64 caracteres. Si no llega, el servicio genera `OP-XXXXXXXXXXXX` |

`application/octet-stream` se admite porque muchos clientes lo envían por defecto; en ese caso la
firma `%PDF-` es la que confirma que es un PDF.

```bash
curl -s -X POST http://localhost:8000/api/v1/analizar-pdf   -F "file=@contrato.pdf;type=application/pdf"   -F "id_operacion=CIB-2026-0042"
```

**Response 200** — `AnalisisContratoResponse`, el mismo esquema de §2.2.

**Validaciones y errores**

| Situación | HTTP | `detail` (ejemplo) |
|---|---|---|
| Extensión distinta de `.pdf` | `400` | `El archivo debe tener extensión .pdf (recibido: 'contrato.txt').` |
| `Content-Type` no admitido | `400` | `Tipo de contenido no admitido: 'text/plain'. Se espera application/pdf.` |
| Archivo vacío (0 bytes) | `400` | `El archivo PDF está vacío.` |
| No empieza por `%PDF-`, está corrupto o `pypdf` no puede leerlo | `400` | `El archivo no es un PDF válido o está corrupto.` |
| PDF cifrado que no se abre con contraseña vacía | `400` | `El PDF está protegido con contraseña.` |
| Sin texto extraíble o < 20 caracteres (p. ej. PDF escaneado sin OCR) | `400` | `El PDF no contiene texto extraíble suficiente (¿es un documento escaneado sin OCR?).` |
| Texto extraído sin importe o plazo identificable (modo `mock`) | `400` | Igual que §2.2 |
| `id_operacion` de más de 64 caracteres | `422` | Formato estándar FastAPI |
| Falta el campo `file` | `422` | Formato estándar FastAPI |
| Fallo del proveedor LLM | `502` | Igual que §2.2 |

Notas:
- Un PDF escaneado (solo imágenes) no tiene capa de texto: el servicio **no hace OCR**.
- El contenido del PDF y su texto no se persisten ni se registran en logs (§7); solo se registran
  `id_operacion`, número de páginas y resultado.

### 2.4 Códigos de estado HTTP

| Código | Cuándo | Cuerpo |
|---|---|---|
| `200` | Análisis correcto | `AnalisisContratoResponse` |
| `400` | Petición válida en forma pero **contrato insuficiente**: no se identifica el importe o el plazo (modo `mock`). En `/analizar-pdf`, además: archivo no PDF, vacío, corrupto, cifrado o sin texto extraíble (§2.3) | `{"detail": "<motivo>"}` |
| `422` | Petición **mal formada** (Pydantic): falta `texto_contrato`, longitud < 20, tipos incorrectos, campos extra | Formato estándar FastAPI `{"detail": [ ... ]}` |
| `502` | **Fallo del proveedor LLM** (modos `ollama` y `anthropic`): servicio no arrancado, timeout, error HTTP del proveedor, API key ausente, SDK no instalado o respuesta no interpretable | `{"detail": "<motivo>"}` |

Diferencia clave entre 400 y 422: el 422 lo produce la validación del esquema; el 400 lo produce
la lógica de negocio cuando el texto no contiene los datos mínimos para un triaje.

Ejemplo de 502 con Ollama apagado:
```json
{ "detail": "Servicio LLM local (Ollama) no disponible en http://localhost:11434: no se puede conectar. ¿Está arrancado? (ollama serve)" }
```

---

## 3. Modelo de riesgo (modo mock)

Cada cláusula crítica detectada tiene un peso:

| Cláusula | Peso | Racional |
|---|---|---|
| `cross-default` | 2 | Contagio desde otras deudas del acreditado |
| `cambio de control` | 2 | Riesgo de evento corporativo (M&A, LBO) |
| `vencimiento anticipado` | 1 | Aceleración de la deuda |
| `garantía hipotecaria` | 1 | Complejidad de la ejecución y valoración del colateral |

`puntuación = Σ pesos` → `0` = **BAJO** · `1–2` = **MEDIO** · `≥ 3` = **ALTO**.

Reglas de extracción:
- **Importe**: se aceptan `2.500.000 €`, `2.500.000,00 euros`, `EUR 750.000`, `€ 750.000` y `2,5 millones de euros`, y también el formato con **punto decimal**: `1000.00 €`, `2500000.50 euros`, `2,500,000.00 €`. Si aparecen varios importes se toma **el mayor** (criterio conservador para gobernanza). Para interpretar el número:
  - Si aparecen punto y coma, el **último** que aparece es el separador decimal (`1.000,50` y `1,000.50` → 1000,5).
  - Si solo aparece un tipo de separador y se repite, es de miles (`2.500.000`, `2,500,000`).
  - Si aparece una sola vez seguido de **exactamente 3 cifras**, es de miles (`750.000`, `1,000` → 1000); en otro caso es decimal (`1000.00`, `1000,5`). Ante la ambigüedad se elige la lectura mayor, que es la conservadora para la gobernanza.
- **Plazo**: `N meses` o `N años` (los años se convierten a meses). Se prioriza la expresión precedida de «plazo». Las referencias del tipo «Euríbor a 12 meses» **no** cuentan como plazo.
- **Tipo de interés**: `Euríbor [a N meses] + X%` → `EURIBOR NM + X%`; `tipo fijo del X%` → `FIJO X%`; si no se encuentra → `NO_DETECTADO` (no bloquea el análisis).
- Detección de cláusulas insensible a mayúsculas y tildes. `cross default` e `incumplimiento cruzado` equivalen a `cross-default`.

### 3.1 Cláusulas verificadas y riesgo calculado en modos LLM (`ollama`, `anthropic`)

Los modelos pequeños fallan en dos sentidos, ambos observados con `llama3.2:3b`:
- **Suman mal:** cross-default + cambio de control + vencimiento anticipado = 5 puntos, y el modelo
  devolvía `MEDIO`.
- **Inventan cláusulas:** «vencimiento anticipado» en un contrato que no la menciona (3 de 3
  veces), o «cambio de control» en otro.

Por eso el LLM solo aporta **qué cláusulas hay y dónde lo dice el contrato**, y el código decide
el resto:

1. **Evidencia literal.** Por cada cláusula, el LLM debe devolver en `evidencias` la frase del
   contrato que la justifica, copiada tal cual. Una cláusula del LLM solo cuenta si su cita:
   - aparece en el texto del contrato, comparando sin mayúsculas, tildes, signos de puntuación ni
     espacios repetidos; y
   - tiene al menos **12 caracteres** una vez normalizada (para que una cita como «de» no valga).

   Las cláusulas sin cita verificable se **descartan** y se registra un *warning* en el log.
2. **Riesgo calculado.** `nivel_riesgo = clasificar(Σ pesos de las cláusulas finales)`, donde las
   cláusulas finales son las verificadas del LLM más las detectadas por reglas (§3.2). El nivel que
   propone el LLM **no se usa**; si difiere del calculado se registra un *warning*.

Consecuencias:
- Un contrato con cláusulas que suman ≥ 3 queda siempre marcado para revisión humana, aunque el
  importe sea inferior a 1 M€.
- Las cláusulas que detectan las reglas cuentan siempre, con o sin cita del LLM: la verificación
  nunca quita lo que ven las reglas.
- Lo que cambia respecto a la versión 0.6: si el LLM propone `ALTO` sin cláusulas que lo
  justifiquen, el resultado ya no es `ALTO`. Es intencionado: el criterio de riesgo de la PoC
  son solo las cláusulas (§3), y un nivel sin cláusulas verificadas no tiene base en el texto.
- Limitación conocida: se verifica que la cita existe en el contrato, no que hable de esa cláusula.
  Un modelo podría citar una frase real que no tiene que ver; la revisión humana de los casos
  `ALTO` cubre ese riesgo residual.
- En modo `mock` no aplica: las cláusulas ya salen de las reglas y el nivel se calcula así.

### 3.2 Contraste con la extracción por reglas en modos LLM

Si el modelo omite una cláusula o lee mal el importe, la regla de gobernanza podría no
dispararse. Por
eso, en los modos LLM el backend ejecuta también el extractor determinista del modo `mock` sobre el
mismo texto (regex, sin red) y contrasta ambos resultados con el criterio de **solo escalar**:

| Dato | Regla |
|---|---|
| `clausulas_criticas` | **Unión** de las del LLM **con evidencia verificada** (§3.1) y las detectadas por reglas, en el orden canónico de §2.2. |
| `nivel_riesgo` | Se calcula con la unión de cláusulas (§3.1). |
| `importe_euros` | Si ambos coinciden (diferencia ≤ 1 %), el **mayor** de los dos. Si discrepan, el de las **reglas**, que es una cifra que aparece literalmente en el texto (los LLM pequeños añaden o quitan ceros: caso real `1.000,00 €` → 1.000.000 €). Si las reglas no encuentran importe, se usa el del LLM sin aviso (el LLM puede entender formatos que la regex no cubre). |
| Discrepancia de importe | Si ambos encuentran importe y difieren en más de un **1 %**, se fuerza `requiere_revision_humana = true` con el motivo `Discrepancia en el importe: LLM <X> frente a extracción por reglas <Y>`. Como toda discrepancia obliga a revisión, informar el importe de las reglas no libra de la revisión a ningún contrato que antes se marcase. |

Notas:
- El LLM puede **añadir** cláusulas que las reglas no ven (p. ej. redactadas de otra forma), siempre
  que las cite; nunca puede **quitar** algo que las reglas sí han encontrado.
- La regex toma el mayor importe del texto, que puede no ser el principal (p. ej. un aval o un
  covenant mayor). En ese caso habrá una revisión humana de más (falso positivo), nunca una de
  menos: es el lado seguro del error.
- Si el importe va escrito con letras (`un millón de euros`) y la regex encuentra otra cifra menor,
  se informará esa cifra, pero la discrepancia obliga a revisión: la persona ve ambas cifras.
- Cada cláusula añadida y cada discrepancia de importe se registran como *warning* en el log, sin el
  texto del contrato.
- El plazo y el tipo de interés no se contrastan: no intervienen en la regla de gobernanza.

---

## 4. Regla de gobernanza bancaria (Human-in-the-loop) — OBLIGATORIA

```
requiere_revision_humana = true   SI   nivel_riesgo == "ALTO"   O   importe_euros > 1_000_000.0
```

Requisitos de implementación:
1. Se aplica en el **esquema** (`AnalisisContratoResponse`) mediante `@model_validator(mode="after")` de Pydantic v2.
   Ningún extractor (mock, Ollama, Anthropic o futuros) puede emitir una respuesta que la incumpla.
2. La regla **solo puede escalar, nunca desescalar**. Si se cumple alguna condición, el valor se fuerza a `true` aunque el extractor diga `false`. Si no se cumple ninguna, se respeta lo que diga el extractor.
3. El umbral es **estrictamente mayor**: 1.000.000,00 € exactos **no** dispara la regla por importe.
4. `motivo_revision` enumera todas las condiciones que se cumplen, separadas por `; `. Si además el extractor pidió revisión con su propio motivo (p. ej. una discrepancia de importe, §3.2), ese motivo se conserva a continuación.
5. La regla es idempotente.

---

## 5. Arquitectura

```
            ┌───────────────────────────┐
 HTTP  ───▶ │ app/main.py (FastAPI)     │  400 / 502 ← excepciones de dominio
            │  ├─ /analizar-contrato    │  JSON → ContratoRequest
            │  └─ /analizar-pdf         │  PDF → pypdf.PdfReader → texto → ContratoRequest
            └────────────┬──────────────┘
                         ▼
            ┌───────────────────────────┐
            │ app/analyzer.py           │  analizar_contrato(request)
            │  ├─ MockExtractor         │  regex + palabras clave (determinista)
            │  ├─ OllamaExtractor       │  HTTPX → POST {OLLAMA_BASE_URL}/api/chat  (on-premise)
            │  └─ AnthropicExtractor    │  SDK anthropic (preparado, nube)
            └────────────┬──────────────┘
                         ▼  ExtraccionContrato (validación Pydantic de la salida del LLM)
            ┌───────────────────────────┐
            │ app/schemas.py            │  AnalisisContratoResponse
            │  @model_validator         │  ← regla de gobernanza (siempre)
            └───────────────────────────┘
```

### 5.1 Configuración (variables de entorno, `.env` vía `python-dotenv`)

| Variable | Valores | Defecto | Uso |
|---|---|---|---|
| `APP_MODE` | `mock` \| `ollama` \| `anthropic` | `mock` | Selecciona el extractor. Un valor no reconocido se registra en el log y se usa `mock` (fail-safe: nunca llama a terceros por error). |
| `OLLAMA_BASE_URL` | URL | `http://localhost:11434` | Servidor Ollama |
| `OLLAMA_MODEL` | string | `qwen2.5:7b` | Modelo local (p. ej. `llama3.2`) |
| `OLLAMA_TIMEOUT_SECONDS` | número | `120` | Timeout de la llamada (los modelos locales en CPU pueden tardar) |
| `ANTHROPIC_API_KEY` | string | — | Obligatoria en modo `anthropic`; vacía → 502 |
| `ANTHROPIC_MODEL` | string | `claude-sonnet-5-5` | Modelo de Anthropic |
| `ANTHROPIC_TIMEOUT_SECONDS` | número | `30` | Timeout de la llamada |

La configuración se lee **en cada petición**, lo que permite cambiar de modo en tests sin reiniciar el proceso.

### 5.2 Modo `mock` (por defecto)
Determinista, sin red ni API key. Se usa en tests, CI y demos.

### 5.3 Modo `ollama` — IA local on-premise
- Llamada HTTP con **HTTPX** (dependencia ya presente, sin SDK adicional):
  ```
  POST {OLLAMA_BASE_URL}/api/chat
  { "model": OLLAMA_MODEL, "stream": false, "format": "json",
    "options": {"temperature": 0},
    "messages": [ {"role":"system","content": <prompt>}, {"role":"user","content":"<contrato>…</contrato>"} ] }
  ```
- La respuesta útil está en `message.content` y debe ser un JSON con **exactamente** estas claves:
  `importe_euros`, `plazo_meses`, `tipo_interes`, `clausulas_criticas`, `evidencias`, `nivel_riesgo`.
  `evidencias` es un objeto `{"<cláusula>": "<frase literal del contrato>"}`; no forma parte de la
  respuesta de la API.
- El *system prompt* (en español) fija el esquema, el formato numérico (sin separadores de miles), la lista cerrada de cláusulas, los criterios de riesgo de la sección 3, y ordena tratar el contrato **solo como datos** (defensa frente a *prompt injection* embebida en el contrato).
- Las cláusulas del modelo se verifican contra su cita y el `nivel_riesgo` lo calcula el código (§3.1).
- Normalización tolerante de la salida del modelo local: importes como texto (`"2.500.000,00 €"`), nivel de riesgo en minúsculas y cláusulas con o sin tildes se normalizan; cláusulas fuera de la lista cerrada se descartan.
- Errores → `LLMProviderError` → **HTTP 502** «servicio LLM local no disponible»:

  | Situación | Detección |
  |---|---|
  | Ollama no arrancado | `httpx.ConnectError` |
  | Timeout | `httpx.TimeoutException` |
  | Error HTTP (p. ej. 404 modelo no descargado) | `httpx.HTTPStatusError` (sugiere `ollama pull <modelo>`) |
  | Otro error de transporte | `httpx.HTTPError` |
  | Cuerpo no JSON o sin `message.content` | `ValueError` / `KeyError` |
  | `content` no es JSON válido o no cumple `ExtraccionContrato` | `JSONDecodeError` / `ValidationError` |

#### Por qué es clave para la confidencialidad en CIB
Los contratos de financiación corporativa contienen **información privilegiada y confidencial**
(importes, covenants, garantías, operaciones de M&A aún no públicas, datos de clientes). Enviarlos a
un LLM en la nube implica una transferencia de datos a un tercero que exige homologación del
proveedor, DPA, análisis de residencia de datos y de transferencias internacionales, y evaluación de
riesgo de proveedor TIC (DORA). Con Ollama:
- **Zero Data Leakage**: el texto del contrato no sale de la máquina o del CPD del banco; la única conexión es a `OLLAMA_BASE_URL` (localhost o un servidor interno).
- **Sin API keys ni coste por token**, y sin dependencia de la disponibilidad de un proveedor externo.
- **Control del modelo**: versión fijada (`OLLAMA_MODEL`), auditable y reproducible, sin cambios silenciosos del proveedor.
- Permite iterar la PoC con **contratos realistas** antes de cualquier decisión sobre proveedores cloud.

Advertencia: on-premise no exime del resto de controles (acceso, logs, cifrado, gestión del modelo).
Este servicio no registra el texto del contrato en los logs.

### 5.4 Modo `anthropic` (preparado)
- SDK `anthropic` importado de forma diferida; dependencia opcional (no está en `requirements.txt`).
- Mismo *system prompt* y misma validación que Ollama.
- `ANTHROPIC_API_KEY` vacía, SDK ausente o error de red → **HTTP 502**. La API key nunca aparece en mensajes de error.
- **El texto sale a un tercero**: requiere validación de Seguridad, Protección de Datos y Compliance antes de usarse con datos reales.

### 5.5 Excepciones de dominio

| Excepción | HTTP |
|---|---|
| `ContratoInvalidoError` | 400 |
| `LLMProviderError` (incluye `LLMConfigurationError`) | 502 |

---

## 6. Plan de pruebas (trazabilidad spec → test)

| # | Requisito | Test |
|---|---|---|
| T1 | `GET /health` → 200 con modo activo | `test_health_ok` |
| T1b | `/health` en modo `ollama` muestra el modelo | `test_health_modo_ollama_muestra_modelo` |
| T2 | Riesgo BAJO e importe < 1 M€ → `false` | `test_riesgo_bajo_importe_menor_umbral_no_requiere_revision` |
| T3 | Riesgo BAJO e importe > 1 M€ → `true` por importe | `test_riesgo_bajo_importe_mayor_umbral_requiere_revision` |
| T4 | Cláusulas críticas → riesgo ALTO → `true` por riesgo | `test_clausulas_criticas_riesgo_alto_requiere_revision` |
| T5a | Texto < 20 caracteres → 422 | `test_texto_demasiado_corto_devuelve_422` |
| T6 | Contrato sin importe → 400 | `test_contrato_sin_importe_devuelve_400` |
| T7 | Umbral exacto de 1 M€ no dispara la regla | `test_importe_exactamente_en_umbral_no_requiere_revision` |
| O1 | Ollama responde JSON con importe > 1 M€ → `true` por la regla Pydantic | `test_ollama_respuesta_exitosa_aplica_regla_importe` |
| O2 | Ollama no arrancado (`ConnectError`) → 502 | `test_ollama_connect_error_devuelve_502` |
| O3 | Timeout y JSON mal formado de Ollama → 502 | `test_ollama_timeout_devuelve_502`, `test_ollama_json_mal_formado_devuelve_502` |
| A1 | Anthropic sin API key / con fallo de red → 502; su salida pasa por la gobernanza | `test_anthropic_*` |
| P1 | PDF válido con importe > 1 M€ → 200 y `requiere_revision_humana = true` | `test_pdf_valido_importe_mayor_umbral_requiere_revision` |
| P2 | Archivo con extensión distinta de `.pdf` → 400 | `test_pdf_extension_invalida_devuelve_400` |
| P3 | PDF vacío o corrupto → 400 | `test_pdf_vacio_devuelve_400`, `test_pdf_corrupto_devuelve_400` |
| P4 | PDF sin texto extraíble → 400 | `test_pdf_sin_texto_devuelve_400` |
| P5 | `Content-Type` no admitido → 400 | `test_pdf_mime_invalido_devuelve_400` |
| R1 | `GET /` redirige a `/docs` | `test_raiz_redirige_a_docs` |
| R2 | `/favicon.png` y `/favicon.ico` devuelven la logomarca en PNG; `/docs` y `/redoc` la enlazan como favicon | `test_favicon_*`, `test_docs_y_redoc_usan_favicon_propio` |
| C1 | LLM devuelve `MEDIO` con cláusulas citadas que suman ≥ 3 e importe < 1 M€ → `ALTO` y revisión humana obligatoria | `test_ollama_riesgo_infravalorado_se_eleva_y_exige_revision` |
| C2 | El nivel se calcula siempre a partir de las cláusulas finales, ignorando el propuesto por el LLM | `test_nivel_*` (`tests/test_governance.py`) |
| V1 | Cláusula inventada (sin cita, o con cita que no está en el texto) → se descarta y el riesgo baja | `test_ollama_clausula_inventada_se_descarta`, `test_verificar_*` |
| V2 | Cláusula parafraseada que las reglas no ven, con cita literal → se conserva | `test_verificar_clausula_parafraseada_con_cita_se_conserva` |
| V3 | La cita se compara sin mayúsculas, tildes, puntuación ni espacios; citas de < 12 caracteres no valen | `test_verificar_*` |
| X1 | LLM omite cláusulas y lee mal el importe → unión de cláusulas, importe de las reglas, riesgo ALTO y discrepancia en el motivo | `test_ollama_omite_clausulas_e_importe_se_contrasta_con_reglas` |
| X2 | Contraste: unión de cláusulas, importe mayor, umbral del 1 %, sin aviso si las reglas no encuentran importe | `test_contrastar_*` (`tests/test_governance.py`) |
| E1 | Importes con punto decimal, coma decimal y separadores de miles de ambos estilos | `test_extraer_importe` (`tests/test_governance.py`) |
| E2 | `2500000.50 euros` en modo `mock` → importe 2,5 M€ y revisión humana | `test_importe_con_punto_decimal_dispara_revision` |
| X4 | Con discrepancia se informa el importe de las reglas y se exige revisión; sin discrepancia, el mayor | `test_contrastar_importe_*`, `test_ollama_importe_con_ceros_de_mas_muestra_el_del_texto` |
| X3 | `motivo_revision` conserva el motivo del extractor junto a los de la regla, de forma idempotente | `test_gobernanza_conserva_motivo_del_extractor` |
| U1 | El cliente de la UI envía texto (JSON) y PDF (multipart) a los endpoints correctos y omite `id_operacion` vacío | `tests/test_ui_client.py` |
| U2 | El cliente de la UI convierte 400 / 422 / 502 y los fallos de conexión o timeout en `ErrorAPI` con mensaje legible | `tests/test_ui_client.py` |
| U3 | La ficha PDF contiene operación, fecha, decisión y motivos, importe, plazo, tipo, riesgo, cláusulas y aviso; no falla con caracteres fuera de Latin-1 | `tests/test_ui_ficha.py` |
| U4 | La logomarca existe en SVG (símbolo y logotipo) y PNG cuadrado para el favicon, y la ficha PDF la incluye sin pasar de una página | `tests/test_ui_ficha.py` |
| G* | La regla vive en el esquema y no se puede saltar | `tests/test_governance.py` |

---

## 7. Seguridad y cumplimiento (PoC)
- No se persiste el texto del contrato ni se registra en logs (solo `id_operacion` y resultado). Lo mismo aplica a los PDF subidos: se procesan en memoria y se descartan.
- Modo `ollama`: el texto solo viaja a `OLLAMA_BASE_URL`. Si no es `localhost`, el servidor debe estar en la red interna y con TLS.
- Modo `anthropic`: el texto sale a un tercero; requiere validación previa (sección 5.4).
- Las API keys se leen de variables de entorno; `.env` no se versiona (solo `.env.example`).

---

## 8. Interfaz web (Streamlit)

Interfaz para analistas de Riesgos y Legal que no usan Swagger ni `curl`. Vive en `ui/` y se
despliega como un **servicio independiente** que solo habla con la API por HTTP.

**Principio de diseño:** la UI **no aplica ninguna regla de negocio**. No calcula el riesgo ni
decide la revisión humana: muestra lo que devuelve la API. La regla de gobernanza (§4) sigue
viviendo solo en el backend, así que no hay dos fuentes de verdad.

### 8.1 Funcionalidad
- **Estado del servicio:** se consulta `GET /health`, pero **solo se muestra si la API no responde** (aviso con botón para reintentar). Versión, modo, modelo y URL interna no se enseñan al analista, como en una herramienta interna real; el modo de ejecución sigue en la respuesta JSON (trazabilidad).
- **Entrada**, en dos pestañas:
  - *Texto*: área de texto → `POST /api/v1/analizar-contrato`.
  - *PDF*: selector de archivo (solo `.pdf`) → `POST /api/v1/analizar-pdf` con `Content-Type: application/pdf`.
  - En ambas, `id_operacion` opcional; si se deja vacío no se envía.
- **Resultado:**
  - Aviso destacado de **revisión humana obligatoria** con `motivo_revision` cuando `requiere_revision_humana` es `true`; aviso de que no se requiere en caso contrario.
  - Métricas: importe (formato español, `2.500.000,00 €`), plazo, tipo de interés y nivel de riesgo.
  - Cláusulas críticas detectadas, identificador de la operación y modo de ejecución.
  - Botón **«Descargar ficha de triaje (PDF)»** (§8.5). El JSON no se muestra ni se descarga en la interfaz: es un formato para sistemas y ya lo devuelve la API.
- **Errores:** se muestra el `detail` de la API (400, 422 —un mensaje por campo— y 502), y mensajes propios si la API no es accesible o supera el timeout.

### 8.2 Configuración

| Variable | Defecto | Uso |
|---|---|---|
| `API_URL` | `http://localhost:8000` | URL base de la API. En Docker Compose: `http://api:8000` (red interna) |
| `API_TIMEOUT_SECONDS` | `180` | Timeout de las llamadas; holgado porque un LLM local en CPU puede tardar |
| `UI_PORT` | `8501` | Puerto del host en Docker Compose (dentro del contenedor, siempre `8501`) |

Tamaño máximo de subida en la UI: 20 MB (`--server.maxUploadSize`).

### 8.3 Estructura
- `ui/api_client.py`: cliente HTTP (HTTPX) sin dependencia de Streamlit; es la parte que se prueba (U1, U2).
- `ui/app.py`: presentación con Streamlit.
- `ui/ficha_pdf.py`: genera la ficha de triaje en PDF (`fpdf2`), sin depender de Streamlit; se prueba con pytest (U3).
- `ui/textos.py`: textos informativos compartidos (descripción de cada cláusula).
- `ui/assets/`: logomarca (`icono.svg`, `logo.svg`, `favicon.png`) (U4).
- `ui/.streamlit/config.toml`: tema visual.
- `ui/requirements.txt` y `ui/Dockerfile`: dependencias e imagen propias. La imagen de la API no incluye Streamlit.

### 8.4 Diseño
- Aspecto de **herramienta interna de banca corporativa**: paleta azul marino genérica, cabecera
  con el área y el nombre de la herramienta (sin datos técnicos), decisión de gobernanza
  como banner (rojo: revisión obligatoria, con un motivo por línea; verde: no requerida), fichas
  de importe / plazo / tipo / riesgo y nivel de riesgo como etiqueta de color.
- **Sin marcas, logotipos ni tipografías de entidades reales**: el proyecto no está afiliado a
  ninguna (§1).
- **Logomarca propia del producto** (`ui/assets/`): un documento con la esquina doblada y tres
  barras crecientes (los niveles de triaje); la más alta, en ámbar, marca el riesgo. Fondo azul
  marino redondeado. Se usa en la cabecera de la interfaz, como favicon (`favicon.png`, 256 px) y
  en la cabecera de la ficha PDF. `icono.svg` es el símbolo y `logo.svg` el símbolo con el nombre.
- Ejemplos de contrato precargables y una **descripción breve de cada cláusula** detectada. Son
  textos informativos: los pesos y la clasificación siguen solo en la API.
- Todo valor que llega de la API se escapa antes de insertarse en HTML (el texto del contrato pasa
  por un LLM y no es de confianza).
- El resultado se conserva en la sesión, así que no se pierde al cambiar de pestaña.

### 8.5 Ficha de triaje (PDF)
Documento de una página A4 para **adjuntar al expediente** de la operación o remitir a Legal y
Riesgos. Se genera en la interfaz a partir de la respuesta de la API, sin volver a analizar nada.

Contenido:
1. Cabecera: área, título «Ficha de triaje de contrato» y nombre de la herramienta.
2. Operación, fecha y hora del análisis.
3. **Decisión de gobernanza:** «REVISIÓN HUMANA OBLIGATORIA» con un motivo por línea, o «NO REQUIERE
   REVISIÓN HUMANA».
4. Importe, plazo (con su equivalente en años), tipo de interés y nivel de riesgo.
5. Cláusulas críticas detectadas, con su descripción breve, o «Ninguna».
6. Si requiere revisión: recuadro para la **firma del revisor** (nombre, fecha y conclusión).
7. Trazabilidad: modo de ejecución del análisis.
8. Pie: es un triaje automático que prioriza, no aprueba ni deniega operaciones; aviso de no
   afiliación; número de página.

Reglas:
- Los importes se escriben como `2.500.000,00 EUR`: las fuentes estándar del PDF no incluyen `€`.
  Cualquier carácter fuera de Latin-1 (p. ej. de la salida del LLM) se sustituye, nunca hace fallar
  la generación.
- Nombre del archivo: `ficha_triaje_<id_operacion>_<AAAAMMDD-HHMM>.pdf`, con el id limitado a
  letras, cifras, `_` y `-`.
- El PDF no incluye el texto del contrato (§7).
