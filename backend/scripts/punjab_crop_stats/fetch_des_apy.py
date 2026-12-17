"""Download district-level Area-Production-Yield (APY) tables for Punjab from the
Directorate of Economics & Statistics (DES), Ministry of Agriculture & Farmers Welfare.

Source page: https://data.desagri.gov.in/website/crops-apy-report-web
(report "Area, Production & Yield (APY) Statistics", format "Horizontal Crop and Vertical Year").

One request per crop, all Punjab districts, all seasons. Each response is saved as raw HTML
so the dataset can be rebuilt without re-downloading (see build_punjab_crop_dataset.py).

Usage (from backend/):
    python scripts/punjab_crop_stats/fetch_des_apy.py data/sources/punjab_apy/des 2013 2022

Uses the system `curl` because data.desagri.gov.in serves an incomplete TLS chain that
python.org Python rejects. The DES portal only had district data up to 2022-23 when this
was written (Nov 2026); later years come from UPAg (fetch_upag_apy.py).
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time

BASE = "https://data.desagri.gov.in"
PUNJAB_STATE_CODE = "3"
UA = "Mozilla/5.0"


def main() -> None:
    out = pathlib.Path(sys.argv[1])
    start, end = sys.argv[2], sys.argv[3]
    out.mkdir(parents=True, exist_ok=True)
    jar = out / ".cookies.txt"

    def curl(args: list[str]) -> str:
        cmd = ["curl", "-sS", "-m", "420", "-A", UA, "-c", str(jar), "-b", str(jar)] + args
        if os.name == "nt":
            # Windows curl (schannel) refuses when the CA's revocation server is offline; the chain is still verified.
            cmd.insert(1, "--ssl-no-revoke")
        return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout

    page = curl([f"{BASE}/website/crops-apy-report-web"])
    token = re.search(r'id="hdnrltoken" name="_token" value="([^"]+)"', page).group(1)
    crop_select = page.split('id="fltrcrops"')[1].split("</select>")[0]
    crops = dict(re.findall(r'<option value="(\d+)"\s*>([^<]+)</option>', crop_select))
    districts = json.loads(curl([
        "-X", "POST", "--data",
        f"type=getsubBycode&codetype=fltrstates&code={PUNJAB_STATE_CODE}&page=report&_token={token}",
        f"{BASE}/postReq",
    ]))["dtlist"]
    (out / "crops.json").write_text(json.dumps(crops, indent=1))
    (out / "districts.json").write_text(json.dumps(districts, indent=1))

    for crop_id, crop_name in crops.items():
        target = out / f"crop_{crop_id}.html"
        if target.exists():
            continue
        form = [("reportformat", "horizontal_crop_vertical_year"), ("fltrstates[]", PUNJAB_STATE_CODE)]
        form += [("fltrdistricts[]", str(d["districtcode"])) for d in districts]
        form += [("fltrcrops[]", crop_id)] + [("fltrseason[]", s) for s in "KRAWSY"]
        form += [("fltrstartyear", start), ("fltrendyear", end), ("fltrrptformat", "scrview"), ("_token", token)]
        args = ["-X", "POST"]
        for key, value in form:
            args += ["--data-urlencode", f"{key}={value}"]
        html = None
        for attempt in range(3):
            try:
                html = curl(args + [f"{BASE}/report/crop/horizontal_crop_vertical_year"])
                break
            except subprocess.CalledProcessError as exc:
                print(f"{crop_id} {crop_name.strip()}: attempt {attempt} failed (curl rc {exc.returncode})", flush=True)
                time.sleep(10)
        if html is None:
            continue
        target.write_text(html)
        rows = len(re.findall(r"\d{4} - \d{4}", html))
        print(f"{crop_id} {crop_name.strip()}: {rows} district-year rows", flush=True)
        time.sleep(1.0)
    jar.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
