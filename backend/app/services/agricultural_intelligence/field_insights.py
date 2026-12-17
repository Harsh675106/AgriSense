"""Field-level interpretation on top of the analysis field state (app/services/analysis/field_state.py).

* crop_identification: keeps three things apart:
    A. what the satellite images show about the crop type (only evidence from this field's own images),
    B. what the district usually grows in that season (DES/UPAg statistics: an expectation, not evidence),
    C. what the farmer entered.
  Overall: confirmed (farmer) / probable (satellite evidence) / estimated (best estimate combining satellite,
  district statistics and the PAU calendar) / expected (bare field in sowing time) / harvested (last crop) /
  unknown (open water). Every answer carries its basis, probability and confidence; an estimate from district
  statistics is labelled as such and never shown as satellite detection.
* stage_outlook: the current stage with its expected start and end dates, the next stage, and whether the
  satellite crop cycle agrees with the calendar ("not confirmed" when it does not, or when crop/sowing are unknown).
* detect_anomalies: rule-based checks (delayed emergence, NDVI decline, moisture stress, unexpected growth, early
  harvest, stage delay, unusual duration). Each names what was observed and expected; causes are possibilities only.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List, Optional

from app.services.analysis.district_crop_prior_service import DistrictCropPriorService

from .datasets import DatasetUnavailable
from .reference import APP_TO_CALENDAR, sowing_windows

CAUSES_NOTE = "Possible causes only; the cause can only be confirmed in the field."
LATE_FRACTION = 0.70          # stages starting after 70% of the crop duration count as ripening / maturity
VISIBLE_AFTER_SOWING_DAYS = 21  # a new crop shows from space 2-3 weeks after sowing (punjab_calendar.py)
MAX_SOWING_TO_VISIBLE_DAYS = 35


def _d(value: Optional[str]) -> Optional[date]:
    return date.fromisoformat(value[:10]) if value else None


def _fmt(d: Optional[date]) -> Optional[str]:
    return d.isoformat() if d else None


# ------------------------------------------------------------------------------------------ crop identification
def crop_identification(state: Dict[str, Any]) -> Dict[str, Any]:
    cycles = state["cycles"]
    current = cycles.get("current")
    detected = state.get("detected") or {}
    confirmation = state.get("confirmation") or {}
    awaiting = state.get("awaiting") or {}
    district = state["district"]
    season = detected.get("season") or (current or {}).get("season") or awaiting.get("season")

    # A. satellite
    if not current:
        satellite = {"status": "unknown", "label": None, "probability": None, "evidence": [],
                     "text": cycles.get("status_text") or "No crop canopy in the recent images."}
    elif detected.get("basis") == "satellite_and_statistics" and detected.get("label"):
        p = detected.get("probability") or 0.0
        strong = p >= 0.8 and not detected.get("low_canopy")
        satellite = {
            "status": "probable" if strong else "insufficient_evidence",
            "label": detected["label"], "probability": p, "evidence": detected.get("evidence", []),
            "alternatives": detected.get("alternatives", []),
            "text": (f"The images of this field point to {detected['label'].lower()} ({p * 100:.0f}% after combining the field's "
                     "own evidence with district statistics)." if strong else
                     f"The images give some evidence for {detected['label'].lower()} ({p * 100:.0f}%), not enough to call it."),
        }
    else:
        young = cycles.get("status") == "emerging" or ((current or {}).get("age_days") or 999) < 35
        satellite = {
            "status": "insufficient_evidence", "label": None, "probability": None, "evidence": detected.get("evidence", []),
            "text": ("A young crop is visible, but its crop type cannot be read from the images yet." if young else
                     "A crop canopy is visible, but nothing in the images separates this season's crops on this field."),
        }

    # B. district statistics (expectation)
    dist = DistrictCropPriorService.distribution(district, season) if season else None
    if dist and dist.get("shares"):
        ranked = list(dist["shares"].items())
        top, share = ranked[0]
        district_block = {
            "available": True, "season": season, "expected_crop": top, "share_pct": round(share * 100, 1),
            "alternatives": [{"crop": c, "share_pct": round(s * 100, 1)} for c, s in ranked[1:4] if s >= 0.005],
            "years": dist.get("years"), "source": dist.get("data_source"),
            "text": f"{share * 100:.1f}% of {district}'s {season} crop area is {top.lower()} (official statistics). "
                    "This is what the district usually grows, not evidence about this field.",
        }
    else:
        district_block = {"available": False, "season": season, "expected_crop": None,
                          "text": "No district statistics for this season (Zaid / summer crops are not covered)." if season else
                                  "The season could not be determined."}

    # C. farmer
    if confirmation.get("status") == "valid" and confirmation.get("crop"):
        farmer = {"status": "confirmed", "crop": confirmation["crop"], "sowing_date": confirmation.get("sowing_date"),
                  "text": f"You entered {confirmation['crop'].lower()}" + (f", sown on {confirmation['sowing_date']}." if confirmation.get("sowing_date") else ".")}
    elif confirmation.get("status") == "stale":
        farmer = {"status": "outdated", "crop": confirmation.get("crop"), "text": confirmation.get("reason")}
    elif confirmation.get("sowing_date"):
        farmer = {"status": "sowing_date_only", "crop": None, "sowing_date": confirmation.get("sowing_date"),
                  "text": f"You entered a sowing date ({confirmation['sowing_date']}) but not the crop."}
    else:
        farmer = {"status": "not_provided", "crop": None, "text": "No crop entered yet."}

    # Overall: always the best available answer for the crop, with its basis and confidence.
    notes: List[str] = []
    prev = state.get("previous_crop") or {}
    previous = cycles.get("previous") or {}
    p = detected.get("probability")
    if farmer["status"] == "confirmed":
        overall = {"status": "confirmed", "label": farmer["crop"], "basis": "farmer_confirmed", "probability": None, "confidence": "High",
                   "text": f"{farmer['crop']} (confirmed by you)"}
        if satellite.get("label") and satellite["label"] != farmer["crop"] and satellite["status"] == "probable":
            notes.append(f"The satellite evidence points to {satellite['label'].lower()}; please check the crop you entered.")
    elif satellite["status"] == "probable":
        overall = {"status": "probable", "label": satellite["label"], "basis": "satellite_and_statistics", "probability": p,
                   "confidence": "High" if (p or 0) >= 0.9 else "Medium",
                   "text": f"{satellite['label']} (satellite evidence, {p * 100:.1f}%)"}
    elif current and detected.get("label"):
        basis = detected.get("basis")
        if basis == "crop_calendar":
            how = "PAU crop calendar (no district statistics for this season)"
        elif basis == "district_statistics":
            how = "district statistics and the sowing season; the images cannot yet tell this season's crops apart"
        else:
            how = "satellite evidence and district statistics"
        overall = {"status": "estimated", "label": detected["label"], "basis": basis, "probability": p,
                   "confidence": "Medium" if (p or 0) >= 0.8 and not detected.get("low_canopy") else "Low",
                   "text": f"{detected['label']} (estimated{f', {p * 100:.1f}%' if p is not None else ''}: {how})"}
        notes.append("Confirm the crop on the farm-details form to make the stage and water advice exact.")
    elif awaiting.get("in_sowing_period") and (awaiting.get("expected_crop") or {}).get("label"):
        exp = awaiting["expected_crop"]
        overall = {"status": "expected", "label": exp["label"], "basis": "district_statistics", "probability": exp.get("probability"),
                   "confidence": "Low",
                   "text": f"{exp['label']} expected ({awaiting.get('season')} sowing time; a new crop is not visible from space for 2-3 weeks)"}
        notes.append(exp.get("basis_text") or "")
    elif previous.get("harvest_date") and prev.get("label"):
        overall = {"status": "harvested", "label": prev["label"], "basis": prev.get("basis"), "probability": prev.get("probability"),
                   "confidence": "Medium" if (prev.get("probability") or 0) >= 0.8 else "Low",
                   "text": f"Last crop {prev['label'].lower()}, harvested around {previous['harvest_date']}; the field is bare now"}
        nxt = (awaiting.get("expected_crop") or {}).get("label")
        if nxt:
            notes.append(f"Next expected crop: {nxt.lower()} ({(awaiting.get('next_sowing_period') or {}).get('text') or awaiting.get('headline', '')}).")
    elif (awaiting.get("expected_crop") or {}).get("label"):
        exp = awaiting["expected_crop"]
        overall = {"status": "expected", "label": exp["label"], "basis": "district_statistics", "probability": exp.get("probability"),
                   "confidence": "Low", "text": f"Field bare; {exp['label'].lower()} expected next ({exp.get('season')})"}
    else:
        overall = {"status": "unknown", "label": None, "basis": None, "probability": None, "confidence": None,
                   "text": "Open water: not a crop field" if cycles.get("status") == "water" else "Crop could not be estimated"}
    return {"overall": overall, "satellite": satellite, "district": district_block, "farmer": farmer,
            "notes": [n for n in notes if n], "season": season, "district_name": district}


# ------------------------------------------------------------------------------------------ growth stage outlook
def _phase_of(start_day: float, duration: float) -> str:
    frac = start_day / duration if duration else 0
    if frac < 0.15:
        return "establishment"
    if frac < LATE_FRACTION:
        return "canopy"
    return "late"


CROP_BASIS_WORDS = {
    "farmer_confirmed": "entered by you",
    "satellite_and_statistics": "from satellite evidence and district statistics",
    "district_statistics": "expected from district statistics, not yet seen in the images",
    "crop_calendar": "estimated from the PAU crop calendar",
}
SOWING_BASIS_WORDS = {"farmer": "entered by you", "satellite_estimate": "estimated from the satellite green-up, about ±10 days"}


def stage_outlook(state: Dict[str, Any]) -> Dict[str, Any]:
    stage = state["stage"]
    cycles = state["cycles"]
    status = cycles.get("status")
    current = cycles.get("current") or {}
    schedule = stage.get("schedule")
    out: Dict[str, Any] = {"stage": stage.get("stage"), "crop": stage.get("crop"), "crop_basis": stage.get("crop_basis"),
                           "sowing_date": stage.get("sowing_date"), "sowing_date_basis": stage.get("sowing_date_basis"),
                           "satellite_status": status, "satellite_text": cycles.get("status_text")}
    if not schedule or not stage.get("sowing_date") or stage.get("days_since_sowing") is None:
        missing = []
        if not stage.get("crop"):
            missing.append("crop")
        if not stage.get("sowing_date"):
            missing.append("sowing date")
        out.update(status="not_confirmed", confidence="Low", method="satellite_only",
                   reason=("Stage read from the green-cover curve only: " + (f"{' and '.join(missing)} not known" if missing else
                           "no stage schedule for this crop") + ". Expected stage dates need the crop and sowing date."),
                   current_stage=None, next_stage=None, consistency=None)
        return out

    sow = _d(stage["sowing_date"])
    days = stage["days_since_sowing"]
    adjusted = stage.get("adjusted_days") or days
    ratio = (adjusted / days) if days and adjusted and days > 0 else 1.0
    ratio = min(1.6, max(0.6, ratio))
    stages = schedule["stages"]
    duration = schedule["duration_days"]
    idx = next((i for i, s in enumerate(stages) if s["start_day"] <= adjusted < s["end_day"]), None)
    if idx is None:
        idx = len(stages) - 1 if adjusted >= duration else 0

    def on(day_value: float) -> date:
        return sow + timedelta(days=round(day_value / ratio))

    cur = stages[idx]
    current_stage = {"name": cur["name"], "critical": cur.get("critical", False),
                     "expected_start": _fmt(on(cur["start_day"])), "expected_end": _fmt(on(cur["end_day"])),
                     "typical_days_after_sowing": [cur["start_day"], cur["end_day"]]}
    nxt = stages[idx + 1] if idx + 1 < len(stages) else None
    next_stage = ({"name": nxt["name"], "expected_start": _fmt(on(nxt["start_day"])), "critical": nxt.get("critical", False),
                   "in_days": max(0, (on(nxt["start_day"]) - state["today"]).days)} if nxt else None)
    harvest = {"expected": _fmt(on(duration)), "typical_duration_days": duration}

    # Does the satellite crop cycle agree with the calendar?
    phase = _phase_of(cur["start_day"], duration)
    problems: List[str] = []
    if status in ("harvested", "no_crop") and phase != "late":
        problems.append(f"The calendar expects {cur['name'].lower()}, but the images show no crop canopy.")
    elif status in ("declining", "possibly_harvested") and phase == "establishment":
        problems.append("Green cover is falling while the calendar expects a young, growing crop.")
    elif status == "emerging" and adjusted > 0.45 * duration:
        problems.append(f"Green cover is still at emergence level about {days} days after sowing; the calendar expects {cur['name'].lower()}.")
    elif status in ("growing", "peak") and adjusted > duration + 20:
        problems.append("The calendar expects the crop to be harvested by now, but the canopy is still green.")
    consistency = {"agrees": not problems, "text": problems[0] if problems else
                   "The satellite green-cover curve is consistent with this stage."}

    from_farmer = stage.get("crop_basis") == "farmer_confirmed" and stage.get("sowing_date_basis") == "farmer"
    if problems:
        confidence = "Low"
    elif from_farmer and stage.get("thermal_time"):
        confidence = "High"
    elif from_farmer or stage.get("crop_basis") == "farmer_confirmed" or state.get("crop_confident"):
        confidence = "Medium"
    else:
        confidence = "Low"
    out.update(
        status="supported" if not problems else "not_confirmed", confidence=confidence, method="calendar_gdd_satellite",
        reason=("Calendar stage (PAU schedule) at temperature-adjusted days, checked against the satellite green-cover curve."
                + ("" if from_farmer else
                   f" Crop: {(stage.get('crop') or 'unknown').lower()} ({CROP_BASIS_WORDS.get(stage.get('crop_basis'), 'estimated')}). "
                   f"Sowing date: {stage.get('sowing_date') or 'unknown'} "
                   f"({SOWING_BASIS_WORDS.get(stage.get('sowing_date_basis'), 'estimated')}).")),
        current_stage=current_stage, next_stage=next_stage, expected_harvest=harvest, consistency=consistency,
        days_since_sowing=days, adjusted_days=adjusted,
        temperature_note=(f"Temperature so far makes the crop about {abs(ratio - 1) * 100:.0f}% "
                          f"{'ahead of' if ratio > 1 else 'behind'} a normal season; future dates assume the same pace."
                          if abs(ratio - 1) >= 0.03 else "The season's temperatures are close to normal so far."),
    )
    return out


# ------------------------------------------------------------------------------------------ anomalies
def _maturity_range(crop: Optional[str]) -> Optional[tuple]:
    names = APP_TO_CALENDAR.get(crop or "")
    if not names:
        return None
    try:
        wins = [w for w in sowing_windows(names) if w.get("maturity_days")]
    except DatasetUnavailable:
        return None
    if not wins:
        return None
    return min(w["maturity_days"]["min"] for w in wins), max(w["maturity_days"]["max"] for w in wins)


def _in_any_window(day: date, windows: List[Dict[str, Any]], before: int = 10, after: int = MAX_SOWING_TO_VISIBLE_DAYS) -> bool:
    for w in windows:
        for year in (day.year - 1, day.year, day.year + 1):
            try:
                start = date(year, int(w["sowing_from"][:2]), int(w["sowing_from"][3:]))
                end = date(year, int(w["sowing_to"][:2]), int(w["sowing_to"][3:]))
            except (TypeError, ValueError):
                continue
            if end < start:
                end = date(year + 1, end.month, end.day)
            if start - timedelta(days=before) <= day <= end + timedelta(days=after):
                return True
    return False


def _day(iso: Optional[str]) -> str:
    """'2026-12-03' -> '3 Dec 2026' for sentences a farmer reads."""
    d = _d(iso) if iso else None
    return f"{d.day} {d:%b %Y}" if d else "an unknown date"


def _anomaly(kind: str, title: str, on: Optional[str], observed: str, expected: str, evidence: List[str], severity: str,
             confidence: str, causes: List[str], action: str) -> Dict[str, Any]:
    return {"type": kind, "title": title, "date": on, "observed": observed, "expected": expected, "evidence": evidence,
            "severity": severity, "confidence": confidence, "possible_causes": causes, "causes_note": CAUSES_NOTE,
            "next_action": action}


def detect_anomalies(state: Dict[str, Any]) -> Dict[str, Any]:
    today: date = state["today"]
    cycles = state["cycles"]
    status = cycles.get("status")
    clean = state["clean"]
    current = cycles.get("current") or {}
    previous = cycles.get("previous") or {}
    latest = clean[-1]
    latest_day = _d(latest["date"])
    image_conf = "Medium" if (today - latest_day).days <= 10 else "Low"
    smoothed = cycles.get("smoothed") or {}
    found: List[Dict[str, Any]] = []
    checks: List[Dict[str, Any]] = []

    def check(kind: str, ran: bool, reason: str) -> None:
        checks.append({"type": kind, "checked": ran, "reason": reason})

    sowing = _d(state.get("sowing_date")) if state.get("sowing_basis") == "farmer" else None
    crop = state.get("crop")
    stage = state["stage"]

    # 1. Delayed emergence: farmer's sowing date known, no new green-up after it
    if sowing:
        since = (latest_day - sowing).days
        greenup = _d(current.get("greenup_start_date")) if current else None
        new_crop_seen = bool(current) and (greenup is None or greenup >= sowing - timedelta(days=10))
        if since >= MAX_SOWING_TO_VISIBLE_DAYS and not new_crop_seen:
            found.append(_anomaly(
                "delayed_emergence", "No crop visible yet after sowing", latest["date"],
                f"No new crop seen on the field {since} days after the sowing date you entered ({_day(sowing.isoformat())}).",
                f"A new crop usually becomes visible {VISIBLE_AFTER_SOWING_DAYS}-{MAX_SOWING_TO_VISIBLE_DAYS} days after sowing.",
                [cycles.get("status_text", ""), f"Latest clear image: {latest['date']}, NDVI {latest.get('NDVI', 0):.2f}."],
                "medium", image_conf,
                ["poor germination or crusting", "sowing date entered differs from the actual date", "heavy residue cover hiding seedlings",
                 "field not sown yet"],
                "Check germination in the field, and correct the sowing date if it is wrong."))
        check("delayed_emergence", True, f"Sowing date {sowing.isoformat()} entered; {since} days to the latest image.")
    else:
        check("delayed_emergence", False, "Needs the sowing date you enter on the farm-details form.")

    # 2. NDVI decline before the expected ripening
    if current and current.get("ongoing") and status in ("declining", "possibly_harvested", "past_peak"):
        sched = stage.get("schedule")
        adjusted = stage.get("adjusted_days")
        early = None
        if sched and adjusted is not None:
            early = adjusted < LATE_FRACTION * sched["duration_days"]
            basis = f"{crop} calendar: day {adjusted:.0f} of about {sched['duration_days']}"
        elif current.get("age_days") is not None:
            early = current["age_days"] < 75
            basis = f"crop cycle age {current['age_days']} days (crop not known)"
        if early:
            peak = current.get("peak_ndvi") or 0
            now = cycles.get("latest_smoothed_ndvi") or latest.get("NDVI") or 0
            drop = peak - now
            if drop >= 0.08:
                found.append(_anomaly(
                    "ndvi_decline", "Green cover falling early", latest["date"],
                    f"Green cover has fallen by about {drop / peak * 100 if peak else 0:.0f}% since its peak on {_day(current.get('peak_date'))}.",
                    "At this stage of the crop, green cover should still be steady or rising.",
                    [cycles.get("status_text", ""), f"Smoothed NDVI {peak:.2f} at peak, {now:.2f} now ({basis})."], "high" if drop >= 0.2 else "medium", image_conf,
                    ["water shortage", "pest or disease", "lodging", "waterlogging", "early harvest or grazing", "haze not removed by the cloud mask"],
                    "Walk the field to look for wilting, pests, lodging or harvest; compare with the water-stress result."))
        check("ndvi_decline", early is not None, "Checked against the expected ripening time." if early is not None else "Crop age unknown.")
    else:
        check("ndvi_decline", bool(current), "No falling green cover in the current crop." if current else "No current crop.")

    # 3. Moisture stress: leaf water (NDMI) falling while green cover holds
    cyc_obs = [o for o in clean if current.get("greenup_start_date") and o["date"] >= current["greenup_start_date"]
               and o.get("NDMI") is not None and o.get("NDVI") is not None]
    if current and (current.get("age_days") or 0) >= 35 and len(cyc_obs) >= 3:
        a, b = cyc_obs[-3], cyc_obs[-1]
        d_ndmi, d_ndvi = b["NDMI"] - a["NDMI"], b["NDVI"] - a["NDVI"]
        span = (_d(b["date"]) - _d(a["date"])).days
        if d_ndmi <= -0.08 and abs(d_ndvi) < 0.05 and span <= 30:
            found.append(_anomaly(
                "moisture_stress", "Leaf water falling", b["date"],
                f"Leaf water fell clearly between {_day(a['date'])} and {_day(b['date'])}, while green cover stayed the same.",
                "Leaf water stays steady in a well-watered crop.",
                [f"NDMI {a['NDMI']:.2f} on {a['date']} to {b['NDMI']:.2f} on {b['date']}; NDVI change {d_ndvi:+.2f}."], "medium" if d_ndmi <= -0.12 else "low", "Low",
                ["soil drying since the last irrigation or rain", "heat", "early senescence"],
                "Check soil moisture (or enter your last irrigation date for a water balance)."))
        check("moisture_stress", True, f"Compared the last 3 clear images ({span} days).")
    else:
        check("moisture_stress", False, "Needs a crop at least 35 days old with 3 clear images.")

    # 4. Unexpected growth: green-up outside the recommended sowing windows of Punjab's main crops
    greenup = _d(current.get("greenup_start_date")) if current else None
    if greenup:
        try:
            names = sorted({n for v in APP_TO_CALENDAR.values() for n in v} | {"Potato", "Raya (Indian mustard)", "Gobhi sarson",
                                                                              "Moong (summer)", "Sunflower", "Berseem (fodder)", "Barley"})
            wins = sowing_windows(names)
        except DatasetUnavailable:
            wins = []
        if wins:
            if not _in_any_window(greenup, wins):
                found.append(_anomaly(
                    "unexpected_growth", "Green-up outside main sowing windows", greenup.isoformat(),
                    f"A new crop started growing around {_day(greenup.isoformat())}.",
                    "That date is outside the usual sowing times of Punjab's main crops.",
                    [f"Checked against {len(wins)} PAU sowing windows of {len(names)} crops."], "low", "Low",
                    ["fodder, vegetable or other crop not covered", "weeds or volunteer plants after harvest", "re-sowing after crop failure"],
                    "Tell us the crop and sowing date so the advice uses the right crop."))
            check("unexpected_growth", True, "Green-up date compared with PAU sowing windows.")
        else:
            check("unexpected_growth", False, "Crop calendar dataset not available.")
    else:
        check("unexpected_growth", False, "Green-up date of the current crop not seen.")

    # 5-6. Early harvest / unusual duration of a completed cycle (green-up -> harvest vs PAU maturity days)
    done = previous if previous.get("harvest_date") else None
    prev_label = (state.get("previous_crop") or {}).get("label") if done else None
    prev_p = (state.get("previous_crop") or {}).get("probability") or 0
    if done and done.get("greenup_start_date") and prev_label and prev_p >= 0.8:
        rng = _maturity_range(prev_label)
        length = (_d(done["harvest_date"]) - _d(done["greenup_start_date"])).days
        if rng:
            lo, hi = rng
            if length < lo - 25:
                found.append(_anomaly(
                    "early_harvest", "Previous crop ended early", done["harvest_date"],
                    f"The last crop took about {length} days from coming up to harvest ({_day(done['greenup_start_date'])} to {_day(done['harvest_date'])}).",
                    f"{prev_label} usually takes {lo:.0f}-{hi:.0f} days.",
                    [f"Previous crop estimated as {prev_label.lower()} ({prev_p * 100:.0f}%)."], "low", "Low",
                    ["a short-duration crop or variety", "early harvest or crop loss", "green-up date estimated late"],
                    "No action needed now; tell us the previous crop if this is wrong."))
            elif length > hi + 30:
                found.append(_anomaly(
                    "unusual_duration", "Previous crop lasted unusually long", done["harvest_date"],
                    f"The last crop took about {length} days from coming up to harvest.", f"{prev_label} usually takes {lo:.0f}-{hi:.0f} days.",
                    [f"Previous crop estimated as {prev_label.lower()} ({prev_p * 100:.0f}%)."], "low", "Low",
                    ["a different or longer crop (e.g. sugarcane, fodder)", "two crops in a row not separated in the images", "weeds after harvest"],
                    "Tell us the previous crop if this is wrong."))
            check("early_harvest", True, f"Previous cycle {length} days vs PAU {lo:.0f}-{hi:.0f} days.")
            check("unusual_duration", True, f"Previous cycle {length} days vs PAU {lo:.0f}-{hi:.0f} days.")
        else:
            check("early_harvest", False, f"No PAU maturity days for {prev_label}.")
            check("unusual_duration", False, f"No PAU maturity days for {prev_label}.")
    else:
        reason = "No completed crop cycle with a known crop (probability at least 80%) in the last 240 days."
        check("early_harvest", False, reason)
        check("unusual_duration", False, reason)

    # 7. Stage delay: calendar says the canopy should be well developed, satellite says it is not
    sched = stage.get("schedule")
    if sched and stage.get("adjusted_days") is not None and current:
        adjusted = stage["adjusted_days"]
        so_far = max((v for k, v in smoothed.items() if current.get("greenup_start_date") and k >= current["greenup_start_date"]), default=None)
        if adjusted >= 0.45 * sched["duration_days"] and so_far is not None and so_far < 0.40:
            found.append(_anomaly(
                "stage_delay", "Crop behind the expected stage", latest["date"],
                "The crop's green cover is still thin for its stage.",
                f"By day {adjusted:.0f} of about {sched['duration_days']} ({stage.get('stage')}), a {(crop or 'field').lower()} crop usually covers the field well.",
                [f"Highest smoothed NDVI so far {so_far:.2f} (usually above 0.40); stage from the PAU schedule at temperature-adjusted days ({stage.get('sowing_date_basis')} sowing date)."],
                "medium", "Low" if state.get("sowing_basis") != "farmer" else image_conf,
                ["late or uneven germination", "nutrient shortage", "water shortage", "sowing date or crop entered differ from reality"],
                "Check crop stand and growth in the field."))
        check("stage_delay", True, "Canopy compared with the calendar stage.")
    else:
        check("stage_delay", False, "Needs a known crop and sowing date.")

    severity_rank = {"high": 0, "medium": 1, "low": 2}
    found.sort(key=lambda a: severity_rank[a["severity"]])
    return {"anomalies": found, "checks": checks, "count": len(found), "latest_image": latest["date"],
            "method": "Rule-based checks of the satellite crop cycle against the PAU calendar and the farmer's details; "
                      "thresholds are AgriSense rules, not validated against field visits.",
            "label": "Satellite detected"}
