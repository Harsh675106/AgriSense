"""Build backend/data/punjab_crop_growth_calendar.csv from the PAU research extracts.

Inputs (backend/data/sources/research/, every value read from the PAU PDFs with page numbers):
    pau_rabi_variety_calendar.csv    PAU Package of Practices, Rabi 2025-26 (+ Vegetables 2021 for potato)
    pau_kharif_variety_calendar.csv  PAU Package of Practices, Kharif 2026
    fao56_crop_tables.csv            FAO-56 Table 11 stage lengths

One record per published variety sowing window x growth stage.
  * Sowing window, sowing method, maturity days, region scope, temperature text: as published by PAU.
  * Growth-stage day ranges are DERIVED: PAU does not print a stage calendar per variety. For crops with a
    stage table in the app (app/services/crop/crop_calendar.py: wheat, paddy, cotton, maize, sugarcane,
    mustard group, potato) the table is scaled to the variety's published maturity days; for other crops
    the FAO-56 Table 11 stage proportions (initial / development / mid-season / late) are scaled. The
    `stage_basis` column says which, and confidence is Medium or Low accordingly.
  * Harvest window = sowing window + published maturity days (derived), unless PAU gives none.
  * PAU recommendations are state-wide (or for a named region), so records are NOT repeated per district:
    district = "All Punjab districts", district_code = PB-ALL, and `geographic_scope` keeps PAU's wording.

Run from backend/:  python scripts/punjab_datasets/build_crop_growth_calendar.py
"""
from __future__ import annotations

import pathlib
import re
import sys
from datetime import date, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from app.services.crop.crop_calendar import CROPS  # noqa: E402
from data_processing import datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, clean_number, clean_text, read_csv, write_csv  # noqa: E402

RESEARCH = datasets_dir() / "sources" / "research"
COLUMNS = [
    "record_id", "state", "district", "district_code", "crop_name", "crop_scientific_name", "crop_variety", "season",
    "sowing_start_date", "sowing_end_date", "sowing_method", "emergence_min_days", "emergence_max_days",
    "vegetative_start_days", "vegetative_end_days", "flowering_start_days", "flowering_end_days",
    "grain_filling_start_days", "grain_filling_end_days", "maturity_min_days", "maturity_max_days",
    "expected_harvest_start", "expected_harvest_end", "growth_stage_name", "growth_stage_start_das", "growth_stage_end_das",
    "temperature_requirement_c", "rainfall_requirement_mm", "source_name", "source_url", "reference_year", "data_type",
    "confidence_level", "last_updated",
    "crop_group", "variety_category", "season_as_published", "sowing_window_label", "days_reference", "geographic_scope", "stage_basis",
    "source_page", "evidence_quote", "notes",
]

