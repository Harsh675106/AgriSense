"""Build the tidy Punjab district crop-area CSV and the derived crop-share priors.

Inputs (raw snapshots, written by fetch_des_apy.py and fetch_upag_apy.py):
    data/sources/punjab_apy/des/crop_*.html   DES APY report, 2013-14 .. 2022-23
    data/sources/punjab_apy/upag/upag_*.json  UPAg district APY, 2022-23 .. 2024-25

Outputs:
    data/punjab_crop_area_2014_2025.csv  tidy table (one row per year/season/district/crop)
    data/punjab_crop_priors.json         P(crop | district, season) + 10-year trends

Source precedence: DES portal for 2014-15 .. 2022-23, UPAg for 2023-24 and 2024-25.
(Both are DA&FW/DES Final Estimates; for 2022-23, where both exist, they agree except for a
few small revisions, e.g. Jalandhar maize 4,300 ha in DES vs 4,500 ha in UPAg.)

Run from backend/:
    python scripts/punjab_crop_stats/build_punjab_crop_dataset.py
"""
from __future__ import annotations

import csv
import html as htmllib
import json
import pathlib
import re
from collections import defaultdict
from statistics import mean

BACKEND = pathlib.Path(__file__).resolve().parents[2]
RAW = BACKEND / "data" / "sources" / "punjab_apy"
CSV_OUT = BACKEND / "data" / "punjab_crop_area_2014_2025.csv"
PRIORS_OUT = BACKEND / "data" / "punjab_crop_priors.json"

FIRST_YEAR = 2014           # 2014-15
DES_LAST_YEAR = 2022        # 2022-23 (latest district year on data.desagri.gov.in)
UPAG_YEARS = (2023, 2024)   # 2023-24, 2024-25
PRIOR_YEARS = list(range(2015, 2025))   # latest 10 years: 2015-16 .. 2024-25
RECENT_YEARS = [2022, 2023, 2024]       # used for the prior actually applied

DES_SOURCE = "DES APY (Ministry of Agriculture & FW), https://data.desagri.gov.in/website/crops-apy-report-web"
UPAG_SOURCE = "UPAg Complete APY Dataset (District Level), DA&FW, https://www.upag.gov.in/dash-reports/desdistrictwisecompletedatasetreport"

COTTON_BALE_KG = 170.0

DISTRICT_NAMES = {
    # DES spelling / UPAg spelling -> canonical
    "amritsar": "Amritsar", "barnala": "Barnala", "bathinda": "Bathinda", "faridkot": "Faridkot",
    "fatehgarh sahib": "Fatehgarh Sahib", "fazilka": "Fazilka", "firozepur": "Ferozepur",
    "ferozepur": "Ferozepur", "gurdaspur": "Gurdaspur", "hoshiarpur": "Hoshiarpur",
    "jalandhar": "Jalandhar", "kapurthala": "Kapurthala", "ludhiana": "Ludhiana",
    "malerkotla": "Malerkotla", "mansa": "Mansa", "moga": "Moga", "muktsar": "Sri Muktsar Sahib",
    "sri muktsar sahib": "Sri Muktsar Sahib", "nawanshahr": "Shahid Bhagat Singh Nagar",
    "shahid bhagat singh nagar": "Shahid Bhagat Singh Nagar", "pathankot": "Pathankot",
    "patiala": "Patiala", "rupnagar": "Rupnagar", "s.a.s nagar": "Sahibzada Ajit Singh Nagar",
    "sangrur": "Sangrur", "tarn taran": "Tarn Taran",
}

