# Design: soil lab report → structured measurements

## 1. Problem and principles

A grower uploads a soil lab report (PDF or phone photo). AygiGen proposes every
measurement as a structured value, links each one to where it appears in the
report, and keeps the lab's targets and advice separate from the measurements.
Reports come from any lab, country and language.

What the three example reports already show:

| Report | What makes it hard |
|---|---|
| AGRI 2000 (Italy), 1 p. | Italian labels, decimal commas, mixed units (ppm, ‰, meq/100 g), rating bars. **The PDF text layer puts Cu and B one line below their labels**: text-only extraction would pair them wrongly. |
| Eurofins Agro (NL), 7 p. | ~90 values, the same analyte in up to 3 forms (kg/ha on p1, mg/kg or mmol+/kg on p7, and a prose mention), oxides (P2O5), `<` qualifiers, targets beside every value, 3 pages of advice, and one measurement hidden in prose ("P-supplying capacity is 15"). |
| Penn State (US), 2 p. | lb/A expressed as oxides (P2O5, K2O, MgO, CaO), recommendations formatted exactly like results ("Phosphate (P2O5): 100 lb/A"), empty optional-test columns. |

Principles that follow:

1. **The model reads; code computes.** The LLM copies values and units *verbatim*
   (`"8,24"`, `"< 140"`, `"mg P2O5/100 g"`) and maps labels to a fixed vocabulary.
   Number parsing, unit and oxide conversion, and range checks are
   deterministic code ([units.py](src/soilx/units.py)). Conversions can't be
   hallucinated and are unit-tested.
2. **Every value is grounded.** Each measurement is searched for on its claimed
   page in the PDF text layer, and gets a bounding box for the UI
   ([verify.py](src/soilx/verify.py)). Values that can't be found are not stored automatically.
3. **Propose, don't decide.** The output is a proposal with a per-value status
   (`accepted` / `needs_review`). The backend stores accepted values; the grower
   or an agronomist confirms the rest. Precision on auto-accepted values matters
   more than coverage.
4. **Keep the reported value.** Store reported value + unit next to the normalized
   ones; never overwrite what the lab printed.

## 2. What the feature outputs

### In scope
- Every **measured or lab-calculated value for the sample**, wherever printed
  (tables, figures with numbers, prose), one record per printed occurrence.
- **Lab targets/ratings** (ranges, low/optimum/high) as a separate list, linked
  to the measurement they describe.
- **Advice** (fertilizer/lime rates, crop doses, management text) as a separate
  list. Never mixed with measurements.
- Report **metadata**: lab, country, language, sample id, sampling/report date,
  depth, crop.

### Out of scope (v1)
- Generating AygiGen's own recommendations or reinterpreting lab ratings.
- Converting area-based values (kg/ha, lb/A) to concentrations. That needs bulk
  density and depth assumptions; the backend can do it later with explicit inputs.
- Plant tissue, water and manure reports (same pipeline, different vocabulary; later).
- Multi-sample reports are only partly handled: the schema has one sample per
  report. Next step: a `samples[]` level.
- Handwritten values.

### Schema ([schema.py](src/soilx/schema.py), example: [outputs/](outputs))

```jsonc
{
  "schema_version": "0.1.0",
  "source": {"file_name", "sha256", "media_type", "pages", "has_text_layer"},
  "meta":   {"lab_name", "lab_country", "report_language", "sample_id",
             "sampling_date", "report_date", "sampling_depth", "crop"},
  "measurements": [{
     "id": "m012",
     "analyte": "P",                 // controlled vocabulary (analytes.py), or "other"
     "pool": "available",            // total | available | exchangeable | stock | not_applicable | unknown
     "label": "Fosforo assim. P ppm",// as printed, original language
     "label_en": "Available phosphorus",
     "method": "Olsen",              // if printed
     "is_derived": false,            // lab says it is calculated from other results
     "value_raw": "12", "qualifier": null, "value": 12.0, "unit_raw": "ppm",
     "value_normalized": 12.0, "unit_normalized": "mg/kg",
     "provenance": {"page": 1, "quote": "Fosforo assim. P ppm: 12 ppm",
                    "bbox": [0.40, 0.42, 0.43, 0.44], "verified": true},
     "flags": [],                    // e.g. converted_from_oxide:P2O5, area_based, not_found_on_page
     "status": "accepted"            // or needs_review
  }],
  "lab_targets": [{"measurement_id", "analyte", "label", "target_text", "rating", "page"}],
  "advice":      [{"kind", "nutrient", "crop", "amount", "unit", "text", "page"}],
  "warnings": ["page 1: sand+silt+clay = 87 % (expected ~100)"],
  "run": {"model", "method", "prompt_version", "input_tokens", "output_tokens", "seconds"}
}
```