# research crop name -> (canonical crop, scientific name, app stage-table crop or None, FAO-56 Table 11 row or None)
CROP_MAP = {
    "Wheat": ("Wheat", "Triticum aestivum (durum: T. durum)", "Wheat", None),
    "Barley": ("Barley", "Hordeum vulgare", None, "Barley/Oats/Wheat"),
    "Spring maize": ("Maize", "Zea mays", "Maize", None),
    "Gram (chickpea)": ("Gram (chickpea)", "Cicer arietinum", None, "Chick pea"),
    "Lentil (masar)": ("Lentil", "Lens culinaris", None, "Lentil"),
    "Field pea": ("Field pea", "Pisum sativum", None, "Peas"),
    "Toria": ("Toria", "Brassica rapa var. toria", "Mustard", None),
    "Raya (Indian mustard)": ("Raya (Indian mustard)", "Brassica juncea", "Mustard", None),
    "Gobhi sarson": ("Gobhi sarson", "Brassica napus", "Mustard", None),
    "African sarson": ("African sarson", "Brassica carinata", "Mustard", None),
    "Taramira": ("Taramira", "Eruca sativa", "Mustard", None),
    "Sunflower (spring)": ("Sunflower", "Helianthus annuus", None, "Sunflower"),
    "Sugarcane (autumn planted)": ("Sugarcane", "Saccharum officinarum (hybrids)", "Sugarcane", None),
    "Sugarcane": ("Sugarcane", "Saccharum officinarum (hybrids)", "Sugarcane", None),
    "Potato": ("Potato", "Solanum tuberosum", "Potato", None),
    "Berseem (fodder)": ("Berseem (fodder)", "Trifolium alexandrinum", None, None),
    "Oats (fodder)": ("Oats (fodder)", "Avena sativa", None, None),
    "Rice (paddy, non-basmati)": ("Paddy", "Oryza sativa", "Paddy", None),
    "Basmati rice": ("Basmati rice", "Oryza sativa", "Paddy", None),
    "Maize (grain)": ("Maize", "Zea mays", "Maize", None),
    "Maize (baby corn)": ("Maize (baby corn)", "Zea mays", None, None),
    "Maize (fodder)": ("Maize (fodder)", "Zea mays", None, None),
    "Bajra (pearl millet, grain)": ("Bajra", "Pennisetum glaucum", None, "Millet"),
    "Bajra (pearl millet, fodder)": ("Bajra (fodder)", "Pennisetum glaucum", None, None),
    "Sorghum (jowar, fodder)": ("Sorghum (fodder)", "Sorghum bicolor", None, None),
    "Cotton (American)": ("Cotton", "Gossypium hirsutum", "Cotton", None),
    "Cotton (desi)": ("Cotton (desi)", "Gossypium arboreum", "Cotton", None),
    "Moong (kharif)": ("Moong", "Vigna radiata", None, "Beans (dry)"),
    "Summer moong": ("Moong (summer)", "Vigna radiata", None, "Beans (dry)"),
    "Mash (urd)": ("Mash (urd)", "Vigna mungo", None, "Beans (dry)"),
    "Summer mash": ("Mash (summer)", "Vigna mungo", None, "Beans (dry)"),
    "Arhar (pigeonpea)": ("Arhar (pigeonpea)", "Cajanus cajan", None, "Beans (dry)"),
    "Soybean": ("Soybean", "Glycine max", None, "Soybeans"),
    "Groundnut": ("Groundnut", "Arachis hypogaea", None, "Groundnut"),
    "Sesame (til)": ("Sesame", "Sesamum indicum", None, "Sesame"),
    "Guara (guar, grain)": ("Guar", "Cyamopsis tetragonoloba", None, "Beans (dry)"),
    "Guara (guar, fodder)": ("Guar (fodder)", "Cyamopsis tetragonoloba", None, None),
}

# app stage name -> phase (emergence / vegetative / flowering / grain_filling / maturity / harvest)
PHASES = {
    "Sowing to emergence": "emergence", "Planting to emergence": "emergence", "Germination": "emergence",
    "Transplanted, establishing": "emergence",
    "Seedling": "vegetative", "Crown root initiation (CRI)": "vegetative", "Tillering": "vegetative",
    "Jointing / stem elongation": "vegetative", "Booting": "vegetative", "Early vegetative": "vegetative",
    "Late vegetative (knee-high)": "vegetative", "Vegetative growth": "vegetative", "Squaring": "vegetative",
    "Panicle initiation": "vegetative", "Seedling / rosette": "vegetative", "Vegetative branching": "vegetative",
    "Grand growth": "vegetative",
    "Heading (ear emergence)": "flowering", "Flowering": "flowering", "Heading / flowering": "flowering",
    "Tasseling": "flowering", "Silking": "flowering", "Tuber initiation": "flowering",
    "Milk stage": "grain_filling", "Dough stage": "grain_filling", "Grain filling": "grain_filling",
    "Boll development": "grain_filling", "Pod (siliqua) formation": "grain_filling", "Tuber bulking": "grain_filling",
    "Physiological maturity": "maturity", "Maturity": "maturity", "Boll opening": "maturity",
    "Pod filling / maturity": "maturity", "Maturity (haulm drying)": "maturity", "Maturity / ripening": "maturity",
    "Ready for harvest": "harvest", "Picking": "harvest",
}
FAO_STAGES = [("Initial stage (germination and establishment)", "emergence"),
              ("Crop development stage (vegetative growth)", "vegetative"),
              ("Mid-season stage (flowering and yield formation)", "flowering"),
              ("Late-season stage (maturation and senescence)", "maturity")]


