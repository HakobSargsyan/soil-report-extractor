"""Output schemas.

Two layers:

1. `LLM*` models: what the model is asked to return. Kept flat and string-typed
   on purpose: the model copies values *verbatim* (e.g. "8,24", "< 140") and
   never converts units. Parsing and conversion happen in deterministic code,
   where they are testable and cannot be hallucinated.

2. `Report*` / `Measurement`: the contract with the backend. Every measurement
   carries the verbatim source, a parsed value, an optional normalized value,
   provenance (page + bounding box + whether we could verify it against the
   document text), validation flags and a status the backend can act on.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SCHEMA_VERSION = "0.1.0"

# ---------------------------------------------------------------------------
# 1. What the LLM returns
# ---------------------------------------------------------------------------

Pool = Literal["total", "available", "exchangeable", "stock", "not_applicable", "unknown"]


class LLMMeasurement(BaseModel):
    page: int = Field(description="1-based page number where the value is printed")
    raw_label: str = Field(description="Parameter label exactly as printed, original language")
    label_en: str = Field(description="Short English name of the parameter")
    raw_value: str = Field(description="Value exactly as printed, incl. qualifiers like '<' and decimal commas")
    raw_unit: str = Field(description="Unit exactly as printed next to the value or in the column header; '' if none")
    analyte: str = Field(description="Code from the analyte catalog, or 'other'")
    pool: Pool
    method: str = Field(description="Extraction / analysis method if stated (e.g. 'Olsen', 'Mehlich 3', 'CaCl2'); '' if not stated")
    is_derived: bool = Field(description="True if the lab states this value is calculated from other results (e.g. per-hectare conversions)")


class LLMTarget(BaseModel):
    """A lab's reference range or rating for a measurement. Not a measurement."""
    page: int
    raw_label: str
    analyte: str
    target_text: str = Field(description="Target / optimum range as printed, e.g. '13 - 17' or '> 6,4'; '' if only a rating")
    rating: str = Field(description="Lab's rating of the result as printed or shown in a bar chart (e.g. 'low', 'BASSO', 'Optimum'); '' if none")


class LLMAdvice(BaseModel):
    """Recommendations / interpretation text from the lab. Never a measurement."""
    page: int
    kind: Literal["fertilizer_rate", "lime", "management", "interpretation", "other"]
    nutrient: str = Field(description="Nutrient or product the advice is about; '' if general")
    crop: str = Field(description="Crop the advice is for; '' if not crop-specific")
    amount: str = Field(description="Recommended amount as printed; '' if none")
    unit: str = Field(description="Unit of the amount as printed; '' if none")
    text: str = Field(description="The advice, verbatim or a close paraphrase in the original language, max ~300 chars")


class LLMReportMeta(BaseModel):
    lab_name: str
    lab_country: str
    report_language: str = Field(description="ISO 639-1 code of the report language")
    sample_id: str
    sampling_date: str = Field(description="As printed; '' if absent")
    report_date: str = Field(description="As printed; '' if absent")
    sampling_depth: str = Field(description="As printed, e.g. '20 - 30 cm'; '' if absent")
    crop: str = Field(description="Crop(s) named on the report; '' if none")


class LLMExtraction(BaseModel):
    meta: LLMReportMeta
    measurements: list[LLMMeasurement]
    lab_targets: list[LLMTarget]
    advice: list[LLMAdvice]


# ---------------------------------------------------------------------------
# 2. The backend contract
# ---------------------------------------------------------------------------

class Provenance(BaseModel):
    page: int
    quote: str = Field(description="Label + value as printed")
    bbox: list[float] | None = Field(None, description="[x0, y0, x1, y1] of the value, as fractions of page width/height")
    verified: bool | None = Field(None, description="True: value text found on that page's text layer. False: not found. None: no text layer (photo/scan)")


class Measurement(BaseModel):
    id: str
    analyte: str
    pool: str
    label: str
    label_en: str
    method: str | None
    is_derived: bool
    value_raw: str
    qualifier: Literal["<", ">", "<=", ">="] | None
    value: float | None
    unit_raw: str
    value_normalized: float | None
    unit_normalized: str | None
    provenance: Provenance
    flags: list[str] = []
    status: Literal["accepted", "needs_review"]


class LabTarget(BaseModel):
    measurement_id: str | None
    analyte: str
    label: str
    target_text: str
    rating: str
    page: int


class Advice(BaseModel):
    kind: str
    nutrient: str
    crop: str
    amount: str
    unit: str
    text: str
    page: int


class SourceDoc(BaseModel):
    file_name: str
    sha256: str
    media_type: str
    pages: int
    has_text_layer: bool


class RunInfo(BaseModel):
    model: str
    method: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    seconds: float


class ReportExtraction(BaseModel):
    schema_version: str = SCHEMA_VERSION
    source: SourceDoc
    meta: LLMReportMeta
    measurements: list[Measurement]
    lab_targets: list[LabTarget]
    advice: list[Advice]
    warnings: list[str]
    run: RunInfo