CROP_NAMES = {
    # DES and UPAg spellings -> canonical crop name used in the CSV
    "rice": "Rice", "wheat": "Wheat", "maize": "Maize", "barley": "Barley", "bajra": "Bajra",
    "jowar": "Jowar", "small millets": "Small Millets", "arhar/tur": "Tur (Arhar)", "tur": "Tur (Arhar)",
    "moong(green gram)": "Moong", "moong": "Moong", "urad": "Urad", "gram": "Gram",
    "masoor": "Lentil (Masoor)", "lentil": "Lentil (Masoor)", "peas & beans (pulses)": "Peas & Beans (Pulses)",
    "other pulses": "Other Pulses", "rapeseed &mustard": "Rapeseed & Mustard",
    "rapeseed & mustard": "Rapeseed & Mustard", "groundnut": "Groundnut", "sesamum": "Sesamum",
    "sunflower": "Sunflower", "other oilseeds": "Other Oilseeds", "cotton(lint)": "Cotton (lint)",
    "cotton": "Cotton (lint)", "sugarcane": "Sugarcane", "guar seed": "Guar Seed", "guarseed": "Guar Seed",
    "soyabean": "Soybean", "soybean": "Soybean", "linseed": "Linseed",
}
# UPAg aggregate rows that would double count
AGGREGATE_CROPS = {"cereals", "nutri/coarse cereals", "shree anna /nutri cereals", "total food grains",
                   "total pulses", "total oil seeds", "total oilseeds"}

# Statistical crop -> label used by AgriSense crop fusion (crop_name_utils.normalize_crop_name)
APP_LABEL = {"Rice": "Paddy", "Wheat": "Wheat", "Cotton (lint)": "Cotton", "Maize": "Maize", "Sugarcane": "Sugarcane"}


def year_label(start: int) -> str:
    return f"{start}-{str(start + 1)[-2:]}"


def canonical_district(name: str) -> str:
    key = name.strip().lower()
    if key not in DISTRICT_NAMES:
        raise KeyError(f"Unknown Punjab district name: {name!r}")
    return DISTRICT_NAMES[key]


def canonical_crop(name: str) -> str:
    key = htmllib.unescape(name).strip().lower()
    if key not in CROP_NAMES:
        raise KeyError(f"Unknown crop name: {name!r}")
    return CROP_NAMES[key]


def normalize_season(crop: str, season: str) -> str:
    season = season.strip().title()
    if crop == "Sugarcane":
        return "Whole Year"   # DES publishes sugarcane as Whole Year, UPAg as Kharif
    return season


def _num(text: str) -> float | None:
    text = text.replace(",", "").strip()
    return float(text) if text not in ("", "-", "NA") else None


def _cells(row_html: str) -> list[str]:
    return [htmllib.unescape(re.sub(r"<[^>]+>", "", c)).strip()
            for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row_html, flags=re.S)]


def parse_des_report(path: pathlib.Path) -> list[dict]:
    text = re.sub(r"<!--.*?-->", "", path.read_text(), flags=re.S)
    if "<tbody>" not in text or not re.search(r"\d{4} - \d{4}", text):
        return []   # crop not reported for Punjab
    head, body = text.split("<tbody>", 1)
    body = body.split("</tbody>", 1)[0]
    header_rows = re.findall(r"<tr[^>]*>(.*?)</tr>", head, flags=re.S)
    unit_idx = max(i for i, r in enumerate(header_rows) if "Area (" in r)
    units = _cells(header_rows[unit_idx])
    seasons = [s.strip() for _, s in re.findall(r'<th colspan="(\d+)">([^<]+)</th>', header_rows[unit_idx - 1])]
    crops = re.findall(r'<th colspan="(\d+)">([^<]+)</th>', header_rows[unit_idx - 2])
    crop_name = crops[0][1]
    rows, district = [], None
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", body, flags=re.S):
        cells = _cells(tr)
        year_idx = next((i for i, c in enumerate(cells) if re.fullmatch(r"\d{4} - \d{4}", c)), None)
        if year_idx is None:
            continue
        if cells[:year_idx]:
            district = re.sub(r"^\d+\.\s*", "", cells[year_idx - 1]).strip()
        start_year = int(cells[year_idx][:4])
        values = cells[year_idx + 1:]
        for s_idx, season in enumerate(seasons):
            area, prod, yld = (values[s_idx * 3: s_idx * 3 + 3] + ["", "", ""])[:3]
            rows.append({
                "district_pub": district, "start_year": start_year, "season_pub": season,
                "crop_pub": crop_name, "area": _num(area), "production": _num(prod), "yield": _num(yld),
                "production_unit": units[s_idx * 3 + 1], "yield_unit": units[s_idx * 3 + 2],
            })
    return rows