def _fao_rows():
    out = {}
    for r in read_csv(RESEARCH / "fao56_crop_tables.csv"):
        if str(r["table"]).strip() != "11":
            continue
        out.setdefault(r["crop_fao_name"].strip(), []).append(r)
    return out


def _first_num(text):
    m = re.search(r"\d+", text or "")
    return float(m.group()) if m else None


def _fao_lengths(fao, name):
    """Stage lengths of the FAO-56 Table 11 row for `name`, preferring India / Pakistan / arid rows."""
    candidates = [rows for key, rows in fao.items() if key.lower().startswith(name.lower())]
    if not candidates:
        return None, None
    rows = candidates[0]
    rows = sorted(rows, key=lambda r: 0 if re.search(r"India|Pakistan|Asia", r["region"] or "") else 1 if re.search(r"[Aa]rid", r["region"] or "") else 2)
    r = rows[0]
    lengths = [_first_num(r[k]) for k in ("l_ini", "l_dev", "l_mid", "l_late")]
    if None in lengths:
        return None, None
    return lengths, f"FAO-56 Table 11 '{r['crop_fao_name']}' ({r['region']}, planting {r['planting_date']}): {'/'.join(str(int(x)) for x in lengths)} days"


# PAU's wording for sugarcane, summer pulses and fodder sowing seasons -> one season value; the wording is kept
# in season_as_published.
SEASON_NORMALISED = {
    "Spring planting": "Spring", "Autumn planting": "Autumn", "Summer (spring-sown)": "Summer",
    "Summer to Kharif": "Summer", "Spring to Kharif": "Spring",
    "Spring to Kharif (April to first week of August)": "Spring",
}


def _mmdd_plus(mmdd, days, season):
    if not mmdd or days is None:
        return None
    m, d = (int(x) for x in mmdd.split("-"))
    year = 2025 if (season == "Rabi" and m >= 7) else 2026 if season == "Rabi" else 2026
    return (date(year, m, d) + timedelta(days=int(round(days)))).strftime("%m-%d")


