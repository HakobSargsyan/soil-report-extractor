"""Evaluate extraction configs against hand-labelled ground truth.

usage:
  uv run python eval/run_eval.py                       # default config matrix
  uv run python eval/run_eval.py --configs claude-sonnet-5-5:vision+text
  uv run python eval/run_eval.py --force               # ignore cached outputs

Outputs are cached in outputs/<model>__<method>/<report>.json so metrics can be
recomputed without paying for new API calls.

Matching: each ground-truth value is matched one-to-one to a predicted
measurement on the same page with the same parsed value and qualifier
(preferring the same analyte). A match counts as "value found"; field
accuracy (analyte, pool, normalized unit+value) is scored on matched pairs.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from soilx import ingest  # noqa: E402
from soilx.pipeline import build, process  # noqa: E402
from soilx.schema import (LLMAdvice, LLMExtraction, LLMMeasurement, LLMTarget,  # noqa: E402
                          ReportExtraction)
from soilx.units import normalize, parse_value  # noqa: E402

GT_DIR = ROOT / "eval" / "ground_truth"
OUT_DIR = ROOT / "outputs"
RES_DIR = ROOT / "eval" / "results"

# Haiku 5.5 only: cheapest current model; Sonnet/Opus comparison is in DESIGN.md as next step.
DEFAULT_CONFIGS = [
    "claude-haiku-5-5:vision+text",
    "claude-haiku-5-5:vision",
    "claude-haiku-5-5:text",
]


def close(a: float | None, b: float | None) -> bool:
    if a is None or b is None:
        return a is b
    return math.isclose(a, b, rel_tol=1e-6, abs_tol=1e-9)


def load_gt(path: Path) -> dict:
    gt = json.loads(path.read_text())
    rows = []
    for page, label, analyte, pool, value, unit in gt["measurements"]:
        q, v = parse_value(value)
        vn, un, _ = normalize(v, unit, label)
        rows.append(dict(page=page, label=label, analyte=analyte, pool=pool, raw=value, unit=unit,
                         qual=q, value=v, value_n=vn, unit_n=un))
    gt["rows"] = rows
    return gt


def score(gt: dict, pred: ReportExtraction) -> dict:
    preds = pred.measurements
    used: set[int] = set()
    pairs = []
    misses = []
    for g in gt["rows"]:
        cands = [i for i, p in enumerate(preds) if i not in used and p.provenance.page == g["page"]
                 and p.qualifier == g["qual"] and close(p.value, g["value"])]
        if not cands:
            misses.append(g)
            continue
        cands.sort(key=lambda i: (preds[i].analyte != g["analyte"], preds[i].pool != g["pool"]))
        used.add(cands[0])
        pairs.append((g, preds[cands[0]]))

    n_gt, n_pred, n_match = len(gt["rows"]), len(preds), len(pairs)
    analyte_ok = sum(p.analyte == g["analyte"] for g, p in pairs)
    pool_ok = sum(p.pool == g["pool"] for g, p in pairs)
    unit_ok = sum(p.unit_normalized == g["unit_n"] and close(p.value_normalized, g["value_n"]) for g, p in pairs)
    fully = [(g, p) for g, p in pairs if p.analyte == g["analyte"] and p.unit_normalized == g["unit_n"]
             and close(p.value_normalized, g["value_n"])]
    fully_ids = {p.id for _, p in fully}
    accepted = [p for p in preds if p.status == "accepted"]
    false_pos = [p for i, p in enumerate(preds) if i not in used]

    def ratio(a, b):
        return round(a / b, 4) if b else None

    return {
        "n_gt": n_gt, "n_pred": n_pred, "n_matched": n_match,
        "recall": ratio(n_match, n_gt),
        "precision": ratio(n_match, n_pred),
        "analyte_acc": ratio(analyte_ok, n_match),
        "pool_acc": ratio(pool_ok, n_match),
        "unit_value_acc": ratio(unit_ok, n_match),
        "fully_correct_recall": ratio(len(fully), n_gt),
        "auto_accept_rate": ratio(len(accepted), n_pred),
        "auto_accept_precision": ratio(sum(p.id in fully_ids for p in accepted), len(accepted)),
        "provenance_verified": ratio(sum(bool(p.provenance.verified) for p in preds), n_pred),
        "n_lab_targets": len(pred.lab_targets),
        "n_advice": len(pred.advice),
        "misses": [f"p{g['page']} {g['label']} = {g['raw']} {g['unit']}" for g in misses],
        "false_positives": [f"p{p.provenance.page} {p.label} = {p.value_raw} {p.unit_raw} [{p.analyte}]" for p in false_pos],
        "field_errors": [f"p{g['page']} {g['label']}: want {g['analyte']}/{g['pool']}/{g['unit_n']}, got "
                         f"{p.analyte}/{p.pool}/{p.unit_normalized}" for g, p in pairs
                         if (p.analyte, p.pool, p.unit_normalized) != (g["analyte"], g["pool"], g["unit_n"])],
        "input_tokens": pred.run.input_tokens, "output_tokens": pred.run.output_tokens, "seconds": pred.run.seconds,
    }


def rebuild(report_path: Path, pred: ReportExtraction) -> ReportExtraction:
    """Reconstruct the model's verbatim output from a saved result and rebuild it with current code."""
    llm = LLMExtraction(
        meta=pred.meta,
        measurements=[LLMMeasurement(page=m.provenance.page, raw_label=m.label, label_en=m.label_en,
                                     raw_value=m.value_raw, raw_unit=m.unit_raw, analyte=m.analyte,
                                     pool=m.pool, method=m.method or "", is_derived=m.is_derived)
                      for m in pred.measurements],
        lab_targets=[LLMTarget(page=t.page, raw_label=t.label, analyte=t.analyte,
                               target_text=t.target_text, rating=t.rating) for t in pred.lab_targets],
        advice=[LLMAdvice(**a.model_dump()) for a in pred.advice],
    )
    return build(ingest.load(report_path), llm, pred.run.model_dump())


