"""Deterministic value parsing and unit normalization.

The model copies values and units verbatim; this module turns them into numbers.
Keeping this out of the LLM means: no invented conversions, testable code, and
the backend always has both the reported and the normalized value.

Normalized units:
  concentration     -> mg/kg (elemental, oxides converted)
  per-mille         -> g/kg
  exchangeable      -> cmol+/kg  (== meq/100 g)
  area-based        -> kg/ha     (elemental, oxides converted)
  conductivity      -> dS/m
  percent / ratios / scores / pH -> unchanged
Anything not recognised keeps value_normalized = None and gets a flag; we
never guess.
"""

from __future__ import annotations

import re

# oxide -> (element, mass factor oxide->element)
OXIDES = {
    "P2O5": ("P", 0.4364),
    "K2O": ("K", 0.8301),
    "MgO": ("Mg", 0.6030),
    "CaO": ("Ca", 0.7147),
    "Na2O": ("Na", 0.7419),
    "SO3": ("S", 0.4005),
    "SO4": ("S", 0.3338),
}

_QUAL_RE = re.compile(r"^\s*(<=|>=|≤|≥|<|>)\s*")
_NUM_RE = re.compile(r"[-+]?\d[\d.,\s]*")


def parse_value(raw: str) -> tuple[str | None, float | None]:
    """'8,24' -> (None, 8.24); '< 140' -> ('<', 140.0); 'NONE' -> (None, None)."""
    s = raw.strip()
    qual = None
    m = _QUAL_RE.match(s)
    if m:
        qual = {"≤": "<=", "≥": ">="}.get(m.group(1), m.group(1))
        s = s[m.end():]
    m = _NUM_RE.search(s)
    if not m:
        return qual, None
    num = m.group(0).strip().replace(" ", "")
    if "," in num and "." in num:
        # the last separator is the decimal one: 1.234,5 or 1,234.5
        if num.rfind(",") > num.rfind("."):
            num = num.replace(".", "").replace(",", ".")
        else:
            num = num.replace(",", "")
    elif "," in num:
        # a single comma followed by exactly 3 digits is ambiguous (1,234);
        # soil reports overwhelmingly use the comma as decimal separator,
        # so treat it as decimal and let range checks catch the rare miss.
        num = num.replace(",", ".")
    num = num.rstrip(".")
    try:
        return qual, float(num)
    except ValueError:
        return qual, None


def _clean(unit: str) -> str:
    u = unit.strip().replace("μ", "µ").replace(" ", "").replace(" ", "")
    return u


def _find_oxide(*texts: str) -> tuple[str, float] | None:
    for t in texts:
        for ox, (el, f) in OXIDES.items():
            if re.search(rf"{ox}(?![a-z0-9])", t.replace("₂", "2").replace("₅", "5").replace("₃", "3")):
                return ox, f
    return None


def normalize(value: float | None, unit_raw: str, label: str = "") -> tuple[float | None, str | None, list[str]]:
    """Return (value_normalized, unit_normalized, flags)."""
    flags: list[str] = []
    if value is None:
        return None, None, flags
    u = _clean(unit_raw)
    ul = u.lower()

    oxide = _find_oxide(u, label)
    factor_ox = 1.0
    if oxide:
        factor_ox = oxide[1]
    ox_flag = [f"converted_from_oxide:{oxide[0]}"] if oxide else []

    # strip element / oxide tokens: "kgN/ha" -> "kg/ha", "mgP2O5/100g" -> "mg/100g"
    core = re.sub(r"(P2O5|K2O|MgO|CaO|Na2O|SO3|SO4)", "", u)
    core = re.sub(r"(?<=[gl])(N|P|K|Ca|Mg|Na|S|Fe|Mn|Zn|Cu|B|Mo|Co|Se|Si|C|Al)(?=/)", "", core)
    cl = core.lower()

    if ul in ("", "-", "score", "ratio", "meq/meq"):
        return value, "", flags
    # "%", "% w/w", "% moisture", "% DM", "% vol" ... (a percent followed by a qualifier word)
    if cl == "%" or re.fullmatch(r"%[a-z/()]*", cl):
        return value, "%", flags
    if cl in ("ppm", "mg/kg", "mg/kgdm"):
        return round(value * factor_ox, 6), "mg/kg", flags + ox_flag
    if cl in ("µg/kg", "ug/kg", "ppb"):
        return round(value * 0.001 * factor_ox, 6), "mg/kg", flags + ox_flag
    if cl in ("g/kg",):
        return round(value * 1000 * factor_ox, 6), "mg/kg", flags + ox_flag
    if cl in ("mg/100g",):
        return round(value * 10 * factor_ox, 6), "mg/kg", flags + ox_flag
    if cl in ("‰", "permille", "g/kg‰"):
        return value, "g/kg", flags
    if cl in ("meq/100g", "cmol/kg", "cmol+/kg", "cmol(+)/kg", "cmolc/kg"):
        return value, "cmol+/kg", flags
    if cl in ("mmol+/kg", "mmol/kg", "mmolc/kg", "mmol(+)/kg"):
        return round(value * 0.1, 6), "cmol+/kg", flags
    if cl in ("ds/m", "ms/cm", "mmhos/cm", "mmho/cm"):
        return value, "dS/m", flags
    if cl in ("µs/cm", "us/cm"):
        return round(value / 1000, 6), "dS/m", flags
    if cl in ("kg/ha",):
        return round(value * factor_ox, 6), "kg/ha", flags + ox_flag + ["area_based"]
    if cl in ("g/ha",):
        return round(value * 0.001 * factor_ox, 6), "kg/ha", flags + ox_flag + ["area_based"]
    if cl in ("lb/a", "lbs/a", "lb/acre", "lbs/acre"):
        return round(value * 1.12085 * factor_ox, 6), "kg/ha", flags + ox_flag + ["area_based"]
    if cl in ("mm", "kg/m3", "kg/m³", "g/cm3", "g/cm³"):
        return value, core.replace("³", "3"), flags

    flags.append("unit_not_normalized")
    return None, None, flags