def load_des() -> list[dict]:
    out = []
    for path in sorted((RAW / "des").glob("crop_*.html")):
        for r in parse_des_report(path):
            if r["district_pub"].lower().startswith("punjab") or not (FIRST_YEAR <= r["start_year"] <= DES_LAST_YEAR):
                continue
            if r["area"] is None and r["production"] is None:
                continue
            crop = canonical_crop(r["crop_pub"])
            production, yld = r["production"], r["yield"]
            if "Bales" in r["production_unit"] and production is not None:
                production = production * COTTON_BALE_KG / 1000.0
            if yld is not None:
                if "Bales" in r["yield_unit"]:
                    yld = yld * COTTON_BALE_KG
                elif "Tonne/Hectare" in r["yield_unit"]:
                    yld = yld * 1000.0
            out.append({
                "year": year_label(r["start_year"]), "start_year": r["start_year"],
                "season": normalize_season(crop, r["season_pub"]), "district": canonical_district(r["district_pub"]),
                "crop": crop, "area_hectares": r["area"], "production_tonnes": production, "yield_kg_per_ha": yld,
                "source": DES_SOURCE, "district_as_published": r["district_pub"], "crop_as_published": htmllib.unescape(r["crop_pub"]),
                "season_as_published": r["season_pub"],
            })
    return out


def load_upag() -> list[dict]:
    grouped: dict[tuple, dict] = {}
    for path in sorted((RAW / "upag").glob("upag_*.json")):
        payload = json.loads(path.read_text())
        for r in payload["rows"]:
            start_year = int(r["Crop Year Code"])
            if start_year not in UPAG_YEARS or r["Total Type"] != "Crop-wise Data":
                continue
            if r["Season"] == "Total" or r["Crop"].strip().lower() in AGGREGATE_CROPS:
                continue
            if r["Estimation Cycle"] != "Final Estimate":
                raise ValueError(f"Unexpected estimation cycle {r['Estimation Cycle']!r} in {path.name}")
            key = (start_year, r["District"], r["Crop"], r["Season"])
            grouped.setdefault(key, {})[r["Metric"]] = r["Value"]
    out = []
    for (start_year, district, crop_pub, season_pub), metrics in sorted(grouped.items()):
        crop = canonical_crop(crop_pub)
        area, production, yld = metrics.get("Area"), metrics.get("Production"), metrics.get("Yield")
        if crop == "Cotton (lint)" and production is not None:
            production = production * COTTON_BALE_KG / 1000.0   # UPAg: cotton production in bales of 170 kg
        if area is None and production is None:
            continue
        out.append({
            "year": year_label(start_year), "start_year": start_year,
            "season": normalize_season(crop, season_pub), "district": canonical_district(district),
            "crop": crop, "area_hectares": area, "production_tonnes": production, "yield_kg_per_ha": yld,
            "source": UPAG_SOURCE, "district_as_published": district, "crop_as_published": crop_pub,
            "season_as_published": season_pub,
        })
    return out


def write_csv(rows: list[dict]) -> None:
    fields = ["year", "season", "district", "crop", "area_hectares", "production_tonnes", "yield_kg_per_ha",
              "source", "district_as_published", "crop_as_published", "season_as_published"]

    def fmt(value):
        if value is None:
            return ""
        if isinstance(value, float):
            return f"{value:.2f}".rstrip("0").rstrip(".")
        return value

    rows = sorted(rows, key=lambda r: (r["start_year"], r["season"], r["district"], r["crop"]))
    with CSV_OUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: fmt(r[k]) for k in fields})


def _slope(xs: list[float], ys: list[float]) -> float:
    if len(xs) < 3:
        return 0.0
    mx, my = mean(xs), mean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den if den else 0.0