Design choices in the schema:
- **`analyte` + `pool` instead of one long code.** "K" is a single element, but the pool
  (exchangeable vs plant-available vs total) changes the agronomic meaning. Labs
  differ mostly in pool and method, so these are separate fields.
- **`other` is allowed and always goes to review.** Without it the model would
  force unknown parameters into the wrong code.
- **Status logic.** `needs_review` if any blocking flag is present: unknown or
  `other` analyte, non-numeric value, out-of-range value, value not found on the page,
  no text layer (photo), or a unit that can't be normalized.

## 3. Methods and models to compare

### Methods (input given to the model)
| Method | Idea | Expected trade-off |
|---|---|---|
| **text** | PDF text layer only | Cheapest; fails on misaligned tables (Italian Cu/B) and photos |
| **vision** | Page images only | Works for photos; may misread digits |
| **vision+text** | Images + text layer per page | Image for layout, text for exact characters. Default choice |
| OCR + LLM (not built) | Tesseract/cloud OCR, then text LLM | Needed for word boxes on photos; adds a component |
| Template parsers (not built) | Rules per known lab | High precision for big labs; doesn't scale to new labs or languages. Could serve as a fast path for the top 3–5 labs by volume |

A specialised document model (e.g. a layout model fine-tuned on tables) is only
worth considering once we have a few hundred labelled reports. A general LLM
plus a vocabulary is the right starting point with 3 reports.

### Models
Compare cost/quality across tiers of the same family first (Haiku 5.5 → Sonnet
5.5 → Opus 5.5), then one other vendor's vision model as a check against
vendor lock-in. Choose the **cheapest model that clears the release thresholds
(§5) on the test set**, not the best-scoring one. Effort/thinking level is a
second knob to sweep.

*This submission evaluates Haiku 5.5 in all three methods* (budget limit).
Sonnet/Opus runs are one flag away: `--configs claude-sonnet-5-5:vision+text`.

### Results on the 3 example reports (130 labelled values)

See [eval/results/summary.md](eval/results/summary.md) and per-report details
in `eval/results/*.json`. Discussion in [RESULTS.md](RESULTS.md).

## 4. Building the test set with product and domain experts

1. **Collect.** Sample real uploads by lab × country × language × file type
   (born-digital PDF, scan, phone photo, multi-sample report). Start with about 30
   reports covering the 10 most common labs plus a long tail; add public examples
   (university extension labs publish sample reports). Strip personal data
   before storing.
2. **Annotation guide, written with an agronomist.** It sets rules for the hard cases
   found here: restated values (count each printed occurrence), derived per-hectare
   values, targets vs measurements, prose measurements, oxides, `<` values,
   "not tested" cells, model projections such as the Eurofins OM balance
   (not measurements). The guide is versioned with the test set.
3. **Label.** The model pre-fills; two annotators correct independently using a simple
   review UI that shows the bbox. An agronomist settles disagreements, especially
   on analyte/pool mapping, the one place where domain judgment is needed.
   Track agreement between annotators; a low-agreement field means the guide or the
   schema needs work, not more labelling.
4. **Split.** Keep a *held-out* set the prompt is never tuned on, split **by lab**:
   the real risk is a lab we have never seen. Add a few deliberately hard
   documents (rotated photo, two samples, a table across two pages).
5. **Product sign-off.** The product owner decides which fields must be perfect
   for launch (e.g. pH, OM, P, K, Mg, CEC drive the nutrient plans) and what review
   rate the grower UX can tolerate.

## 5. Metrics, baseline, release thresholds

Each ground-truth value is matched one-to-one to a prediction on the same page with
the same parsed value ([run_eval.py](eval/run_eval.py)).