def micro(per_report: dict[str, dict]) -> dict:
    tot = lambda k: sum(r[k] for r in per_report.values())  # noqa: E731
    gt, pr, mt = tot("n_gt"), tot("n_pred"), tot("n_matched")
    w = lambda k: round(sum((r[k] or 0) * r["n_matched"] for r in per_report.values()) / mt, 4) if mt else None  # noqa: E731
    acc_n = sum(r["auto_accept_rate"] * r["n_pred"] for r in per_report.values() if r["auto_accept_rate"] is not None)
    acc_ok = sum((r["auto_accept_precision"] or 0) * r["auto_accept_rate"] * r["n_pred"]
                 for r in per_report.values() if r["auto_accept_rate"] is not None)
    return {
        "recall": round(mt / gt, 4), "precision": round(mt / pr, 4) if pr else None,
        "analyte_acc": w("analyte_acc"), "pool_acc": w("pool_acc"), "unit_value_acc": w("unit_value_acc"),
        "fully_correct_recall": round(sum((r["fully_correct_recall"] or 0) * r["n_gt"] for r in per_report.values()) / gt, 4),
        "auto_accept_precision": round(acc_ok / acc_n, 4) if acc_n else None,
        "auto_accept_rate": round(acc_n / pr, 4) if pr else None,
        "input_tokens": tot("input_tokens"), "output_tokens": tot("output_tokens"), "seconds": round(tot("seconds"), 1),
    }


def main() -> int:
    load_dotenv(ROOT / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("--configs", nargs="*", default=DEFAULT_CONFIGS, help="model:method")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--rebuild", action="store_true",
                    help="re-run the deterministic steps (units, checks) on cached model output; no API calls")
    ap.add_argument("--only", nargs="*", help="ground-truth file stems to run")
    args = ap.parse_args()

    RES_DIR.mkdir(parents=True, exist_ok=True)
    gts = {p.stem: load_gt(p) for p in sorted(GT_DIR.glob("*.json")) if not args.only or p.stem in args.only}
    summary = {}
    for cfg in args.configs:
        model, method = cfg.split(":")
        cdir = OUT_DIR / f"{model}__{method.replace('+', '_')}"
        cdir.mkdir(parents=True, exist_ok=True)
        per = {}
        for stem, gt in gts.items():
            out = cdir / f"{stem}.json"
            if out.exists() and not args.force:
                pred = ReportExtraction.model_validate_json(out.read_text())
                if args.rebuild:
                    pred = rebuild(ROOT / gt["report"], pred)
                    out.write_text(pred.model_dump_json(indent=2))
            else:
                print(f"[{cfg}] extracting {stem} ...", file=sys.stderr)
                pred = process(ROOT / gt["report"], model=model, method=method)
                out.write_text(pred.model_dump_json(indent=2))
            per[stem] = score(gt, pred)
            r = per[stem]
            print(f"[{cfg}] {stem}: recall {r['recall']} precision {r['precision']} "
                  f"fully-correct {r['fully_correct_recall']}", file=sys.stderr)
        summary[cfg] = {"micro": micro(per), "per_report": per}
        (RES_DIR / f"{cdir.name}.json").write_text(json.dumps(summary[cfg], indent=2, ensure_ascii=False))

    lines = ["| config | recall | precision | analyte acc | pool acc | unit+value acc | fully correct | auto-accept rate | auto-accept precision | in tok | out tok | sec |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for cfg, s in summary.items():
        m = s["micro"]
        lines.append(f"| {cfg} | {m['recall']} | {m['precision']} | {m['analyte_acc']} | {m['pool_acc']} | "
                     f"{m['unit_value_acc']} | {m['fully_correct_recall']} | {m['auto_accept_rate']} | "
                     f"{m['auto_accept_precision']} | {m['input_tokens']} | {m['output_tokens']} | {m['seconds']} |")
    table = "\n".join(lines)
    (RES_DIR / "summary.md").write_text(table + "\n")
    print(table)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
