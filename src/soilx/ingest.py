"""Turn an uploaded file (PDF or photo) into pages: image + optional text layer."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber
import pypdfium2 as pdfium
from PIL import Image, ImageOps

MAX_SIDE = 2000  # px; enough to read 7-pt table text, well under API limits
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


@dataclass
class Word:
    text: str
    x0: float  # fractions of page width / height
    y0: float
    x1: float
    y1: float


@dataclass
class Page:
    number: int
    png: bytes
    text: str = ""
    words: list[Word] = field(default_factory=list)


@dataclass
class Document:
    file_name: str
    sha256: str
    media_type: str
    pages: list[Page]

    @property
    def has_text_layer(self) -> bool:
        return sum(len(p.text.strip()) for p in self.pages) > 50


def _to_png(img: Image.Image) -> bytes:
    img = ImageOps.exif_transpose(img).convert("RGB")
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def _compact(text: str) -> str:
    lines = [re.sub(r" {3,}", "   ", ln.rstrip()) for ln in text.splitlines()]
    return "\n".join(ln for ln in lines if ln.strip())


def load(path: str | Path) -> Document:
    path = Path(path)
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    suffix = path.suffix.lower()

    if suffix in IMAGE_TYPES:
        img = Image.open(io.BytesIO(data))
        return Document(path.name, sha, IMAGE_TYPES[suffix], [Page(1, _to_png(img))])

    if suffix != ".pdf":
        raise ValueError(f"Unsupported file type: {suffix}")

    pages: list[Page] = []
    pdf_r = pdfium.PdfDocument(data)
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for i, (pl_page, pm_page) in enumerate(zip(pdf.pages, pdf_r), start=1):
            w, h = pl_page.width, pl_page.height
            scale = MAX_SIDE / max(w, h)
            png = _to_png(pm_page.render(scale=scale).to_pil())
            text = _compact(pl_page.extract_text(layout=True) or "")
            words = [
                Word(wd["text"], wd["x0"] / w, wd["top"] / h, wd["x1"] / w, wd["bottom"] / h)
                for wd in pl_page.extract_words(keep_blank_chars=False, use_text_flow=False)
            ]
            pages.append(Page(i, png, text, words))
    return Document(path.name, sha, "application/pdf", pages)
