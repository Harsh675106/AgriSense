"""Build backend/data/crop_water_requirements.csv: FAO-56 crop water use and irrigation need, by district.

For every crop duration group (crop + published PAU sowing window + published maturity days; varieties with the
same three values share one group, listed together in crop_variety), every district and every FAO-56 stage:
  * reference_evapotranspiration_mm_day: mean daily ET0 over the stage's calendar days, 2022-2025 NASA POWER
    (FAO-56 Penman-Monteith, weather_observations.csv). Sowing date = middle of the published window.
  * crop_coefficient_kc: FAO-56 Table 12 (initial: Kc_ini; development: mean of Kc_ini and Kc_mid; mid: Kc_mid;
    late: mean of Kc_mid and Kc_end), no climate adjustment.
  * crop_evapotranspiration_mm_day = Kc x ET0; water_requirement_mm = ETc summed over the stage (crop water USE).
  * mean_rainfall_mm / effective_rainfall_mm (days with rain < 0.2 x ET0 ignored, as the app does) and
    net_irrigation_requirement_mm = max(0, water requirement - effective rain): the IRRIGATION need.
  * Per soil group found on >= 10 % of the district's cropland grid points (soil_properties.csv), with that
    group's median available water capacity: root depth (FAO-56 eq. 8-1 growth with Kc, Table 22 Zr),
    p adjusted for ETc (eq. 84), irrigation_depth_mm = RAW = p x TAW (net) and irrigation_interval_days =
    RAW / (ETc - effective rain per day). Paddy is grown in ponded water: depth/interval are not soil-based
    and are left empty (PAU ponding rules apply); its ETc excludes percolation and puddling water.
All values are calculated estimates, not field measurements.

Run after the calendar, weather and soil builders (from backend/):
    python scripts/punjab_datasets/build_crop_water_requirements.py
"""
from __future__ import annotations

import pathlib
import re
import statistics
import sys
from collections import defaultdict
from datetime import date, timedelta

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2]))
from app.services.crop.crop_calendar import CROPS  # noqa: E402
from data_processing import datasets_dir  # noqa: E402
from data_processing.data_cleaning import TODAY, clean_number, read_csv, write_csv  # noqa: E402
from data_processing.district_mapping import CODES  # noqa: E402
from data_processing.source_tracking import SOURCES  # noqa: E402

BASE = datasets_dir()
COLUMNS = [
    "record_id", "state", "district", "crop_name", "crop_variety", "season", "growth_stage", "days_after_sowing_min",
    "days_after_sowing_max", "crop_coefficient_kc", "reference_evapotranspiration_mm_day", "crop_evapotranspiration_mm_day",
    "water_requirement_mm", "irrigation_interval_days", "irrigation_depth_mm", "rainfall_requirement_mm", "soil_type",
    "soil_water_holding_capacity", "root_depth_cm", "temperature_min_c", "temperature_max_c", "source_name", "source_url",
    "reference_year", "data_type", "confidence_level", "last_updated",
    "district_code", "sowing_date_used", "stage_start_date", "stage_end_date", "mean_rainfall_mm", "effective_rainfall_mm",
    "net_irrigation_requirement_mm", "depletion_fraction_p", "kc_source", "stage_length_source", "climate_years", "method_note",
]
CLIMATE_YEARS = (2022, 2023, 2024, 2025)

