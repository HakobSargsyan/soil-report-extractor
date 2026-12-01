# Results (Claude Haiku 5.5, prompt v1, 3 reports, 130 labelled values)

Ground truth: [eval/ground_truth/](eval/ground_truth) · model outputs: [outputs/](outputs) ·
per-report metrics with every miss / false positive / field error: [eval/results/](eval/results)

| config | recall | precision | analyte acc | pool acc | unit+value acc | fully correct | auto-accept rate | **auto-accept precision** | in tok | out tok | sec |
|---|---|---|---|---|---|---|---|---|---|---|---|
| haiku-5-5 : **vision+text** (default) | **1.000** | 0.985 | 0.992 | 0.992 | 1.000 | **0.992** | 0.970 | **1.000** | 63,139 | 26,462 | 96 |
| haiku-5-5 : vision | 0.985 | 0.992 | 1.000 | 0.992 | 1.000 | 0.985 | 0.985 | **1.000** | 52,335 | 24,184 | 81 |
| haiku-5-5 : text | 0.977 | 1.000 | 1.000 | 0.969 | 1.000 | 0.977 | 0.992 | **1.000** | 25,474 | 30,526 | 104 |

Totals over the 3 reports. Cost at Haiku 5.5 prices ($0.10 / $0.50 per M tokens):
about **$0.02 for all three reports** with vision+text.

Per report (vision+text): Italian 22/22 found, 22/22 fully correct; Penn State
15/15 found, 15/15 correct (1 pool label debatable); Eurofins 93/93 found, 2
extra values, 1 wrong analyte code, both routed to review.

## Reading the numbers

- **Auto-accept precision is 100% in every setup.** All model mistakes
  were caught by the checks and sent to `needs_review` (`analyte_other`,
  `not_found_on_page`, `unit_not_normalized`). This is the metric
  that matters for the backend: nothing wrong is stored without a human seeing it.
- **vision+text is the only setup that found every value** (recall 1.0). Text-only
  missed values that are printed in prose or inside a figure (Eurofins
  p4 "P-supplying capacity is 15", p5/p6 restated values). Images alone missed
  the same figure/prose values but not table values.
- **Text-only is cheaper on input** (no images) and still very good on
  born-digital PDFs. It also got the misaligned Italian Cu/B values right. But
  it can't handle photos, and it confused the pool for Penn State's Mehlich-3
  exchangeable cations (labelled "available").
- **Remaining errors, vision+text:**
  1. Eurofins p5: two numbers from the organic-matter *projection* figure
     (OM after 1 year 2,3 %, breakdown rate 3,1 %) extracted as measurements;
     both mapped to `other` → review.
  2. Eurofins p2: "Soil crumbling" mapped to `other` although the catalog has
     `soil_crumbling` → review.
  3. Penn State "Acidity": pool `not_applicable` vs labelled `exchangeable`
     (arguably a labelling choice, not a model error).
- **Values that need review in the default setup (3%)** are the errors above, plus
  Eurofins' `Ca-plant available 1,9 mmol Ca/l` (a concentration in the extract
  solution, which we deliberately don't convert to mg/kg).

## Caveats

- 3 reports is a **development set**: the prompt was written while looking at
  them, so these numbers are an upper bound. The held-out report the AygiGen team will
  use is the first real test.
- One ground-truth row was added after the first run (Eurofins p5 restated OM
  2,6 %) to make labelling consistent with the p6 restated value; this is
  documented in the ground-truth file.
- One code bug found by the eval was fixed after the first run (`% moisture` unit
  not recognised); the model outputs were *not* re-generated, only re-processed
  (`--rebuild`).
- Only Haiku 5.5 was run (budget). The next step is the same matrix on Sonnet 5.5
  to see whether the extra cost buys anything on harder documents (photos,
  scans).

## Not yet measured
- Photos / scans: extraction works (`--method vision`), but every value goes to review
  in v1 (no text layer to check against). Needs a photo test set and an OCR step.
- Lab target and advice extraction is produced (e.g. Eurofins: 44 targets, 48
  advice items) but not scored against ground truth.
