"""Controlled vocabulary of soil analytes.

The LLM maps every lab-specific label (any language) onto one of these codes.
Anything it cannot map goes to "other" and is routed to human review instead of
being silently dropped or forced into a wrong code.

Each entry: code -> (description shown to the model, plausible range in the
canonical unit or None). Ranges are deliberately wide: they catch decimal-comma
and unit mistakes (e.g. pH 82.4), not agronomic outliers.
"""

from __future__ import annotations

ELEMENTS = ["N", "P", "K", "Ca", "Mg", "Na", "S", "Fe", "Mn", "Zn", "Cu", "B",
            "Mo", "Co", "Se", "Si", "Al", "Cl"]

ANALYTES: dict[str, tuple[str, tuple[float, float] | None]] = {
    # --- general chemistry
    "ph": ("Soil pH (any extractant: water, CaCl2, KCl; put the extractant in `method`)", (2.0, 11.5)),
    "buffer_ph": ("Buffer pH (SMP, Mehlich, Sikora) used for lime requirement", (4.0, 8.5)),
    "ec": ("Electrical conductivity / salinity / soluble salts", None),
    "organic_matter": ("Soil organic matter (SOM, sostanza organica, Humus)", (0, 100)),
    "organic_carbon": ("Organic carbon (SOC, C-organic, carbonio organico)", (0, 60)),
    "inorganic_carbon": ("Inorganic carbon", (0, 15)),
    "carbonate_total": ("Total carbonates / total lime as CaCO3 (calcare totale)", (0, 100)),
    "carbonate_active": ("Active lime (calcare attivo)", (0, 100)),
    "cec": ("Cation exchange capacity (CEC, C.S.C., KAK)", None),
    "base_saturation": ("Total base saturation / CEC saturation", (0, 105)),
    "acidity": ("Exchangeable acidity (H+Al)", None),
    "c_n_ratio": ("C/N ratio", (0, 100)),
    "c_s_ratio": ("C/S ratio", (0, 500)),
    "mg_k_ratio": ("Mg/K ratio", (0, 100)),
    "ca_mg_ratio": ("Ca/Mg ratio", (0, 200)),
    "soc_som_ratio": ("Ratio of organic carbon to organic matter", (0, 1)),
    # --- nutrients: one code per element, the pool goes in `pool`
    **{el: (f"{el} content (pool in `pool`: total / available / exchangeable / stock)", None) for el in ELEMENTS},
    "nitrate_n": ("Nitrate-N", None),
    "ammonium_n": ("Ammonium-N", None),
    "mineral_n": ("Mineral N (NO3 + NH4)", None),
    # --- saturation of the CEC by a single cation
    "sat_K": ("K saturation of the CEC", (0, 100)),
    "sat_Ca": ("Ca saturation of the CEC", (0, 100)),
    "sat_Mg": ("Mg saturation of the CEC", (0, 100)),
    "sat_Na": ("Na saturation of the CEC (ESP)", (0, 100)),
    "sat_H": ("H saturation of the CEC", (0, 100)),
    "sat_Al": ("Al saturation of the CEC", (0, 100)),
    # --- supplying capacities (Eurofins-style)
    "n_supplying_capacity": ("N-supplying capacity", None),
    "s_supplying_capacity": ("S-supplying capacity", None),
    "p_supplying_capacity": ("P-supplying capacity (PBI-like)", None),
    # --- physical
    "sand": ("Sand fraction", (0, 100)),
    "silt": ("Silt fraction", (0, 100)),
    "clay": ("Clay fraction", (0, 100)),
    "fraction_lt16um": ("Particles < 16 µm", (0, 100)),
    "texture_class": ("Texture class name (text value)", None),
    "bulk_density": ("Bulk density", None),
    "moisture_retention": ("Plant-available water / moisture retention capacity", None),
    "field_capacity": ("Moisture at field capacity", (0, 100)),
    "irrigation_point": ("Moisture at irrigation point", (0, 100)),
    "wilting_point": ("Moisture at wilting point", (0, 100)),
    "soil_crumbling": ("Soil crumbling score", None),
    "soil_slaking": ("Soil slaking score", None),
    "wind_erosion_risk": ("Risk of wind erosion score", None),
    # --- biology
    "microbial_biomass": ("Microbial biomass", None),
    "microbial_activity": ("Microbial activity / respiration", None),
    "fungal_biomass": ("Fungal biomass", None),
    "bacterial_biomass": ("Bacterial biomass", None),
    "fungal_bacterial_ratio": ("Fungal/bacterial ratio", (0, 100)),
    # --- escape hatch
    "other": ("Measured value that fits none of the codes above (explain in `label_en`)", None),
}

POOLS = ["total", "available", "exchangeable", "stock", "not_applicable", "unknown"]


def catalog_for_prompt() -> str:
    return "\n".join(f"- {code}: {desc}" for code, (desc, _) in ANALYTES.items())


def plausible_range(code: str) -> tuple[float, float] | None:
    entry = ANALYTES.get(code)
    return entry[1] if entry else None
