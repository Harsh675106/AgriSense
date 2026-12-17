"""Validate the Punjab CSVs and write backend/data/data_quality_report.json + DATA_QUALITY_SUMMARY.md.

Usage (from backend/):
    python -m data_processing.validate_csv            # validate + check source URLs over the network
    python -m data_processing.validate_csv --offline  # skip the URL checks
Exit code 1 if any file fails (has invalid records or a broken primary key).
"""
from __future__ import annotations

import json
import re
import sys
from collections import Counter
from datetime import date
from typing import Any, Dict, List

from data_processing import datasets_dir
from data_processing.agricultural_data_validator import SCHEMAS, STATE_WIDE, Schema, validate_row
from data_processing.data_cleaning import read_csv
from data_processing.district_mapping import DISTRICTS, canonical_district, is_district
from data_processing.duplicate_detection import duplicate_keys, duplicate_natural_keys, identical_rows
from data_processing.missing_value_analysis import fully_empty_columns, missing_by_column, overall_missing_pct
from data_processing.source_tracking import write_registry

# Why a file is below the 10,000-record target (shown when it is). Counts are filled in at run time.
TARGET_NOTES = {
    "punjab_crop_growth_calendar.csv": (
        "PAU publishes state-wide recommendations: {n} records = every published variety sowing window x growth stage. "
        "Repeating them per district would invent district differences that PAU does not publish, so it was not done."),
    "punjab_district_crop_statistics.csv": (
        "{n} records = every district x year x season x crop figure published in DES/UPAg APY for 1997-98 to 2024-25. "
        "There are no more official district APY figures; potato, vegetables, fruits and fodder are not in APY."),
    "crop_ground_truth.csv": (
        "Only {n} genuine farmer-entered record(s) exist in the AgriSense database, and none is field-verified. "
        "No open, verified Punjab field-level crop dataset was found; synthetic records were not created."),
    "crop_satellite_thresholds.csv": (
        "{n} records = sample plot x crop cycle x growth stage from real Sentinel-2 images. More plots would add more records; "
        "crop labels exist only where official statistics make one crop dominant."),
    "crop_prediction_history.csv": (
        "{n} records = sample plot x clear Sentinel-2 image in the latest 240-day window, processed by the AgriSense pipeline."),
}


def _years(values: List[str]) -> List[int]:
    out = []
    for v in values:
        out += [int(y) for y in re.findall(r"(?<!\d)(19\d\d|20\d\d)(?!\d)", v or "")]
    return out


def validate_file(schema: Schema) -> Dict[str, Any]:
    path = datasets_dir() / schema.file
    if not path.exists():
        return {"file": schema.file, "exists": False, "validation_status": "missing"}
    rows = read_csv(path)
    header = list(rows[0].keys()) if rows else read_csv_header(path)
    missing_cols = [c for c in schema.columns if c not in header]
    issues_by_row = [validate_row(schema, r) for r in rows]
    invalid = sum(1 for iss in issues_by_row if any(level == "error" for level, _ in iss))
    warned = sum(1 for iss in issues_by_row if iss and not any(level == "error" for level, _ in iss))
    messages = Counter(re.sub(r"=.*? (outside|is not)", r" \1", m) if "=" in m else m
                       for iss in issues_by_row for level, m in iss if level == "error")
    warnings = Counter(m.split(" (")[0] for iss in issues_by_row for level, m in iss if level == "warning")
    dup_pk = duplicate_keys(rows, schema.primary_key)
    identical = identical_rows(rows, ignore=(schema.primary_key, "record_id", "prediction_id"))
    natural = duplicate_natural_keys(rows, [c for c in schema.natural_key if c in header])
    districts = set()
    state_wide = 0
    for r in rows:
        d = r.get(schema.district_column or "", "")
        if d in STATE_WIDE:
            state_wide += 1
        elif is_district(d):
            districts.add(canonical_district(d))
    years = _years([r.get(schema.year_column, "") for r in rows]) if schema.year_column else []
    name_col = schema.provenance[0]
    status = "pass"
    if missing_cols or dup_pk or invalid:
        status = "fail"
    elif warned or identical or natural:
        status = "pass_with_warnings"
    n = len(rows)
    report = {
        "file": schema.file,
        "exists": True,
        "total_records": n,
        "unique_records": n - identical,
        "duplicate_records": {"identical_rows_except_id": identical, "repeated_natural_key": natural,
                              "natural_key": list(schema.natural_key), "duplicate_primary_keys": len(dup_pk)},
        "missing_required_columns": missing_cols,
        "missing_value_percentage": overall_missing_pct(rows, list(header)),
        "missing_value_percentage_by_column": missing_by_column(rows, list(header)),
        "fully_empty_columns": fully_empty_columns(rows, list(header)),
        "invalid_records": invalid,
        "records_with_warnings_only": warned,
        "top_errors": messages.most_common(10),
        "top_warnings": warnings.most_common(10),
        "source_coverage": dict(Counter(r.get(name_col, "") for r in rows).most_common()),
        "district_coverage": {"districts_present": len(districts), "of": len(DISTRICTS),
                              "missing": sorted(set(DISTRICTS) - districts), "state_wide_records": state_wide},
        "year_coverage": {"first": min(years), "last": max(years)} if years else None,
        "data_types": dict(Counter(r.get("data_type", "") for r in rows)),
        "target_records": schema.target_records,
        "target_met": n >= schema.target_records,
        "validation_status": status,
    }
    if n < schema.target_records:
        report["target_note"] = TARGET_NOTES.get(schema.file, "Below target: see README.md").format(n=n)
    return report


