"""LLM extraction step: document pages -> LLMExtraction (verbatim values only)."""

from __future__ import annotations

import base64
import time

import anthropic

from .analytes import catalog_for_prompt
from .ingest import Document
from .schema import LLMExtraction

PROMPT_VERSION = "v1"

SYSTEM = """You extract soil laboratory test reports into structured data for a farm-management app.
Reports come from any lab, country and language. Be exhaustive and literal.

Separate three kinds of content:
1. MEASUREMENTS: values the lab measured or calculated for THIS soil sample (tables, and also numbers stated in prose, e.g. "P-supplying capacity is 15").
2. LAB TARGETS: reference / target / optimum ranges and ratings (low/normal/high, bar charts, 'Deficient/Optimum'). These describe how the lab judges a measurement; never output them as measurements.
3. ADVICE: recommendations (fertilizer or lime rates, crop-based doses, timing, management tips, interpretation text). Never output advice amounts as measurements.

Rules for measurements:
- One entry per printed value. If the same parameter is printed twice (e.g. summary table and detailed lab table, or in two different units), output each occurrence with its own page.
- Copy raw_value EXACTLY as printed: keep decimal commas, '<' / '>' qualifiers, spaces. Never convert, round or compute.
- raw_unit: the unit printed for that value (row, column header or label, e.g. 'ppm' inside 'Fosforo assim. P ppm'). Include the element/oxide if printed ('kg N/ha', 'mg P2O5/100 g'). If the label names an oxide (e.g. 'Phosphate (P2O5)') and the unit is 'lb/A', write 'lb P2O5/A'. '' if unitless.
- Skip empty cells and tests that were not run. Skip sample metadata (dates, IDs, acreage, depth) - those go in `meta`.
- In tables whose text layer is misaligned, trust the page IMAGE for which value belongs to which label.
- analyte: choose the closest code from the catalog below; use 'other' only if nothing fits.
- pool, for element codes: 'total' (total / Kjeldahl / total stock), 'available' (assimilable, plant-available, extractable: Olsen, Mehlich, CaCl2, DTPA, Bray), 'exchangeable' (scambiabile / exchangeable cations), 'stock' (labs that report a separate 'soil stock' / reserve pool), 'unknown'. For non-element codes use 'not_applicable'.
- is_derived: true only when the report says the value is calculated from other results (e.g. 'values on page 1 are calculated from the analysis results').

Analyte catalog (code: meaning):
{catalog}
"""

USER_TAIL = """Extract every measurement, lab target and advice item from this {n}-page soil report.
{text_note}"""


def _content(doc: Document, method: str) -> list[dict]:
    blocks: list[dict] = []
    for p in doc.pages:
        if method in ("vision", "vision+text"):
            blocks.append({"type": "text", "text": f"=== PAGE {p.number} IMAGE ==="})
            blocks.append({
                "type": "image",
                "source": {"type": "base64", "media_type": "image/png",
                           "data": base64.standard_b64encode(p.png).decode()},
            })
        if method in ("text", "vision+text") and p.text.strip():
            blocks.append({"type": "text",
                           "text": f"=== PAGE {p.number} TEXT LAYER (reading order may be wrong) ===\n{p.text}"})
    if method == "vision+text":
        note = "Each page is given as an image plus its PDF text layer. Use the text layer for exact characters, the image for layout."
    elif method == "text":
        note = "Only the PDF text layer is available; column alignment may be lost."
    else:
        note = "Only page images are available."
    blocks.append({"type": "text", "text": USER_TAIL.format(n=len(doc.pages), text_note=note)})
    return blocks


def run(doc: Document, model: str, method: str = "vision+text", effort: str = "medium",
        client: anthropic.Anthropic | None = None) -> tuple[LLMExtraction, dict]:
    if method == "text" and not doc.has_text_layer:
        method = "vision"
    client = client or anthropic.Anthropic()
    t0 = time.time()
    with client.messages.stream(
        model=model,
        max_tokens=64000,
        system=SYSTEM.format(catalog=catalog_for_prompt()),
        messages=[{"role": "user", "content": _content(doc, method)}],
        output_format=LLMExtraction,
        output_config={"effort": effort},
    ) as stream:
        msg = stream.get_final_message()

    if msg.stop_reason == "refusal":
        raise RuntimeError(f"Model refused: {getattr(msg, 'stop_details', None)}")
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Output truncated (max_tokens); split the document into page batches")

    parsed = getattr(msg, "parsed_output", None)
    if parsed is None:
        text = "".join(b.text for b in msg.content if b.type == "text")
        parsed = LLMExtraction.model_validate_json(text)

    info = {
        "model": model,
        "method": method,
        "prompt_version": PROMPT_VERSION,
        "input_tokens": msg.usage.input_tokens,
        "output_tokens": msg.usage.output_tokens,
        "seconds": round(time.time() - t0, 1),
    }
    return parsed, info