# calendar crop -> (app template crop, FAO Table 12 name, FAO Table 22 name, FAO Table 11 name, end-Kc choice)
CROP_FAO = {
    "Wheat": ("Wheat", None, None, None), "Paddy": ("Paddy", None, None, None), "Basmati rice": ("Paddy", None, None, None),
    "Maize": ("Maize", None, None, None), "Cotton": ("Cotton", None, None, None), "Cotton (desi)": ("Cotton", None, None, None),
    "Sugarcane": ("Sugarcane", None, None, None), "Potato": ("Potato", None, None, None),
    "Raya (Indian mustard)": ("Mustard", None, None, None), "Gobhi sarson": ("Mustard", None, None, None),
    "African sarson": ("Mustard", None, None, None), "Toria": ("Mustard", None, None, None), "Taramira": ("Mustard", None, None, None),
    "Barley": (None, "Barley", "Barley", "Barley/Oats/Wheat"),
    "Gram (chickpea)": (None, "Chick pea", "Chick pea", "Beans (dry)"),
    "Lentil": (None, "Lentil", "Lentil", "Lentil"),
    "Field pea": (None, "Peas - Dry/Seed", "Peas - Dry/Seed", "Peas"),
    "Sunflower": (None, "Sunflower", "Sunflower", "Sunflower"),
    "Bajra": (None, "Millet", "Millet", "Millet"),
    "Moong": (None, "Green Gram and Cowpeas", "Green Gram and Cowpeas", "Beans (dry)"),
    "Moong (summer)": (None, "Green Gram and Cowpeas", "Green Gram and Cowpeas", "Beans (dry)"),
    "Mash (urd)": (None, "Green Gram and Cowpeas", "Green Gram and Cowpeas", "Beans (dry)"),
    "Mash (summer)": (None, "Green Gram and Cowpeas", "Green Gram and Cowpeas", "Beans (dry)"),
    "Arhar (pigeonpea)": (None, "Beans, dry and Pulses", "Beans, dry and Pulses", "Beans (dry)"),
    "Guar": (None, "Beans, dry and Pulses", "Beans, dry and Pulses", "Beans (dry)"),
    "Soybean": (None, "Soybeans", "Soybeans", "Soybeans"),
    "Groundnut": (None, "Groundnut (Peanut)", "Groundnut (Peanut)", "Groundnut"),
    "Sesame": (None, "Sesame", "Sesame", "Sesame"),
}
GROUP_KC_INI = {"Legumes": 0.4, "Oil": 0.35, "Cereals": 0.3}
KC_INI_GROUP = {"Chick pea": "Legumes", "Lentil": "Legumes", "Peas - Dry/Seed": None, "Green Gram and Cowpeas": "Legumes",
                "Beans, dry and Pulses": None, "Soybeans": "Legumes", "Groundnut (Peanut)": "Legumes", "Sesame": "Oil",
                "Sunflower": "Oil", "Barley": "Cereals", "Millet": "Cereals"}
STAGES = ["Initial", "Crop development", "Mid-season", "Late season"]


def _num_range(text, prefer="mid"):
    nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", text or "")]
    if not nums:
        return None
    if len(nums) == 1:
        return nums[0]
    return min(nums) if prefer == "low" else (nums[0] + nums[1]) / 2


def fao_tables():
    t = defaultdict(dict)
    for r in read_csv(BASE / "sources" / "research" / "fao56_crop_tables.csv"):
        t[str(r["table"]).strip()].setdefault(r["crop_fao_name"].strip(), r)
    return t


def crop_parameters(crop, fao):
    """kc (ini, mid, end), stage proportions, Zr max (m), p, and the sources used."""
    template, t12, t22, t11 = CROP_FAO[crop]
    if template:
        p = CROPS[template]
        total = sum(p["fao_stages"])
        return {"kc": p["kc"], "fractions": [x / total for x in p["fao_stages"]], "zr": p["root_depth_m"], "p": p["p"],
                "kc_source": f"FAO-56 Table 12 via app crop table ({template})",
                "stage_source": f"FAO-56 stage lengths in app crop table ({template}: {'/'.join(map(str, p['fao_stages']))} days), scaled",
                "ponded": p.get("water_method") == "ponded", "template": True}
    r12, r22, r11 = fao["12"].get(t12), fao["22"].get(t22), fao["11"].get(t11)
    if not (r12 and r22 and r11):
        return None
    kc_ini = _num_range(r12["kc_ini"]) or GROUP_KC_INI.get(KC_INI_GROUP.get(t12) or "", None)
    if kc_ini is None and t12 in ("Peas - Dry/Seed", "Beans, dry and Pulses"):
        kc_ini = GROUP_KC_INI["Legumes"]
    kc_mid, kc_end = _num_range(r12["kc_mid"]), _num_range(r12["kc_end"], prefer="low")
    lengths = [_num_range(r11[k], prefer="low") for k in ("l_ini", "l_dev", "l_mid", "l_late")]
    total = sum(lengths)
    return {"kc": (kc_ini, kc_mid, kc_end), "fractions": [x / total for x in lengths], "zr": float(r22["root_depth_min_m"]),
            "p": float(r22["p_depletion"]),
            "kc_source": f"FAO-56 Table 12 '{t12}' (group Kc_ini where the row has none; range mid-point; dry-harvest Kc_end)",
            "stage_source": f"FAO-56 Table 11 '{t11}' ({r11['region']}) proportions scaled to PAU maturity days",
            "ponded": False, "template": False}


