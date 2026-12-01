# AI tools and workflow

## Tools

| Tool | Used for |
|---|---|
| **Claude Code** (desktop app, Claude Opus 5.5) | Pair-programming agent: read the task and reports, proposed the plan, wrote the code, ran tests and the eval, drafted the docs |
| **Claude Haiku 5.5** (Anthropic API) | The extraction model inside the feature (chosen to keep API cost low; about $0.01 per report) |
| Firecrawl search (through Claude Code) | Finding the Penn State sample report |
| poppler `pdftotext` / `pdftoppm` | Inspecting the reports' text layer and page images during research |

## Workflow

1. **Analyse the task together.** Claude Code read the task PDF and dumped both
   orchard reports as text *and* images. Comparing them exposed the Italian
   report's misaligned text layer (Cu/B one line off), which led to the
   "image + text layer" design and the provenance check.
2. **Plan and decide.** I made the product decisions (deadline, LLM provider, Haiku
   for budget, repo name, keeping grower reports private); the agent proposed
   options with a recommendation.
3. **Ground truth first.** The agent transcribed the values of all three reports
   into `eval/ground_truth/` from the text layer and page images, with notes on
   every ambiguous case. Every value was cross-checked automatically: it must
   appear on its page in the PDF (129/129 found). The ground truth was written
   *before* any model run.
4. **Build with checks at each step.** Units were smoke-tested on real strings
   from the reports; the whole pipeline was then run offline by feeding the ground
   truth in as if it were model output (129/129 values located on the page), and
   the scorer was checked against itself (all metrics = 1.0), all before spending
   money on API calls.
5. **Cheap first run, then the full matrix.** One report first (to catch API/schema
   errors for about $0.003), then 3 methods × 3 reports, with outputs cached so
   re-scoring is free.
6. **Error analysis by hand.** Every miss, false positive and field error is
   listed in `eval/results/*.json` and was read and classified. One ground-truth
   inconsistency found this way was fixed *and documented in the file*, rather
   than silently changed to match the model.

## What worked / what to watch

- Asking the agent to look at page **images**, not only extracted text, caught a
  real data-quality trap early.
- Testing the deterministic layers offline before any LLM call kept iterations fast and cheap.
- Risk: the same AI family that writes the code also transcribed the
  ground truth, so errors can be correlated. Mitigation: human review of the
  ground truth, and in production double annotation (DESIGN.md §4).
- Risk: tuning the prompt while looking at the dev set. The prompt was left at v1
  after the first run; changes were made only to deterministic code bugs.
