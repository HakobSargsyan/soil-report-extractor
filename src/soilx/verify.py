"""Ground each extracted value in the document.

For PDFs with a text layer we look for the value token on the claimed page and
pick the occurrence closest to the label (same row first). That gives:
  * a check against hallucinated or mis-paged values (verified = False), and
  * a bounding box the UI can highlight ("where did this come from?").
For photos / scans there is no text layer: verified = None and the value is
always routed to review in this version (see DESIGN.md for the OCR plan).
"""

from __future__ import annotations

import re

from .ingest import Document, Word


def _norm(s: str) -> str:
    return re.sub(r"\s+", "", s).replace(",", ".").lower()


def _value_tokens(raw_value: str) -> list[str]:
    """'< 140' -> ['<140', '140']; '8,24' -> ['8.24']"""
    v = _norm(raw_value)
    out = [v]
    stripped = re.sub(r"^(<=|>=|<|>|≤|≥)", "", v)
    if stripped != v:
        out.append(stripped)
    return out


def _label_words(label: str) -> list[str]:
    return [w for w in re.findall(r"[A-Za-zÀ-ÿ]{3,}", label.lower())]


def locate(doc: Document, page: int, raw_value: str, raw_label: str) -> tuple[bool | None, list[float] | None]:
    if not doc.has_text_layer:
        return None, None
    if page < 1 or page > len(doc.pages):
        return False, None
    words = doc.pages[page - 1].words
    targets = _value_tokens(raw_value)

    # value may be split across words ("<", "140") -> also try joined neighbours
    candidates: list[tuple[Word, Word]] = []
    for i, w in enumerate(words):
        t = _norm(w.text)
        if t in targets:
            candidates.append((w, w))
        elif i + 1 < len(words) and _norm(w.text + words[i + 1].text) in targets:
            candidates.append((w, words[i + 1]))
    if not candidates:
        return False, None

    lw = _label_words(raw_label)
    label_hits = [w for w in words if any(k in w.text.lower() for k in lw)] if lw else []

    def score(c: tuple[Word, Word]) -> float:
        a, _ = c
        if not label_hits:
            return 0.0
        cy = (a.y0 + a.y1) / 2
        best = min(abs(cy - (lh.y0 + lh.y1) / 2) * 5 + max(0.0, lh.x0 - a.x0) for lh in label_hits)
        return best

    a, b = min(candidates, key=score)
    bbox = [round(min(a.x0, b.x0), 4), round(min(a.y0, b.y0), 4), round(max(a.x1, b.x1), 4), round(max(a.y1, b.y1), 4)]
    return True, bbox