def climatology():
    """district -> day of year -> (ET0, rain, tmin, tmax) means over CLIMATE_YEARS."""
    acc = defaultdict(lambda: defaultdict(list))
    for r in read_csv(BASE / "weather_observations.csv"):
        d = date.fromisoformat(r["observation_date"])
        if d.year not in CLIMATE_YEARS or (d.month == 2 and d.day == 29):
            continue
        vals = tuple(clean_number(r[k]) for k in ("reference_et_mm", "rainfall_mm", "temperature_min_c", "temperature_max_c"))
        if None not in vals:
            acc[r["district"]][d.strftime("%m-%d")].append(vals)
    return {dist: {k: tuple(statistics.fmean(v[i] for v in vals) for i in range(4)) for k, vals in days.items()} for dist, days in acc.items()}


def soil_groups():
    by = defaultdict(lambda: defaultdict(list))
    for r in read_csv(BASE / "soil_properties.csv"):
        if r["land_cover_worldcover_2021"] != "Cropland" or not r["available_water_capacity"]:
            continue
        by[r["district"]][r["soil_type"]].append(float(r["available_water_capacity"]))
    out = {}
    for dist, groups in by.items():
        n = sum(len(v) for v in groups.values())
        out[dist] = [(g, round(statistics.median(v), 1), len(v) / n) for g, v in sorted(groups.items()) if len(v) / n >= 0.10]
    out["Malerkotla"] = out.get("Sangrur", [])   # no separate polygon: Malerkotla lies inside the 2021 Sangrur polygon
    return out


def duration_groups():
    groups = {}
    for r in read_csv(BASE / "punjab_crop_growth_calendar.csv"):
        if r["crop_name"] not in CROP_FAO or not r["maturity_min_days"] or not r["sowing_start_date"] or not r["sowing_end_date"]:
            continue
        if "nursery" in (r["sowing_window_label"] or "").lower():
            continue
        key = (r["crop_name"], r["season"], r["sowing_start_date"], r["sowing_end_date"], r["maturity_min_days"], r["maturity_max_days"])
        g = groups.setdefault(key, {"varieties": set(), "source": (r["source_name"], r["source_url"], r["reference_year"]), "label": r["sowing_window_label"]})
        if r["crop_variety"]:
            g["varieties"].add(r["crop_variety"])
    return groups


def _sowing_mid(start, end, season):
    def to_date(mmdd, year):
        m, d = (int(x) for x in mmdd.split("-"))
        return date(year, m, min(d, 28) if m == 2 else d)
    year = 2025
    s = to_date(start, year)
    e = to_date(end, year)
    if e < s:
        e = to_date(end, year + 1)
    return s + (e - s) / 2


