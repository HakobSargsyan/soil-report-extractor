"""Command line: soilx extract <file> [-o out.json]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

from .pipeline import DEFAULT_MODEL, process


def main(argv: list[str] | None = None) -> int:
    load_dotenv()
    ap = argparse.ArgumentParser(prog="soilx", description="Extract measurements from a soil lab report")
    sub = ap.add_subparsers(dest="cmd", required=True)
    ex = sub.add_parser("extract", help="extract one report (PDF / PNG / JPG)")
    ex.add_argument("file")
    ex.add_argument("-o", "--out", help="output JSON path (default: stdout)")
    ex.add_argument("--model", default=DEFAULT_MODEL)
    ex.add_argument("--method", default="vision+text", choices=["vision+text", "vision", "text"])
    ex.add_argument("--effort", default="medium", choices=["low", "medium", "high"])
    args = ap.parse_args(argv)

    result = process(args.file, model=args.model, method=args.method, effort=args.effort)
    js = result.model_dump_json(indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(js, encoding="utf-8")
        n = len(result.measurements)
        review = sum(m.status == "needs_review" for m in result.measurements)
        print(f"{args.file}: {n} measurements ({review} need review), "
              f"{len(result.lab_targets)} targets, {len(result.advice)} advice -> {args.out}", file=sys.stderr)
    else:
        print(js)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
