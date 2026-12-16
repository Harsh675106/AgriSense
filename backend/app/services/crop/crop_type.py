"""Which crop is in a crop cycle: Bayes' rule with official statistics as the prior.

    P(crop | field) is proportional to P(crop | district, season) x P(satellite evidence | crop)

* Prior: the crop's share of the district's crop area in that season (DES/UPAg, last 3 years).
  The season comes from the cycle's own emergence date, not from the crop label, so prior and
  evidence are not the same information counted twice.
* Evidence: only signs that clearly separate Punjab crops are used, each with a modest
  likelihood ratio: standing water at establishment (transplanted paddy), emergence before the
  paddy transplanting season (cotton), cycle length, and peak / harvest timing for Rabi crops.
  A young cycle carries no such evidence, so the estimate is the district statistics alone,
  and the result says so.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.services.analysis.district_crop_prior_service import DistrictCropPriorService

LOW_PEAK_NDVI = 0.55
CONFIRMED_PROBABILITY = 0.80


def _month(value: Optional[str]) -> Optional[int]:
    return date.fromisoformat(value).month if value else None


def _apply(likelihood: Dict[str, float], factors: Dict[str, float]) -> None:
    for crop in likelihood:
        likelihood[crop] *= factors.get(crop, factors.get("*", 1.0))


def _kharif_evidence(cycle: Dict[str, Any], observations: List[Dict[str, Any]], likelihood: Dict[str, float], evidence: List[Dict[str, str]]) -> None:
    # 1. Standing water at establishment: low green cover with a wet surface (NDMI > 0.05)
    if cycle.get("greenup_start_date") and cycle.get("emergence_date"):
        # establishment window: 20 days before the start of green-up to 5 days after emergence
        lo = date.fromisoformat(cycle["greenup_start_date"]) - timedelta(days=20)
        hi = date.fromisoformat(cycle["emergence_date"]) + timedelta(days=5)
        window = [o for o in observations if lo <= date.fromisoformat(o["date"]) <= hi]
        wet = [o for o in window if o["NDVI"] < 0.35 and o.get("NDMI") is not None and o["NDMI"] > 0.05]
        span = (date.fromisoformat(wet[-1]["date"]) - date.fromisoformat(wet[0]["date"])).days if len(wet) >= 2 else 0
        window_span = (date.fromisoformat(window[-1]["date"]) - date.fromisoformat(window[0]["date"])).days if len(window) >= 2 else 0
        if len(wet) >= 2 and span >= 6:
            _apply(likelihood, {"Paddy": 5.0})
            evidence.append({"text": f"Standing water seen at crop establishment on {len(wet)} dates over {span} days ({wet[0]['date']} to {wet[-1]['date']}), typical of transplanted paddy.", "effect": "supports Paddy"})
        elif not wet and len(window) >= 3 and window_span >= 15:
            _apply(likelihood, {"Paddy": 0.25})
            evidence.append({"text": f"No standing water seen at establishment ({len(window)} clear images), unlike transplanted paddy.", "effect": "argues against Paddy"})
        else:
            evidence.append({"text": "Too few clear images at establishment to check for standing water (monsoon clouds).", "effect": "neutral"})

    # 2. Emergence timing: paddy transplanting in Punjab starts in June
    emergence = cycle.get("emergence_date")
    if emergence:
        emerged = date.fromisoformat(emergence)
        if emerged.month <= 5:
            _apply(likelihood, {"Paddy": 0.1, "Cotton": 3.0})
            evidence.append({"text": f"Crop emerged on {emergence}, before the paddy transplanting season; cotton is sown in April-May.", "effect": "supports Cotton"})
        elif (emerged.month, emerged.day) >= (6, 20):
            _apply(likelihood, {"Cotton": 0.3})
            evidence.append({"text": f"Crop emerged on {emergence}, after the cotton sowing window (April-May).", "effect": "argues against Cotton"})

    # 3. Cycle length: cotton stays green much longer than paddy or maize
    length = cycle.get("length_days")
    if length is not None:
        if length >= 130:
            _apply(likelihood, {"Cotton": 3.0, "Paddy": 0.33})
            evidence.append({"text": f"Green for {length} days, long like cotton.", "effect": "supports Cotton"})
        else:
            evidence.append({"text": f"Green for {length} days (paddy and maize typically 70-110 days above NDVI 0.30).", "effect": "neutral"})


def _rabi_evidence(cycle: Dict[str, Any], likelihood: Dict[str, float], evidence: List[Dict[str, str]]) -> None:
    peak_passed = not cycle.get("ongoing") or cycle.get("recent_slope_per_day", 0) < 0
    peak_month = _month(cycle.get("peak_date"))
    if peak_passed and peak_month:
        if peak_month in (2, 3):
            _apply(likelihood, {"Wheat": 2.0})
            evidence.append({"text": f"Green cover peaked on {cycle['peak_date']}, the usual wheat peak (February-March).", "effect": "supports Wheat"})
        elif peak_month in (11, 12, 1):
            _apply(likelihood, {"Wheat": 0.3, "Other Crop": 3.0})
            evidence.append({"text": f"Green cover peaked early ({cycle['peak_date']}); wheat peaks in February-March. Potato, mustard or fodder peak earlier.", "effect": "argues against Wheat"})
    harvest = cycle.get("harvest_date")
    if harvest and date.fromisoformat(harvest).month in (12, 1, 2):
        _apply(likelihood, {"Wheat": 0.1, "Other Crop": 3.0})
        evidence.append({"text": f"Harvested around {harvest}; wheat is harvested in April.", "effect": "argues against Wheat"})


def classify_cycle(cycle: Dict[str, Any], observations: List[Dict[str, Any]], district: str) -> Dict[str, Any]:
    season = cycle.get("season")
    prior = DistrictCropPriorService.distribution(district, season) if season else None
    if prior is None:
        reason = (
            "Summer (Zaid) crops are not in the district statistics."
            if season == "Zaid" else "The cropping season of this cycle could not be determined."
        )
        return {
            "label": None,
            "probability": None,
            "basis": None,
            "status": "not_determinable",
            "basis_text": f"Crop type not determinable: {reason} Please tell us the crop.",
            "season": season,
            "season_basis": cycle.get("season_basis"),
            "alternatives": [],
            "evidence": [],
            "needs_confirmation": True,
        }

    shares = prior["shares"]
    likelihood = {crop: 1.0 for crop in shares}
    evidence: List[Dict[str, str]] = []
    if season == "Kharif":
        _kharif_evidence(cycle, observations, likelihood, evidence)
    else:
        _rabi_evidence(cycle, likelihood, evidence)

    satellite_used = any(abs(v - 1.0) > 1e-9 for v in likelihood.values())
    posterior_raw = {crop: shares[crop] * likelihood[crop] for crop in shares}
    total = sum(posterior_raw.values())
    posterior = {crop: v / total for crop, v in posterior_raw.items()}
    ranked = sorted(posterior.items(), key=lambda kv: -kv[1])
    label, probability = ranked[0]

    low_peak = cycle.get("peak_ndvi") is not None and cycle["peak_ndvi"] < LOW_PEAK_NDVI and not (cycle.get("ongoing") and cycle.get("recent_slope_per_day", 0) > 0)
    share_text = f"{shares.get(label, 0) * 100:.1f}% of {district}'s {season} crop area is {label.lower()} (DES/UPAg {prior['years'][0]} to {prior['years'][-1]})"
    if satellite_used:
        basis = "satellite_and_statistics"
        basis_text = f"District statistics ({share_text}) updated with satellite evidence from this field."
    else:
        basis = "district_statistics"
        basis_text = f"From district statistics only: {share_text}. The satellite images cannot yet tell {season} crops apart on this field."
    notes = [prior["coverage_note"]]
    if low_peak:
        notes.append(
            f"Green cover on this field was low for a field crop (peak NDVI {cycle['peak_ndvi']:.2f}; main crops usually exceed 0.7). "
            "The field may include trees, buildings or a weak crop stand, so this estimate is less reliable."
        )

    return {
        "label": label,
        "probability": round(probability, 3),
        "basis": basis,
        "status": "estimated",
        "basis_text": basis_text,
        "notes": notes,
        "season": season,
        "season_basis": cycle.get("season_basis"),
        "district_share": round(shares.get(label, 0.0), 4),
        "alternatives": [{"label": c, "probability": round(p, 3)} for c, p in ranked[1:4] if p >= 0.001],
        "evidence": evidence,
        "statistics": {"years": prior["years"], "source": prior["data_source"], "shares": shares},
        "needs_confirmation": basis == "district_statistics" or probability < CONFIRMED_PROBABILITY or low_peak,
        "low_canopy": low_peak,
    }
