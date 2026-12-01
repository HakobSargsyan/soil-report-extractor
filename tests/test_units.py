import pytest

from soilx.units import normalize, parse_value


@pytest.mark.parametrize("raw,expected", [
    ("8,24", (None, 8.24)),
    ("< 140", ("<", 140.0)),
    ("<1", ("<", 1.0)),
    ("< 0,1", ("<", 0.1)),
    ("1.234,5", (None, 1234.5)),
    ("1,234.5", (None, 1234.5)),
    ("NONE", (None, None)),
    ("≥ 6,4", (">=", 6.4)),
])
def test_parse_value(raw, expected):
    assert parse_value(raw) == expected


def approx(t):
    v, u, _ = t
    return (round(v, 3) if v is not None else None, u)


@pytest.mark.parametrize("value,unit,label,expected", [
    (12, "ppm", "", (12, "mg/kg")),
    (4570, "µg Fe/kg", "", (4.57, "mg/kg")),
    (0.9, "‰", "Azoto Totale", (0.9, "g/kg")),
    (11, "meq /100 g", "", (11, "cmol+/kg")),
    (263, "mmol+/kg", "", (26.3, "cmol+/kg")),
    (40, "mg P2O5/100 g", "", (174.56, "mg/kg")),        # oxide in unit
    (160, "lb/A", "Phosphate (P2O5)", (78.262, "kg/ha")),  # oxide in label
    (6580, "g Fe/ha", "", (6.58, "kg/ha")),
    (37.1, "% moisture", "", (37.1, "%")),
    (0.32, "dS/m", "", (0.32, "dS/m")),
    (6.8, "", "pH", (6.8, "")),
    (1.9, "mmol Ca/l", "", (None, None)),                # never guess
])
def test_normalize(value, unit, label, expected):
    assert approx(normalize(value, unit, label)) == expected


def test_oxide_flag_only_when_converted():
    _, _, flags = normalize(2.6, "%", "Organic matter (P2O5 test)")
    assert not any(f.startswith("converted_from_oxide") for f in flags)
