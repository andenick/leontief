#!/usr/bin/env python3
"""L01 — Fetch BEA Input-Output tables (1997-2024) from the BEA API.

Downloads the three summary-level annual I-O tables the site is built on:

    TableID 61  : Total Requirements, industry x industry  (the Leontief inverse)
    TableID 259 : Use of Commodities
    TableID 262 : Supply of Commodities

for every year 1997..2024, and stores each raw JSON response under
data/raw/bea/. Idempotent: an existing file is never re-downloaded
(use --force to override).

API key (free): register at https://apps.bea.gov/api/signup/ and set the
BEA_API_KEY environment variable. The BEA API rejects keyless requests.

Usage:
    export BEA_API_KEY=...          # Windows: set BEA_API_KEY=...
    python scripts/L01_fetch_bea.py                 # full run (84 requests)
    python scripts/L01_fetch_bea.py --years 2024    # subset of years
    python scripts/L01_fetch_bea.py --dry-run       # print URLs, fetch nothing

Rate limiting: 0.5 s between requests. BEA's documented throttle is
100 requests / minute with a key; this script stays far below it.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE_URL = "https://apps.bea.gov/api/data"
USER_AGENT = "leontief-anu/1.0"

# I-O Table IDs (verified via the API's GetParameterValues for DatasetName=InputOutput).
IO_TABLES = {
    61:  "Total_Requirements_IxI_Summary",
    259: "Use_of_Commodities_Summary",
    262: "Supply_of_Commodities_Summary",
}

YEARS_DEFAULT = list(range(1997, 2025))
RATE_LIMIT_S = 0.5
RETRIES = 3

PKG = Path(__file__).resolve().parent.parent          # anu/
RAW_DIR = PKG / "data" / "raw" / "bea"


def api_request(params: dict, api_key: str) -> dict:
    """One BEA API GET with retry on transport errors."""
    p = dict(params)
    p["UserID"] = api_key
    p["ResultFormat"] = "JSON"
    query = "&".join(f"{k}={v}" for k, v in p.items())
    url = f"{BASE_URL}?{query}"

    last_err = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=90) as resp:
                payload = json.loads(resp.read().decode())
            # BEA signals errors inside a 200 response.
            err = payload.get("BEAAPI", {}).get("Results", {})
            if isinstance(err, dict) and "Error" in err:
                e = err["Error"]
                raise RuntimeError(
                    f"BEA API error {e.get('APIErrorCode')}: "
                    f"{e.get('APIErrorDescription')}"
                )
            return payload
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            last_err = e
            time.sleep(2 * attempt)
    raise RuntimeError(f"Request failed after {RETRIES} attempts: {url} ({last_err})")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--years", nargs="*", type=int, default=None,
                    help="subset of years (default: 1997-2024, all)")
    ap.add_argument("--tables", nargs="*", type=int, default=None,
                    help="subset of BEA table IDs (default: 61 259 262)")
    ap.add_argument("--force", action="store_true",
                    help="re-download even if the JSON already exists")
    ap.add_argument("--dry-run", action="store_true",
                    help="print the request URLs and exit without fetching")
    args = ap.parse_args()

    years = args.years or YEARS_DEFAULT
    table_ids = args.tables or list(IO_TABLES)
    for y in years:
        if not (1997 <= y <= 2024):
            sys.exit(f"Year {y} outside BEA annual I-O coverage 1997-2024.")
    for t in table_ids:
        if t not in IO_TABLES:
            sys.exit(f"Unknown TableID {t}; known: {sorted(IO_TABLES)}")

    api_key = os.environ.get("BEA_API_KEY", "").strip()
    if args.dry_run:
        api_key = api_key or "<BEA_API_KEY>"
    elif not api_key:
        sys.exit(
            "BEA_API_KEY is not set.\n"
            "Register for a free key at https://apps.bea.gov/api/signup/ and:\n"
            "  Windows:  set BEA_API_KEY=yourkey\n"
            "  bash:     export BEA_API_KEY=yourkey"
        )

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    n_planned = n_fetch = n_skip = 0

    for table_id in table_ids:
        tname = IO_TABLES[table_id]
        for year in years:
            out = RAW_DIR / f"{tname}_{year}.json"
            n_planned += 1
            if args.dry_run:
                print(f"[dry-run] TableID={table_id} {tname} {year} -> {out.name}")
                continue
            if out.exists() and not args.force:
                n_skip += 1
                continue
            payload = api_request(
                {"method": "GetData", "DatasetName": "InputOutput",
                 "TableID": str(table_id), "Year": str(year)},
                api_key,
            )
            rows = payload.get("BEAAPI", {}).get("Results", [{}])[0].get("Data", [])
            if not rows:
                sys.exit(f"Empty response for {tname} {year} — refusing to write an empty file.")
            with open(out, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False)
            n_fetch += 1
            print(f"  {tname} {year}: {len(rows)} rows")
            time.sleep(RATE_LIMIT_S)

    if args.dry_run:
        print(f"[dry-run] {n_planned} requests planned. Get a key: https://apps.bea.gov/api/signup/")
        return 0
    print(f"Done: {n_fetch} downloaded, {n_skip} already present, "
          f"{n_planned - n_fetch - n_skip} failed -> {RAW_DIR}")
    return 0 if (n_fetch + n_skip) == n_planned else 1


if __name__ == "__main__":
    sys.exit(main())
