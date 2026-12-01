"""End-to-end: file -> ReportExtraction (the payload the backend receives)."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from . import extract, ingest, verify
from .analytes import ANALYTES, plausible_range
from .schema import (Advice, LabTarget, Measurement, Provenance, ReportExtraction,
                     RunInfo, SourceDoc)
from .units import normalize, parse_value

# flags that block auto-acceptance; everything else is informational
BLOCKING = {"unknown_analyte", "analyte_other", "value_not_numeric", "out_of_plausible_range",
            "not_found_on_page", "no_text_layer", "unit_not_normalized"}

DEFAULT_MODEL = "claude-haiku-5-5"


def process(path: str | Path, model: str = DEFAULT_MODEL, method: str = "vision+text",
            effort: str = "medium") -> ReportExtraction:
    doc = ingest.load(path)
    llm, info = extract.run(doc, model=model, method=method, effort=effort)
    return build(doc, llm, info)


def build(doc: ingest.Document, llm: extract.LLMExtraction, info: dict) -> ReportExtraction:
    warnings: list[str] = []
    measurements: list[Measurement] = []
    seen: set[tuple] = set()

    for m in llm.measurements:
        key = (m.page, m.raw_label.strip().lower(), m.raw_value.strip(), m.raw_unit.strip())
        if key in seen:
            continue
        seen.add(key)

        flags: list[str] = []
        analyte = m.analyte
        if analyte not in ANALYTES:
            flags.append("unknown_analyte")
            analyte = "other"
        elif analyte == "other":
            flags.append("analyte_other")

        qualifier, value = parse_value(m.raw_value)
        value_n, unit_n, unit_flags = normalize(value, m.raw_unit, m.raw_label)
        if value is None and analyte != "texture_class":
            flags.append("value_not_numeric")
        else:
            flags += unit_flags

        rng = plausible_range(analyte)
        if rng and value_n is not None and unit_n in ("%", "") and not (rng[0] <= value_n <= rng[1]):
            flags.append("out_of_plausible_range")

        found, bbox = verify.locate(doc, m.page, m.raw_value, m.raw_label)
        if found is False:
            flags.append("not_found_on_page")
        elif found is None:
            flags.append("no_text_layer")
        if m.is_derived:
            flags.append("derived_by_lab")

        measurements.append(Measurement(
            id=f"m{len(measurements) + 1:03d}",
            analyte=analyte, pool=m.pool, label=m.raw_label, label_en=m.label_en,
            method=m.method or None, is_derived=m.is_derived,
            value_raw=m.raw_value, qualifier=qualifier, value=value, unit_raw=m.raw_unit,
            value_normalized=value_n, unit_normalized=unit_n,
            provenance=Provenance(page=m.page, quote=f"{m.raw_label}: {m.raw_value} {m.raw_unit}".strip(),
                                  bbox=bbox, verified=found),
            flags=flags,
            status="needs_review" if BLOCKING & set(flags) else "accepted",
        ))

    # report-level consistency: sand + silt + clay should be ~100 % on a page
    by_page: dict[int, dict[str, float]] = defaultdict(dict)
    for m in measurements:
        if m.analyte in ("sand", "silt", "clay") and m.value is not None and m.unit_normalized == "%":
            by_page[m.provenance.page][m.analyte] = m.value
    for page, parts in by_page.items():
        if len(parts) == 3 and not 90 <= sum(parts.values()) <= 101:
            warnings.append(f"page {page}: sand+silt+clay = {sum(parts.values()):g} % (expected ~100)")

    if not measurements:
        warnings.append("no measurements extracted")
    if not doc.has_text_layer:
        warnings.append("no text layer (photo or scan): values are unverified and need review")

    # link targets to measurements on the same page with the same analyte/label
    targets: list[LabTarget] = []
    for t in llm.lab_targets:
        match = next((m.id for m in measurements if m.provenance.page == t.page and
                      (m.label.strip().lower() == t.raw_label.strip().lower() or m.analyte == t.analyte)), None)
        targets.append(LabTarget(measurement_id=match, analyte=t.analyte, label=t.raw_label,
                                 target_text=t.target_text, rating=t.rating, page=t.page))

    advice = [Advice(**a.model_dump()) for a in llm.advice]

    return ReportExtraction(
        source=SourceDoc(file_name=doc.file_name, sha256=doc.sha256, media_type=doc.media_type,
                         pages=len(doc.pages), has_text_layer=doc.has_text_layer),
        meta=llm.meta,
        measurements=measurements,
        lab_targets=targets,
        advice=advice,
        warnings=warnings,
        run=RunInfo(**info),
    )
