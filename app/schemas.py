"""Esquemas Pydantic v2 del servicio.

La regla de gobernanza bancaria (Human-in-the-loop) vive aquí, en el propio esquema de
respuesta, para que ningún extractor (mock, LLM o futuros) pueda saltársela.
Ver SPEC.md §4.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

NivelRiesgo = Literal["BAJO", "MEDIO", "ALTO"]

#: Umbral de importe (EUR). Estrictamente mayor → revisión humana obligatoria.
UMBRAL_IMPORTE_REVISION_EUR: float = 1_000_000.0

CLAUSULAS_CRITICAS_CONOCIDAS: tuple[str, ...] = (
    "vencimiento anticipado",
    "cambio de control",
    "garantía hipotecaria",
    "cross-default",
)


def _sin_tildes(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in base if not unicodedata.combining(c)).lower()


_ALIAS_CLAUSULAS: dict[str, str] = {
    "vencimiento anticipado": "vencimiento anticipado",
    "cambio de control": "cambio de control",
    "garantia hipotecaria": "garantía hipotecaria",
    "cross default": "cross-default",
    "crossdefault": "cross-default",
    "incumplimiento cruzado": "cross-default",
}


def formatear_euros(importe: float) -> str:
    """Formatea un importe al estilo español: 2.500.000,00 €."""
    return f"{importe:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


class ContratoRequest(BaseModel):
    """Petición de análisis de un contrato de préstamo corporativo."""

    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)

    texto_contrato: str = Field(
        ...,
        min_length=20,
        description="Texto íntegro (o extracto relevante) del contrato.",
        examples=[
            "Contrato de préstamo corporativo por importe de 2.500.000,00 € a un plazo de "
            "60 meses, tipo de interés Euríbor a 12 meses + 1,75%. Incluye cláusula de "
            "cross-default y vencimiento anticipado."
        ],
    )
    id_operacion: Optional[str] = Field(
        default=None,
        max_length=64,
        description="Identificador de la operación. Si no se informa, se genera uno.",
        examples=["CIB-2026-0042"],
    )


class ExtraccionContrato(BaseModel):
    """Salida 'en bruto' de un extractor (mock o LLM), antes de aplicar gobernanza.

    Es deliberadamente tolerante en tipos (no estricta) porque también valida JSON
    generado por un LLM.
    """

    model_config = ConfigDict(extra="ignore")

    importe_euros: float = Field(..., ge=0)
    plazo_meses: int = Field(..., ge=0)
    tipo_interes: str = "NO_DETECTADO"
    clausulas_criticas: list[str] = Field(default_factory=list)
    #: Cita literal del contrato por cláusula (solo modos LLM, SPEC §3.1). No sale en la API.
    evidencias: dict[str, str] = Field(default_factory=dict)
    nivel_riesgo: NivelRiesgo
    requiere_revision_humana: bool = False
    motivo_revision: Optional[str] = None

    # --- Normalización tolerante de salidas de LLM (sobre todo modelos locales pequeños) ---
    @field_validator("importe_euros", mode="before")
    @classmethod
    def _importe_desde_texto(cls, v: Any) -> Any:
        """Acepta '2.500.000,00 €' o '2500000.50' además de números."""
        if isinstance(v, str):
            limpio = re.sub(r"[^\d.,]", "", v)
            if "," in limpio:  # formato español: puntos de miles y coma decimal
                limpio = limpio.replace(".", "").replace(",", ".")
            elif limpio.count(".") > 1:  # '2.500.000'
                limpio = limpio.replace(".", "")
            elif re.fullmatch(r"\d{1,3}\.\d{3}", limpio):  # '750.000'
                limpio = limpio.replace(".", "")
            return limpio or v
        return v

    @field_validator("nivel_riesgo", mode="before")
    @classmethod
    def _nivel_mayusculas(cls, v: Any) -> Any:
        return v.strip().upper() if isinstance(v, str) else v

    @field_validator("tipo_interes", mode="before")
    @classmethod
    def _tipo_interes_vacio(cls, v: Any) -> Any:
        return v if isinstance(v, str) and v.strip() else "NO_DETECTADO"

    @field_validator("clausulas_criticas", mode="before")
    @classmethod
    def _clausulas_canonicas(cls, v: Any) -> Any:
        """Mapea a la lista cerrada de cláusulas (sin tildes/mayúsculas) y descarta el resto."""
        if v is None:
            return []
        if not isinstance(v, list):
            return v
        resultado: list[str] = []
        for item in v:
            clave = _sin_tildes(str(item)).replace("-", " ").strip()
            canonica = _ALIAS_CLAUSULAS.get(clave)
            if canonica and canonica not in resultado:
                resultado.append(canonica)
        return resultado

    @field_validator("evidencias", mode="before")
    @classmethod
    def _evidencias_canonicas(cls, v: Any) -> Any:
        """Claves a la lista cerrada de cláusulas; ignora formatos inesperados del LLM."""
        if not isinstance(v, dict):
            return {}
        resultado: dict[str, str] = {}
        for clave, cita in v.items():
            canonica = _ALIAS_CLAUSULAS.get(_sin_tildes(str(clave)).replace("-", " ").strip())
            if canonica and isinstance(cita, str) and cita.strip():
                resultado[canonica] = cita.strip()
        return resultado


class AnalisisContratoResponse(BaseModel):
    """Resultado del triaje. La regla de gobernanza se aplica siempre al construirlo."""

    model_config = ConfigDict(strict=True, extra="forbid")

    id_operacion: str
    importe_euros: float = Field(..., ge=0)
    plazo_meses: int = Field(..., ge=0)
    tipo_interes: str
    clausulas_criticas: list[str]
    nivel_riesgo: NivelRiesgo
    requiere_revision_humana: bool
    motivo_revision: Optional[str] = None
    modo_ejecucion: str

    @model_validator(mode="after")
    def aplicar_regla_gobernanza(self) -> "AnalisisContratoResponse":
        """Human-in-the-loop (SPEC §4).

        requiere_revision_humana = True si nivel_riesgo == "ALTO" o importe > 1.000.000 €.
        La regla solo escala (nunca desescala) y es idempotente.
        """
        motivos: list[str] = []
        if self.nivel_riesgo == "ALTO":
            motivos.append("Nivel de riesgo ALTO")
        if self.importe_euros > UMBRAL_IMPORTE_REVISION_EUR:
            motivos.append(
                f"Importe {formatear_euros(self.importe_euros)} superior al umbral de "
                f"{formatear_euros(UMBRAL_IMPORTE_REVISION_EUR)}"
            )

        if motivos:
            if self.requiere_revision_humana and self.motivo_revision:
                # Se conserva el motivo propio del extractor (p. ej. discrepancia, SPEC §3.2)
                # sin duplicar los de la regla: así la validación sigue siendo idempotente.
                for parte in self.motivo_revision.split("; "):
                    if parte and parte not in motivos:
                        motivos.append(parte)
            self.requiere_revision_humana = True
            self.motivo_revision = "; ".join(motivos)
        elif self.requiere_revision_humana:
            # El extractor pidió revisión por prudencia: se respeta.
            self.motivo_revision = self.motivo_revision or "Revisión solicitada por el extractor"
        else:
            self.motivo_revision = None
        return self