| Metric | Why |
|---|---|
| **Recall** (values found / labelled) | Missing values = grower retypes them |
| **Precision** (matched / predicted) | Extra values = advice or targets leaking into measurements |
| **Analyte, pool, unit+value accuracy** on matched pairs | Correct number under the wrong name or unit is the most damaging error |
| **Fully correct recall** | Strictest end-to-end score |
| **Auto-accept precision** (fully correct / auto-accepted) | **The release metric.** Wrong values stored without review poison downstream advice |
| **Auto-accept rate** | UX cost: how much the grower has to review |
| Provenance verified rate | Values grounded in the document |
| Cost (tokens) and latency per report | Unit economics; upload UX |

Report metrics overall (micro), per lab and per language, and for the "critical
analytes" subset.

**Baseline.** The `text` method with the cheapest model is the floor any change has
to beat; the manual-entry status quo (0% automated, 100% "review") is
the product baseline.

**Release thresholds (proposal; to agree with product and agronomy):**
- Auto-accept precision **≥ 99.5%** overall and **100% on critical analytes**
  in the held-out set.
- Recall ≥ 95%, precision ≥ 95%.
- Auto-accept rate ≥ 80% on born-digital PDFs (photos can start at 0% auto-accept).
- No lab in the test set below 90% recall.
- p95 latency < 60 s, cost < $0.05 per report.

## 6. Production integration

```
upload ─▶ object store ─▶ queue ─▶ extractor worker ─▶ validation ─▶ DB (proposed) ─▶ review UI ─▶ DB (confirmed)
                                   (this repo)          (backend)
```

- **Async job** keyed by file SHA-256 (idempotent; re-uploads are free). The worker
  returns the JSON above; the payload is checked against the versioned JSON Schema.
- **The backend re-validates.** Never trust the worker: catalog codes, units,
  ranges, duplicate (analyte, pool, unit) per sample, crosschecks (sand+silt+clay ≈
  100, sum of saturation ≤ ~105, ppm ↔ kg/ha consistency where both exist).
- **Storage.** `soil_sample` ← `measurement` (value, unit, normalized, provenance,
  status, extractor version) and separate `lab_target` and `lab_advice` tables.
  Store model, prompt version and schema version on every row.
- **Review UI.** Shows the page image with the bbox highlighted; one-click
  accept/edit. The edits *are* the new labels.
- **Photos.** v1 sends photos to review (no text layer to check against). v2: run OCR
  to get word boxes, then the same `verify` step works unchanged.
- **Long reports.** Batch pages (e.g. 4 per call) and merge; caching the
  system prompt cuts cost.

## 7. Regressions, monitoring, feedback loop

- **CI regression gate.** Every change to prompt, model, schema or code runs the
  eval on the test set. Cached model outputs make deterministic-code changes free
  to re-score (`--rebuild`). A merge is blocked if auto-accept precision drops or
  any critical-analyte metric drops. Run the full model eval nightly and on model
  version bumps.
- **Pin model versions**; treat a new model as a candidate that must pass the
  same gate.
- **Production monitoring (no labels needed):**
  - review rate and the distribution of flags (`not_found_on_page`, `analyte_other`, …), per lab;
  - **edit rate in review** (accepted values that users then changed = the real precision);
  - new/unknown lab names, languages, page counts;
  - share of `other` analytes, unit-normalization failures;
  - cost, latency, refusals, truncations, schema-validation failures.
  Alert when any of these moves by more than a set amount from its 7-day baseline.
- **Feedback loop.** Every user edit or rejection is logged as
  (document, predicted, corrected). Weekly: sample these plus random accepted
  values, an annotator confirms them, and they go into the test set, tagged by
  failure type. New labs automatically get a few reports labelled. The test set
  grows where the system fails.

## 8. Known limitations of this version

- Only Haiku 5.5 was evaluated (budget); no Sonnet/Opus comparison yet.
- 3 reports is a development set, not a test set: the prompt was written while
  looking at them. Treat the scores as an upper bound.
- Photos are supported for extraction but are always sent to review (no OCR step yet).
- Ground truth was transcribed with AI help and checked automatically against the PDF text; it has not been double-annotated by a human.
- One sample per report.