def main() -> None:
    fao = fao_tables()
    clim = climatology()
    soils = soil_groups()
    rows = []
    n = 0
    skipped = set()
    for (crop, season, s0, s1, mmin, mmax), g in sorted(duration_groups().items()):
        params = crop_parameters(crop, fao)
        if not params:
            skipped.add(crop)
            continue
        maturity = (float(mmin) + float(mmax)) / 2
        sow = _sowing_mid(s0, s1, season)
        bounds, t = [], 0.0
        for f in params["fractions"]:
            bounds.append((round(t), round(t + f * maturity) - 1))
            t += f * maturity
        bounds[-1] = (bounds[-1][0], round(maturity))
        kc_ini, kc_mid, kc_end = params["kc"]
        stage_kc = [kc_ini, (kc_ini + kc_mid) / 2, kc_mid, (kc_mid + kc_end) / 2]
        varieties = "; ".join(sorted(g["varieties"])) or None
        for district in CODES:
            dclim = clim.get(district)
            if not dclim:
                continue
            for stage, (d0, d1), kc in zip(STAGES, bounds, stage_kc):
                days = [sow + timedelta(days=k) for k in range(d0, d1 + 1)]
                vals = [dclim.get(d.strftime("%m-%d")) for d in days]
                vals = [v for v in vals if v]
                if not vals:
                    continue
                et0 = statistics.fmean(v[0] for v in vals)
                etc_days = [kc * v[0] for v in vals]
                water = sum(etc_days)
                rain = sum(v[1] for v in vals)
                eff = sum(v[1] for v in vals if v[1] >= 0.2 * v[0])
                net = max(0.0, water - eff)
                etc = kc * et0
                # root depth grows with Kc (FAO-56 eq. 8-1 approach used by the app), from 0.15 m to Zr max
                frac = 0.0 if kc_mid == kc_ini else max(0.0, min(1.0, (kc - kc_ini) / (kc_mid - kc_ini)))
                zr = 0.15 + (params["zr"] - 0.15) * frac
                p_adj = max(0.1, min(0.8, params["p"] + 0.04 * (5 - etc)))
                eff_per_day = eff / len(vals)
                soil_rows = [(None, None, None)] if params["ponded"] else (soils.get(district, []) or [(None, None, None)])
                for soil, awc, share in soil_rows:
                    n += 1
                    depth = interval = None
                    rain_meets_demand = False
                    if not params["ponded"] and awc is not None:
                        taw = awc * zr
                        depth = p_adj * taw
                        demand = etc - eff_per_day
                        interval = depth / demand if demand > 0.05 else None
                        if interval is None or interval > d1 - d0 + 1:
                            # on average the root zone does not reach RAW within this stage: no interval to state
                            interval, rain_meets_demand = None, True
                    rows.append({
                        "record_id": f"CWR-{n:06d}", "state": "Punjab", "district": district, "district_code": CODES[district],
                        "crop_name": crop, "crop_variety": varieties, "season": season, "growth_stage": stage,
                        "days_after_sowing_min": d0, "days_after_sowing_max": d1,
                        "crop_coefficient_kc": round(kc, 3), "reference_evapotranspiration_mm_day": round(et0, 2),
                        "crop_evapotranspiration_mm_day": round(etc, 2), "water_requirement_mm": round(water, 1),
                        "irrigation_interval_days": round(interval, 1) if interval is not None else None,
                        "irrigation_depth_mm": round(depth, 1) if depth is not None else None,
                        "rainfall_requirement_mm": None,
                        "soil_type": f"{soil} ({share:.0%} of district cropland grid points)" if soil else ("Not applicable (ponded paddy)" if params["ponded"] else None),
                        "soil_water_holding_capacity": awc, "root_depth_cm": round(zr * 100),
                        "temperature_min_c": round(statistics.fmean(v[2] for v in vals), 1),
                        "temperature_max_c": round(statistics.fmean(v[3] for v in vals), 1),
                        "source_name": f"{SOURCES['FAO56']['name']}; {g['source'][0]}; {SOURCES['NASA_POWER']['name']}; {SOURCES['SOILGRIDS2']['name']}",
                        "source_url": f"{SOURCES['FAO56']['url']} ; {g['source'][1]}",
                        "reference_year": g["source"][2], "data_type": "calculated",
                        "confidence_level": "Low" if params["ponded"] or not params["template"] else "Medium",
                        "last_updated": TODAY,
                        "sowing_date_used": sow.strftime("%m-%d") + " (middle of the published window)",
                        "stage_start_date": days[0].strftime("%m-%d"), "stage_end_date": days[-1].strftime("%m-%d"),
                        "mean_rainfall_mm": round(rain, 1), "effective_rainfall_mm": round(eff, 1),
                        "net_irrigation_requirement_mm": round(net, 1),
                        "depletion_fraction_p": round(p_adj, 2) if not params["ponded"] else None,
                        "kc_source": params["kc_source"], "stage_length_source": params["stage_source"],
                        "climate_years": "2022-2025 (NASA POWER, daily-mean climatology)",
                        "method_note": ("Paddy: ponded water management (PAU); ETc excludes percolation, seepage and puddling water; "
                                        "soil-based interval and depth not applicable") if params["ponded"] else
                                       ("AWC in mm per m of soil (0-100 cm median of the soil group); irrigation depth is net (refill RAW); "
                                        "gross depth = net / application efficiency"
                                        + ("; average effective rain nearly meets crop demand, so RAW is not depleted within this "
                                           "stage on average: no interval stated (check the actual season's rain)" if rain_meets_demand else "")),
                    })
    target = BASE / "crop_water_requirements.csv"
    print(f"{target.name}: {write_csv(target, COLUMNS, rows)} rows; crops without FAO-56 parameters: {sorted(skipped) or 'none'}")


if __name__ == "__main__":
    main()