def build_priors(rows: list[dict]) -> dict:
    """P(app label | district, season) from area shares.

    Kharif = Kharif crops + Whole Year (sugarcane); Rabi = Rabi crops + Whole Year (sugarcane).
    Summer crops are left out (UPAg reports summer moong from 2022-23, DES did not), so the
    series stays comparable across sources. Malerkotla (separate district from 2021-22) is
    merged back into Sangrur so the 10-year series matches the Sangrur boundary used for lookup.
    """
    area = defaultdict(float)           # (prior_district, season, year, label) -> ha
    crop_area = defaultdict(float)      # (prior_district, season, crop) -> ha over recent years
    for r in rows:
        if r["area_hectares"] is None or r["start_year"] not in PRIOR_YEARS:
            continue
        district = "Sangrur" if r["district"] == "Malerkotla" else r["district"]
        seasons = ["Kharif", "Rabi"] if r["season"] == "Whole Year" else [r["season"]]
        label = APP_LABEL.get(r["crop"], "Other Crop")
        for season in seasons:
            if season not in ("Kharif", "Rabi"):
                continue
            for d in (district, "Punjab"):
                area[(d, season, r["start_year"], label)] += r["area_hectares"]
                if r["start_year"] in RECENT_YEARS:
                    crop_area[(d, season, r["crop"])] += r["area_hectares"]

    districts = sorted({k[0] for k in area})
    labels = ["Paddy", "Wheat", "Cotton", "Maize", "Sugarcane", "Other Crop"]
    priors: dict = {}
    for d in districts:
        priors[d] = {}
        for season in ("Kharif", "Rabi"):
            totals = {y: sum(area[(d, season, y, lab)] for lab in labels) for y in PRIOR_YEARS}
            years = [y for y in PRIOR_YEARS if totals[y] > 0]
            if not years:
                continue
            recent = [y for y in RECENT_YEARS if totals.get(y, 0) > 0]
            entry_labels = {}
            for lab in labels:
                shares = {y: area[(d, season, y, lab)] / totals[y] for y in years}
                if not any(shares.values()):
                    continue
                entry_labels[lab] = {
                    "share_10yr_mean": round(mean(shares.values()), 4),
                    "share_recent_3yr": round(mean(shares[y] for y in recent), 4) if recent else None,
                    "trend_pp_per_year": round(100 * _slope([float(y) for y in years], [shares[y] for y in years]), 3),
                    "share_by_year": {year_label(y): round(shares[y], 4) for y in years},
                }
            recent_total = mean(totals[y] for y in recent) if recent else 0.0
            top = sorted(((c, a / max(len(recent), 1)) for (dd, ss, c), a in crop_area.items() if dd == d and ss == season),
                         key=lambda x: -x[1])[:6]
            priors[d][season] = {
                "years": [year_label(y) for y in years],
                "reported_area_ha_recent_3yr_mean": round(recent_total, 1),
                "labels": entry_labels,
                "top_crops_recent_3yr": [{"crop": c, "area_ha": round(a, 1),
                                          "share": round(a / recent_total, 4) if recent_total else None} for c, a in top],
            }
    return {
        "description": "Area share of each AgriSense crop label among crops reported in district APY statistics, "
                       "per Punjab district and season. share_recent_3yr is what crop fusion uses.",
        "prior_years": [year_label(y) for y in PRIOR_YEARS],
        "recent_years": [year_label(y) for y in RECENT_YEARS],
        "label_mapping": {**APP_LABEL, "*": "Other Crop"},
        "notes": [
            "Shares are of APY-reported crop area only. Fodder (berseem, sorghum/maize fodder), potato, vegetables, "
            "fruits and other horticulture crops are not in DES/UPAg district APY, so 'Other Crop' is understated.",
            "Sugarcane (published as Whole Year by DES and Kharif by UPAg) is counted in both Kharif and Rabi.",
            "Summer-season crops are excluded from both seasons.",
            "Malerkotla (district since 2021) is merged into Sangrur.",
        ],
        "sources": [DES_SOURCE, UPAG_SOURCE],
        "districts": priors,
    }


def main() -> None:
    des, upag = load_des(), load_upag()
    rows = des + upag
    write_csv(rows)
    PRIORS_OUT.write_text(json.dumps(build_priors(rows), indent=1))
    years = sorted({r["year"] for r in rows})
    print(f"CSV rows: {len(rows)} (DES {len(des)}, UPAg {len(upag)}), years {years[0]}..{years[-1]}")
    print(f"Districts: {len({r['district'] for r in rows})}, crops: {sorted({r['crop'] for r in rows})}")
    print(f"Wrote {CSV_OUT.relative_to(BACKEND)} and {PRIORS_OUT.relative_to(BACKEND)}")


if __name__ == "__main__":
    main()
