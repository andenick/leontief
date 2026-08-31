# Reproducing the Leontief Site Data

This `anu/` directory is a self-contained Anu replication package for the
site's core data: the annual U.S. input-output matrices (71-sector BEA
summary level, 1997–2024) — Leontief inverse, direct requirements, Use and
Supply tables, value added, final demand, and total output.

## Prerequisites

- Python 3.10+
- `pip install -r ../requirements.txt`  (numpy, pandas)
- A **free BEA API key**: register at <https://apps.bea.gov/api/signup/>,
  then `set BEA_API_KEY=yourkey` (Windows) / `export BEA_API_KEY=yourkey` (bash).
  The BEA API rejects keyless requests.

## Quick start

```bash
cd anu/
python scripts/L01_fetch_bea.py      # 84 API calls (~1 min): raw JSON -> data/raw/bea/
python scripts/P01_construct_io.py   # raw JSON -> data/processed/year_YYYY.pkl (28 files)
python scripts/V01_validate.py       # contract + algebra gates; non-zero exit on failure
```

or `make all` from `anu/`.

Useful variants:

```bash
python scripts/L01_fetch_bea.py --dry-run          # show the 84 request URLs, fetch nothing
python scripts/L01_fetch_bea.py --years 2024       # subset of years
python scripts/L01_fetch_bea.py --force            # refetch (vintage refresh)
python scripts/P01_construct_io.py --start 2010 --end 2024
python scripts/V01_validate.py --tol 1e-10         # loosen the round-trip gate
```

## What you get

`data/processed/year_YYYY.pkl` for each year 1997–2024, each a dict with
keys `year, L_matrix, A_matrix, A_square, use_table, supply_table,
value_added, final_demand, total_output, sectors, sector_names` — the exact
bundle the site's webapp cache (`webapp/data_pipeline/build_cache.py`) is
built from, matching the `series_registry.json` contract (8 series families,
all annual, units: millions of current USD for nominal tables, ratios for
coefficient matrices).

## API keys

- **Required**: `BEA_API_KEY` (free). Only needed by L01; P01/V01 run fully
  offline once the raw JSON is fetched.
- No other credentials, no paid sources, no scraped content.

## Provenance

- `series_registry.json` — the canonical data contract (8 series families)
- `dpr/D01_bea_input_output_dpr.md` — source DPR (BEA API: tables, units, license, vintages)
- `dpr/D02_bea_io_matrices_dpr.md` — construction DPR (parse rules, the T018
  denominator rule and its defect history, validation gates)

## Honest scope note

This package reproduces the **core I-O data construction** (fetch → parse →
construct → validate). The live site additionally derives analytical series
(output multipliers, labor share, network topology, …) from these matrices
via `Technical/src/` analysis scripts and serves a Parquet cache built by
`webapp/data_pipeline/`. Those steps are deterministic consumers of the
matrices this package produces; they are outside this package's contract.

## Why the Leontief inverse is "parsed, not computed"

BEA **publishes** the Total Requirements (industry × industry) table — that
*is* the Leontief inverse. Computing it yourself from Use/Supply requires
squaring assumptions (commodity×industry → industry×industry) that BEA makes
for you under its own definitions. This package takes BEA's published L as
authoritative (series D001) and instead *recovers* the implied direct
requirements exactly: `A_sq = I − L⁻¹` (series D003), which round-trips to L
at machine precision (V01 gate, 1e-12).