def main() -> None:
    fao = _fao_rows()
    out = []
    n = 0
    skipped = []
    for fname, src_key in (("pau_rabi_variety_calendar.csv", "Rabi"), ("pau_kharif_variety_calendar.csv", "Kharif")):
        for r in read_csv(RESEARCH / fname):
            crop_raw = r["crop_name"].strip()
            if crop_raw not in CROP_MAP:
                skipped.append(crop_raw)
                continue
            crop, sci, template, fao_name = CROP_MAP[crop_raw]
            mmin, mmax = clean_number(r["maturity_days_min"]), clean_number(r["maturity_days_max"])
            season_published = clean_text(r["season"]) or src_key
            season = SEASON_NORMALISED.get(season_published, season_published)
            label = (r["sowing_window_label"] or "").lower()
            base = {
                "state": "Punjab", "district": "All Punjab districts", "district_code": "PB-ALL",
                "crop_name": crop, "crop_scientific_name": clean_text(r["crop_scientific_name"]) or sci,
                "crop_variety": clean_text(r["crop_variety"]), "season": season,
                "season_as_published": season_published,
                "sowing_start_date": clean_text(r["sowing_start_mmdd"]), "sowing_end_date": clean_text(r["sowing_end_mmdd"]),
                "sowing_method": clean_text(r["sowing_method"]),
                "maturity_min_days": mmin, "maturity_max_days": mmax,
                "temperature_requirement_c": clean_text(r["temperature_text"]),
                "rainfall_requirement_mm": clean_text(r["rainfall_text"]),
                "source_name": clean_text(r["source_name"]), "source_url": clean_text(r["source_url"]),
                "reference_year": clean_text(r["reference_year"]), "last_updated": TODAY,
                "crop_group": crop_raw, "variety_category": clean_text(r["variety_category"]),
                "sowing_window_label": clean_text(r["sowing_window_label"]),
                "days_reference": clean_text(r["maturity_days_reference"]),
                "geographic_scope": clean_text(r["region_scope"]) or "Punjab (state-wide recommendation)",
                "source_page": clean_text(r["source_page"]), "evidence_quote": clean_text(r["evidence_quote"]),
                "notes": clean_text(r["notes"]),
            }
            if mmin is not None and "nursery" not in label:
                base["expected_harvest_start"] = _mmdd_plus(base["sowing_start_date"], mmin, season)
                base["expected_harvest_end"] = _mmdd_plus(base["sowing_end_date"], mmax, season)

            # ---- stages
            stages = []   # (name, phase, start, end)
            stage_basis = None
            maturity = (mmin + mmax) / 2 if mmin is not None and mmax is not None else None
            if "nursery" in label:
                stages = [("Nursery sowing (seedlings raised for transplanting)", None, None, None)]
                stage_basis = "Published nursery sowing window only; stage days not applicable"
            elif template and maturity is not None:
                p = CROPS[template]
                scale = maturity / p["duration_days"]
                st = p["stages"]
                for i, (start, name) in enumerate(st):
                    end = st[i + 1][0] - 1 if i + 1 < len(st) else p["duration_days"]
                    stages.append((name, PHASES.get(name), round(start * scale), round(end * scale) if i + 1 < len(st) else round(maturity)))
                stage_basis = (f"Derived: AgriSense {template} stage table (PAU-based typical schedule, {p['duration_days']} days) "
                               f"scaled to this variety's published {maturity:g} days")
            elif template and maturity is None and template == "Sugarcane":
                p = CROPS[template]
                st = p["stages"]
                for i, (start, name) in enumerate(st):
                    end = st[i + 1][0] - 1 if i + 1 < len(st) else p["duration_days"]
                    stages.append((name, PHASES.get(name), start, end))
                stage_basis = "Derived: AgriSense sugarcane stage table (typical 360-day crop); PAU prints maturity group and crushing months, not days"
            elif fao_name and maturity is not None:
                lengths, desc = _fao_lengths(fao, fao_name)
                if lengths:
                    scale = maturity / sum(lengths)
                    t = 0.0
                    for (name, phase), length in zip(FAO_STAGES, lengths):
                        s0, t = t, t + length * scale
                        stages.append((name, phase, round(s0), round(t) if name.startswith("Late") else round(t) - 1))
                    stage_basis = f"Derived: {desc}, scaled to this variety's published {maturity:g} days"
            if not stages:
                stages = [("Whole season (stage days not published)", None, None, None)]
                stage_basis = "Only published sowing window / duration; no stage table applied" + (" (fodder crop harvested by cuts)" if "fodder" in crop_raw.lower() else "")

            phase_span = {}
            for name, phase, s0, s1 in stages:
                if phase and s0 is not None:
                    a, b = phase_span.get(phase, (s0, s1))
                    phase_span[phase] = (min(a, s0), max(b, s1))
            crop_level = {}
            if "emergence" in phase_span and template:
                crop_level["emergence_min_days"] = crop_level["emergence_max_days"] = phase_span["emergence"][1] + 1
            for phase, (c0, c1) in (("vegetative", ("vegetative_start_days", "vegetative_end_days")),
                                    ("flowering", ("flowering_start_days", "flowering_end_days")),
                                    ("grain_filling", ("grain_filling_start_days", "grain_filling_end_days"))):
                if phase in phase_span:
                    crop_level[c0], crop_level[c1] = phase_span[phase]

            for name, phase, s0, s1 in stages:
                n += 1
                derived = s0 is not None
                out.append({
                    **base, **crop_level, "record_id": f"CAL-{n:05d}",
                    "growth_stage_name": name, "growth_stage_start_das": s0, "growth_stage_end_das": s1,
                    "data_type": "official_recommendation; stage days calculated" if derived else "official_recommendation",
                    "confidence_level": ("Medium" if template else "Low") if derived else "High",
                    "stage_basis": stage_basis,
                })
    target = datasets_dir() / "punjab_crop_growth_calendar.csv"
    print(f"{target.name}: {write_csv(target, COLUMNS, out)} rows; unmapped crop names: {sorted(set(skipped)) or 'none'}")


if __name__ == "__main__":
    main()
