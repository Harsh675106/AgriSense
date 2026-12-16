"""Crop parameters for Punjab used by growth stage and irrigation.

Sources
  * Crop coefficients Kc (initial / mid / end): FAO Irrigation & Drainage Paper 56, Table 12.
  * FAO-56 stage lengths (initial / development / mid-season / late): FAO-56 Table 11,
    scaled to typical Punjab crop durations.
  * Root depth and allowed depletion fraction p: FAO-56 Table 22 (smaller root depth, as FAO
    recommends for irrigation scheduling).
  * Growth-stage day ranges: typical schedules for Punjab from the PAU Package of Practices
    (days after sowing; for paddy, days after transplanting). They are typical values; the
    actual stage moves earlier in a warm season and later in a cool one, so days are adjusted
    with growing degree days (see growth_stage_service.py).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

# label -> parameters
CROPS: Dict[str, Dict[str, Any]] = {
    "Wheat": {
        "seasons": ["Rabi"],
        "duration_days": 150,
        "fao_stages": (20, 30, 60, 40),
        "kc": (0.30, 1.15, 0.30),
        "root_depth_m": 1.0,  # Punjab wheat is a spring type (no vernalisation): Table 22 "spring wheat" 1.0-1.5 m
        "p": 0.55,
        "gdd_base_c": 0.0,
        "gdd_cap_c": 30.0,
        "water_method": "soil",
        "stages": [
            (0, "Sowing to emergence"),
            (8, "Seedling"),
            (18, "Crown root initiation (CRI)"),
            (28, "Tillering"),
            (55, "Jointing / stem elongation"),
            (85, "Booting"),
            (95, "Heading (ear emergence)"),
            (102, "Flowering"),
            (112, "Milk stage"),
            (125, "Dough stage"),
            (140, "Physiological maturity"),
            (150, "Ready for harvest"),
        ],
        # PAU: irrigation at these stages matters most for yield
        "critical_stages": ["Crown root initiation (CRI)", "Jointing / stem elongation", "Flowering", "Milk stage"],
        # PAU: the first irrigation about 3 weeks after sowing (crown root initiation) is essential
        "first_irrigation_days": (18, 25),
    },
    "Paddy": {
        "seasons": ["Kharif"],
        "duration_days": 110,           # field duration after transplanting
        "fao_stages": (20, 25, 45, 20),
        "kc": (1.05, 1.20, 0.75),
        "root_depth_m": 0.5,
        "p": 0.20,
        "gdd_base_c": 10.0,
        "gdd_cap_c": 35.0,
        "water_method": "ponded",
        "date_reference": "transplanting",
        "stages": [
            (0, "Transplanted, establishing"),
            (15, "Tillering"),
            (45, "Panicle initiation"),
            (60, "Booting"),
            (70, "Heading / flowering"),
            (80, "Milk stage"),
            (90, "Dough stage"),
            (100, "Maturity"),
            (110, "Ready for harvest"),
        ],
        "critical_stages": ["Panicle initiation", "Heading / flowering"],
    },
    "Cotton": {
        "seasons": ["Kharif"],
        "duration_days": 180,
        "fao_stages": (30, 45, 55, 50),
        "kc": (0.35, 1.15, 0.60),
        "root_depth_m": 1.0,
        "p": 0.65,
        "gdd_base_c": 15.6,
        "gdd_cap_c": 35.0,
        "water_method": "soil",
        "stages": [
            (0, "Sowing to emergence"),
            (10, "Seedling"),
            (30, "Vegetative growth"),
            (45, "Squaring"),
            (65, "Flowering"),
            (90, "Boll development"),
            (140, "Boll opening"),
            (165, "Picking"),
        ],
        "critical_stages": ["Flowering", "Boll development"],
    },
    "Maize": {
        "seasons": ["Kharif", "Zaid"],
        "duration_days": 100,
        "fao_stages": (15, 30, 30, 25),
        "kc": (0.30, 1.20, 0.35),
        "root_depth_m": 1.0,
        "p": 0.55,
        "gdd_base_c": 10.0,
        "gdd_cap_c": 30.0,
        "water_method": "soil",
        "stages": [
            (0, "Sowing to emergence"),
            (7, "Early vegetative"),
            (25, "Late vegetative (knee-high)"),
            (50, "Tasseling"),
            (58, "Silking"),
            (65, "Grain filling"),
            (90, "Physiological maturity"),
            (100, "Ready for harvest"),
        ],
        "critical_stages": ["Tasseling", "Silking", "Grain filling"],
    },
    "Sugarcane": {
        "seasons": ["Kharif", "Rabi"],
        "duration_days": 360,
        "fao_stages": (30, 55, 170, 105),
        "kc": (0.40, 1.25, 0.75),
        "root_depth_m": 1.2,
        "p": 0.65,
        "gdd_base_c": 12.0,
        "gdd_cap_c": 35.0,
        "water_method": "soil",
        "stages": [
            (0, "Germination"),
            (45, "Tillering"),
            (120, "Grand growth"),
            (270, "Maturity / ripening"),
        ],
        "critical_stages": ["Tillering", "Grand growth"],
    },
    "Mustard": {
        "seasons": ["Rabi"],
        "duration_days": 145,
        "fao_stages": (25, 35, 55, 30),
        "kc": (0.35, 1.05, 0.35),
        "root_depth_m": 1.0,
        "p": 0.60,
        "gdd_base_c": 5.0,
        "gdd_cap_c": 30.0,
        "water_method": "soil",
        "stages": [
            (0, "Sowing to emergence"),
            (8, "Seedling / rosette"),
            (35, "Vegetative branching"),
            (50, "Flowering"),
            (85, "Pod (siliqua) formation"),
            (110, "Pod filling / maturity"),
            (140, "Ready for harvest"),
        ],
        "critical_stages": ["Flowering", "Pod (siliqua) formation"],
    },
    "Potato": {
        "seasons": ["Rabi"],
        "duration_days": 100,
        "fao_stages": (25, 25, 30, 20),
        "kc": (0.50, 1.15, 0.75),
        "root_depth_m": 0.4,
        "p": 0.35,
        "gdd_base_c": 7.0,
        "gdd_cap_c": 30.0,
        "water_method": "soil",
        "stages": [
            (0, "Planting to emergence"),
            (20, "Vegetative growth"),
            (35, "Tuber initiation"),
            (50, "Tuber bulking"),
            (85, "Maturity (haulm drying)"),
            (100, "Ready for harvest"),
        ],
        "critical_stages": ["Tuber initiation", "Tuber bulking"],
    },
}

CONFIRMABLE_CROPS: List[str] = list(CROPS) + ["Other"]
IRRIGATION_METHODS = {"flood": 0.60, "sprinkler": 0.75, "drip": 0.90}
IRRIGATION_METHOD_LABELS = {"flood": "Flood / furrow", "sprinkler": "Sprinkler", "drip": "Drip"}
INITIAL_ROOT_DEPTH_M = 0.15

_ALIASES = {
    "rice": "Paddy", "paddy": "Paddy", "basmati": "Paddy", "paddy/rice": "Paddy",
    "wheat": "Wheat", "cotton": "Cotton", "maize": "Maize", "corn": "Maize",
    "sugarcane": "Sugarcane", "mustard": "Mustard", "rapeseed": "Mustard", "raya": "Mustard",
    "potato": "Potato", "other": "Other", "other crop": "Other",
}


def canonical_crop(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    return _ALIASES.get(str(name).strip().casefold(), str(name).strip())


def crop_params(name: Optional[str]) -> Optional[Dict[str, Any]]:
    crop = canonical_crop(name)
    return CROPS.get(crop) if crop else None


def fao_stage_and_kc(params: Dict[str, Any], day: float) -> tuple[str, float]:
    """FAO-56 stage name and Kc on a given day after sowing (FAO-56 Fig. 34 crop coefficient curve)."""
    l_ini, l_dev, l_mid, l_late = params["fao_stages"]
    kc_ini, kc_mid, kc_end = params["kc"]
    if day <= l_ini:
        return "Initial", kc_ini
    if day <= l_ini + l_dev:
        frac = (day - l_ini) / l_dev
        return "Crop development", kc_ini + (kc_mid - kc_ini) * frac
    if day <= l_ini + l_dev + l_mid:
        return "Mid-season", kc_mid
    if day <= l_ini + l_dev + l_mid + l_late:
        frac = (day - l_ini - l_dev - l_mid) / l_late
        return "Late season", kc_mid + (kc_end - kc_mid) * frac
    return "After harvest", kc_end


def root_depth_m(params: Dict[str, Any], day: float) -> float:
    """Effective root depth grows with the crop coefficient (FAO-56 ch. 8):
    Zr = Zr_min + (Zr_max - Zr_min) (Kc - Kc_ini) / (Kc_mid - Kc_ini), with Zr_min = 0.15 m,
    reaching Zr_max at the start of mid-season and staying there."""
    l_ini, l_dev, _, _ = params["fao_stages"]
    zmax = params["root_depth_m"]
    zmin = min(INITIAL_ROOT_DEPTH_M, zmax)
    if day >= l_ini + l_dev:
        return zmax
    kc_ini, kc_mid, _ = params["kc"]
    _, kc = fao_stage_and_kc(params, day)
    frac = (kc - kc_ini) / (kc_mid - kc_ini) if kc_mid != kc_ini else day / (l_ini + l_dev)
    return zmin + (zmax - zmin) * max(0.0, min(1.0, frac))


def agronomic_stage(params: Dict[str, Any], day: float) -> tuple[str, Optional[tuple[str, float]]]:
    """Current PAU-style stage name, and (next stage name, days until it) if any."""
    stages = params["stages"]
    current = stages[0][1]
    upcoming = None
    for i, (start, name) in enumerate(stages):
        if day >= start:
            current = name
            upcoming = (stages[i + 1][1], stages[i + 1][0] - day) if i + 1 < len(stages) else None
    return current, upcoming
