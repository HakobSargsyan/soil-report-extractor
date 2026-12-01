# soil-report-extractor

First working version of an AygiGen feature: read a soil lab report (PDF or
photo, any lab, any language) and propose every measurement as a structured,
validated value. Each value is linked to where it appears in the report, and
the lab's targets and advice are kept separate.

- **Design and reasoning:** [DESIGN.md](DESIGN.md)
- **Results:** [RESULTS.md](RESULTS.md) · raw: [eval/results/](eval/results)
- **AI tools and workflow:** [AI_TOOLS.md](AI_TOOLS.md)
- **Reports used:** [reports/README.md](reports/README.md)
- **Ground truth:** [eval/ground_truth/](eval/ground_truth) · **model outputs:** [outputs/](outputs)

## How it works

```
file ─▶ ingest ─▶ LLM extraction ─────▶ parse + normalize ─▶ ground in document ─▶ validate ─▶ JSON
        (pages:   (Claude, vision      (units.py: decimal    (verify.py: find the   (ranges, texture
         image +   + text layer;        commas, <, oxides,    value on its page,     sum, catalog;
         text      verbatim values,     lb/A, meq, ppm...)    bbox for the UI)       status per value)
         layer)    vocabulary codes)
```

The model only *reads*: it copies values verbatim and maps labels to a
controlled analyte vocabulary. All arithmetic, unit conversion and validation
is deterministic code.

## Run

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
cp .env.example .env        # then put your ANTHROPIC_API_KEY in .env
```

Extract one report (PDF, PNG or JPG):

```bash
uv run soilx extract reports/public/PennState-sample-tree-fruit.pdf -o outputs/pennstate.json
```

Options: `--model` (default `claude-haiku-5-5`), `--method vision+text|vision|text`,
`--effort low|medium|high`.

Run the evaluation (uses cached outputs in `outputs/`; `--force` re-calls the API,
`--rebuild` re-runs only the deterministic steps on cached model output, for free):

```bash
uv run python eval/run_eval.py
```

```bash
uv run python eval/run_eval.py --configs claude-sonnet-5-5:vision+text
```

The two orchard reports are not in this public repo (they contain the grower's
personal details). Put them in `reports/private/` as
`agri2000_italy_2022_A6.pdf` and `eurofins_2024_N4_A6.pdf` to re-run the
extraction on them; the cached outputs and ground truth are included.

## Repository layout

```
src/soilx/
  analytes.py   controlled vocabulary (~70 codes) + plausible ranges
  schema.py     LLM output schema and backend contract (Pydantic)
  ingest.py     PDF/photo -> page images + text layer + word boxes
  extract.py    the Claude call (structured output, prompt v1)
  units.py      value parsing and unit/oxide normalization
  verify.py     find each value on its page, return a bbox
  pipeline.py   end-to-end; flags and accepted/needs_review status
  cli.py        `soilx extract`
eval/
  ground_truth/ hand-labelled values for the 3 reports (130 values)
  run_eval.py   matching + metrics
  results/      metrics per config + summary.md
outputs/        model outputs per config (the JSON the backend would receive)
```
