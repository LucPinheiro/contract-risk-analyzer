---
description: Aplica un cambio de comportamiento siguiendo la metodología Spec-First (SPEC → código → tests → README)
argument-hint: <descripción del cambio>
---

Aplica este cambio siguiendo la metodología Spec-First del proyecto: $ARGUMENTS

Sigue estos pasos en orden y no pases al siguiente sin terminar el anterior:

1. **Análisis.** Lee las secciones de `SPEC.md` afectadas y el código relacionado. Si el cambio
   toca la regla de gobernanza (§4), las cláusulas verificadas y el cálculo del riesgo (§3.1) o el contraste con reglas
   (§3.2), explica primero qué invariante de `CLAUDE.md` afecta y cómo se mantiene. Si el cambio
   rebajaría la protección (que un contrato deje de marcarse para revisión humana), detente y
   pregunta antes de seguir.

2. **SPEC.** Actualiza `SPEC.md`:
   - la sección correspondiente, con el comportamiento nuevo y sus casos de error;
   - una fila nueva en el **historial de cambios** y la **versión de la spec**;
   - las filas de la tabla de trazabilidad de §6 para los tests que vas a escribir.

3. **Implementación.** Cambia `app/` (o `ui/`) con el mínimo código necesario. Si cambia la API,
   sube `__version__` en `app/__init__.py` y los ejemplos de `/health` en SPEC y README.

4. **Tests.** Escribe los tests indicados en la trazabilidad, sin red (ver convenciones en
   `CLAUDE.md`). Incluye al menos un caso que falle sin el cambio.

5. **Verificación.** Ejecuta `pytest -v`. Si algo falla, corrige el código o el dato de prueba;
   nunca relajes la regla de gobernanza.

6. **Documentación.** Actualiza `README.md` si cambia el uso (endpoints, variables, comandos).

Termina con un resumen: qué cambió en la SPEC (versión), qué archivos tocaste, cuántos tests
pasan y cualquier riesgo o decisión que deba revisar una persona.
