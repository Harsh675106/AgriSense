"""Download district-level APY for Punjab from UPAg (Unified Portal for Agricultural
Statistics, Department of Agriculture & Farmers Welfare).

Report: "Complete APY Dataset (District Level)"
  https://www.upag.gov.in/dash-reports/desdistrictwisecompletedatasetreport
The report is a Plotly Dash app (dash.upag.gov.in); this script calls the same public
callback the page uses, with unit "Actual" (hectares, tonnes, kg/ha), and keeps only
Punjab rows. One request per (year, crop category).

Usage (from backend/):
    python scripts/punjab_crop_stats/fetch_upag_apy.py data/sources/punjab_apy/upag 2022,2023,2024
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time

DASH_URL = "https://dash.upag.gov.in/_dash-update-component"
CATEGORIES = ["Food Grains", "Oilseeds", "Commercial Crops"]


def main() -> None:
    out = pathlib.Path(sys.argv[1])
    years = sys.argv[2].split(",")
    out.mkdir(parents=True, exist_ok=True)
    for year in years:
        for category in CATEGORIES:
            target = out / f"upag_{year}_{category.replace(' ', '_')}.json"
            if target.exists():
                continue
            filters = {
                "checkbox": False, "cropcategory": [category], "crop": ["All"],
                "fromyear": year, "toyear": year, "uom": "Actual",
                "metric": ["Area", "Production", "Yield"], "pmddky": False,
            }
            outputs = [
                {"id": "ddcd-reports-data-store", "property": "data"},
                {"id": "ddcd-report-suffix-title", "property": "children"},
                {"id": "ddcd-report-notification3", "property": "children"},
                {"id": "ddcd-report-notification1", "property": "children"},
                {"id": "ddcd-report-notification2", "property": "children"},
            ]
            body = {
                "output": "..ddcd-reports-data-store.data...ddcd-report-suffix-title.children...ddcd-report-notification3.children...ddcd-report-notification1.children...ddcd-report-notification2.children..",
                "outputs": outputs,
                "inputs": [{"id": "ddcd-report-filters-store", "property": "data", "value": filters}],
                "changedPropIds": ["ddcd-report-filters-store.data"],
                "state": [{"id": "url", "property": "search", "value": "?stateID=0&"}],
            }
            response = None
            for attempt in range(3):
                proc = subprocess.run(
                    ["curl", "-sS", "-m", "120", "-A", "Mozilla/5.0", "-H", "Content-Type: application/json",
                     "-X", "POST", "--data-binary", "@-", DASH_URL],
                    input=json.dumps(body), capture_output=True, text=True,
                )
                try:
                    response = json.loads(proc.stdout)["response"]
                    break
                except (json.JSONDecodeError, KeyError):
                    print(f"{year} {category}: attempt {attempt} failed: {proc.stdout[:120]!r}", flush=True)
                    time.sleep(15)
            if response is None:
                continue
            rows = response["ddcd-reports-data-store"]["data"]
            punjab = [r for r in rows if r.get("State") == "Punjab"]
            meta = {k: v["children"] for k, v in response.items() if k != "ddcd-reports-data-store"}
            target.write_text(json.dumps({"meta": meta, "rows": punjab}))
            print(f"{year} {category}: {len(punjab)} Punjab rows of {len(rows)}", flush=True)
            time.sleep(2)


if __name__ == "__main__":
    main()