def read_csv_header(path) -> List[str]:
    with path.open(encoding="utf-8-sig") as fh:
        return fh.readline().strip().split(",")


def check_urls(reports: List[Dict[str, Any]]) -> Dict[str, Any]:
    import requests
    urls = set()
    for schema in SCHEMAS.values():
        path = datasets_dir() / schema.file
        if path.exists():
            for r in read_csv(path):
                for u in (r.get(schema.provenance[1]) or "").split(" ; "):
                    if u.strip().startswith("http"):
                        urls.add(u.strip())
    out = {}
    for u in sorted(urls):
        try:
            resp = requests.get(u, timeout=30, stream=True, headers={"User-Agent": "AgriSense-data-validator"})
            out[u] = {"status": resp.status_code, "reachable": resp.status_code < 400}
            resp.close()
        except Exception as exc:  # noqa: BLE001
            out[u] = {"status": None, "reachable": False, "error": type(exc).__name__}
    return out


def summary_markdown(report: Dict[str, Any]) -> str:
    lines = [f"# Data quality summary ({report['generated']})", "",
             "Generated by `python -m data_processing.validate_csv` from `backend/`. Full details: `data_quality_report.json`.", "",
             "| File | Records | Target met | Invalid | Duplicates | Missing cells | Districts | Years | Status |",
             "|---|---:|---|---:|---:|---:|---|---|---|"]
    for f in report["files"]:
        if not f.get("exists"):
            lines.append(f"| {f['file']} | - | - | - | - | - | - | - | missing |")
            continue
        d = f["duplicate_records"]
        years = f"{f['year_coverage']['first']}-{f['year_coverage']['last']}" if f["year_coverage"] else "-"
        dist = f"{f['district_coverage']['districts_present']}/23" + (" + state-wide" if f["district_coverage"]["state_wide_records"] else "")
        lines.append(f"| {f['file']} | {f['total_records']:,} | {'yes' if f['target_met'] else 'no'} | {f['invalid_records']} | "
                     f"{d['identical_rows_except_id'] + d['repeated_natural_key']} | {f['missing_value_percentage']}% | {dist} | {years} | {f['validation_status']} |")
    lines += ["", "## Notes per file", ""]
    for f in report["files"]:
        if not f.get("exists"):
            continue
        lines.append(f"### {f['file']}")
        if f.get("target_note"):
            lines.append(f"- Below the 10,000 target: {f['target_note']}")
        if f["fully_empty_columns"]:
            lines.append(f"- Columns with no data in the sources (kept empty, never filled with defaults): {', '.join(f['fully_empty_columns'])}")
        if f["top_errors"]:
            lines.append("- Errors: " + "; ".join(f"{m} (x{c})" for m, c in f["top_errors"]))
        if f["top_warnings"]:
            lines.append("- Warnings: " + "; ".join(f"{m} (x{c})" for m, c in f["top_warnings"]))
        if f["district_coverage"]["missing"]:
            lines.append(f"- Districts without own records: {', '.join(f['district_coverage']['missing'])}")
        lines.append("")
    if report.get("url_checks"):
        bad = [u for u, r in report["url_checks"].items() if not r["reachable"]]
        lines.append(f"## Source URLs\n\n{len(report['url_checks'])} distinct URLs checked; {len(bad)} unreachable from this machine"
                     + (": " + ", ".join(bad) if bad else "") + ".")
    return "\n".join(lines) + "\n"


def main() -> int:
    offline = "--offline" in sys.argv
    files = [validate_file(s) for s in SCHEMAS.values()]
    report = {"generated": date.today().isoformat(), "datasets_dir": "backend/data", "files": files}
    if not offline:
        report["url_checks"] = check_urls(files)
    base = datasets_dir()
    (base / "data_quality_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (base / "DATA_QUALITY_SUMMARY.md").write_text(summary_markdown(report), encoding="utf-8")
    write_registry([s.file for s in SCHEMAS.values()])
    for f in files:
        print(f"{f['file']:42s} {f.get('total_records', 0):>7,} records  {f['validation_status']}")
    return 1 if any(f.get("validation_status") == "fail" for f in files) else 0


if __name__ == "__main__":
    sys.exit(main())
