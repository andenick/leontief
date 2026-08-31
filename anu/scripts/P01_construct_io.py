#!/usr/bin/env python3
"""P01 — Parse raw BEA I-O JSON into annual matrix pickles.

For every year with the three raw JSONs present in data/raw/bea/ (output of
L01), construct the standardized annual data bundle and write it to
data/processed/year_YYYY.pkl with keys:

    year, L_matrix, A_matrix, A_square, use_table, supply_table,
    value_added, final_demand, total_output, sectors, sector_names

Construction rules (all documented in dpr/D02_bea_io_matrices_dpr.md):

  L_matrix   BEA-published Total Requirements IxI (the Leontief inverse),
             pivoted from long format; BEA total rows/columns (T0xx) dropped;
             rows/columns intersected to a square, sorted industry matrix.
  A_matrix   commodity x industry direct requirements: a_ij = z_ij / x_j with
             x_j = Use row T018 "Total industry output" (GROSS output).
             NEVER the positional first T-row: BEA T-codes sort alphabetically
             ('T005' < 'T018' < 'T0OSUB' ...), so positional selection grabs
             T005 = total INTERMEDIATE inputs and silently produces a matrix
             whose columns sum to ~1. A column-sum sentinel (< 0.999) guards
             this at construction time.
  A_square   industry x industry direct requirements, recovered exactly from
             BEA's own inverse: A_sq = I - inv(L).
  use/supply full pivoted Use / Supply tables, nothing dropped.
  value_added, final_demand, total_output
             extracted sub-blocks of the Use table (V-rows, F-columns, T018).

Usage:
    python scripts/P01_construct_io.py            # all years found in data/raw
    python scripts/P01_construct_io.py --start 2010 --end 2024
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PKG = Path(__file__).resolve().parent.parent          # anu/
RAW_DIR = PKG / "data" / "raw" / "bea"
OUT_DIR = PKG / "data" / "processed"

# BEA Use-table row codes this script reasons about explicitly.
GROSS_OUTPUT_ROW = "T018"      # Total industry output (the denominator x_j)
INTERMEDIATE_ROW = "T005"      # Total intermediate inputs (NOT the denominator)
VA_BASIC_ROW = "VABAS"         # Value added at basic prices


def load_rows(filepath: Path) -> list[dict]:
    with open(filepath, encoding="utf-8") as f:
        raw = json.load(f)
    try:
        return raw["BEAAPI"]["Results"][0]["Data"]
    except (KeyError, IndexError, TypeError):
        return []


def pivot_matrix(rows: list[dict]) -> tuple[pd.DataFrame, dict]:
    """Pivot long-format BEA rows into a matrix; also return code->name map."""
    df = pd.DataFrame(rows)
    if df.empty:
        return pd.DataFrame(), {}

    df["DataValue"] = pd.to_numeric(
        df["DataValue"].astype(str).str.replace(",", "").str.strip(),
        errors="coerce",
    )

    name_map: dict = {}
    for _, r in df.iterrows():
        if r.get("RowCode") and r.get("RowDescr"):
            name_map[str(r["RowCode"])] = r["RowDescr"]
        if r.get("ColCode") and r.get("ColDescr"):
            name_map[str(r["ColCode"])] = r["ColDescr"]

    df = df[df["RowCode"].astype(str).str.strip().astype(bool)
            & df["ColCode"].astype(str).str.strip().astype(bool)]
    matrix = df.pivot_table(index="RowCode", columns="ColCode",
                            values="DataValue", aggfunc="first")
    return matrix, name_map


def parse_requirements(filepath: Path) -> tuple[pd.DataFrame, dict]:
    """Total Requirements JSON -> square Leontief inverse L (sectors x sectors)."""
    rows = load_rows(filepath)
    if not rows:
        return pd.DataFrame(), {}
    matrix, name_map = pivot_matrix(rows)
    industry_rows = [r for r in matrix.index if r and not str(r).startswith("T0")]
    industry_cols = [c for c in matrix.columns if c and not str(c).startswith("T0")]
    common = sorted(set(industry_rows) & set(industry_cols))
    return matrix.loc[common, common].fillna(0), name_map


def derive_from_use(use: pd.DataFrame):
    """Split the Use table into (A, VA, FD, total_output)."""
    if use.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame(), pd.Series(dtype=float)

    all_rows = use.index.tolist()
    all_cols = use.columns.tolist()

    industry_cols = [c for c in all_cols if c and not str(c).startswith(("F", "T"))]
    fd_cols = [c for c in all_cols if str(c).startswith("F")]
    industry_rows = [r for r in all_rows if r and not str(r).startswith(("V", "T", "F"))]
    va_rows = [r for r in all_rows if str(r).startswith("V")]

    Z = use.loc[industry_rows, industry_cols].fillna(0)
    va = use.loc[va_rows, industry_cols].fillna(0) if va_rows else pd.DataFrame()
    fd = use.loc[industry_rows, fd_cols].fillna(0) if fd_cols else pd.DataFrame()

    # Denominator: name the code, never a position.
    if GROSS_OUTPUT_ROW in all_rows:
        total_output = use.loc[GROSS_OUTPUT_ROW, industry_cols].fillna(0)
    elif INTERMEDIATE_ROW in all_rows and VA_BASIC_ROW in all_rows:
        print(f"  [warn] {GROSS_OUTPUT_ROW} absent — falling back to identity "
              f"{INTERMEDIATE_ROW} + {VA_BASIC_ROW}")
        total_output = (use.loc[INTERMEDIATE_ROW, industry_cols].fillna(0)
                        + use.loc[VA_BASIC_ROW, industry_cols].fillna(0))
    else:
        raise ValueError(
            f"Cannot determine gross output: neither {GROSS_OUTPUT_ROW!r} nor "
            f"({INTERMEDIATE_ROW!r} + {VA_BASIC_ROW!r}) present. Refusing to "
            f"guess a denominator."
        )

    total_safe = total_output.replace(0, np.nan)
    A = Z.div(total_safe, axis=1).fillna(0)

    max_colsum = float(A.sum(axis=0).max())
    if max_colsum >= 0.999:
        raise ValueError(
            f"A column sums reach {max_colsum:.6f} (>= 0.999) — signature of "
            f"dividing by {INTERMEDIATE_ROW} instead of {GROSS_OUTPUT_ROW}. "
            f"Refusing to emit a mis-normalised A."
        )
    return A, va, fd, total_output


def derive_a_square(L: pd.DataFrame) -> pd.DataFrame:
    """A_sq = I - inv(L), with L's own labels."""
    if L is None or L.empty:
        return pd.DataFrame()
    if list(L.index) != list(L.columns):
        raise ValueError("L is not square/aligned; A = I - L^-1 undefined.")
    n = L.shape[0]
    A_sq = np.eye(n) - np.linalg.inv(L.to_numpy(dtype=float))
    return pd.DataFrame(A_sq, index=L.index.copy(), columns=L.columns.copy())


def construct_year(year: int) -> dict | None:
    req_file = RAW_DIR / f"Total_Requirements_IxI_Summary_{year}.json"
    if not req_file.exists():
        return None
    L, name_map = parse_requirements(req_file)
    if L.empty:
        return None

    use_file = RAW_DIR / f"Use_of_Commodities_Summary_{year}.json"
    use = va = fd = pd.DataFrame()
    total_output = pd.Series(dtype=float)
    A = pd.DataFrame()
    if use_file.exists():
        use, use_names = pivot_matrix(load_rows(use_file))
        name_map.update(use_names)
        A, va, fd, total_output = derive_from_use(use)

    supply_file = RAW_DIR / f"Supply_of_Commodities_Summary_{year}.json"
    supply = pd.DataFrame()
    if supply_file.exists():
        supply, supply_names = pivot_matrix(load_rows(supply_file))
        name_map.update(supply_names)

    return {
        "year": year,
        "L_matrix": L,
        "A_matrix": A,
        "A_square": derive_a_square(L),
        "use_table": use,
        "supply_table": supply,
        "value_added": va,
        "final_demand": fd,
        "total_output": total_output,
        "sectors": sorted(L.index.tolist()),
        "sector_names": name_map,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="Parse BEA I-O JSON into annual pickles.")
    ap.add_argument("--start", type=int, default=1997)
    ap.add_argument("--end", type=int, default=2024)
    args = ap.parse_args()

    if not RAW_DIR.exists():
        sys.exit(f"No raw data at {RAW_DIR}. Run scripts/L01_fetch_bea.py first "
                 f"(needs BEA_API_KEY, free: https://apps.bea.gov/api/signup/).")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    built = 0
    for year in range(args.start, args.end + 1):
        bundle = construct_year(year)
        if bundle is None:
            print(f"  {year}: missing raw JSON — skipped")
            continue
        with open(OUT_DIR / f"year_{year}.pkl", "wb") as f:
            pickle.dump(bundle, f)
        built += 1
        print(f"  {year}: L {bundle['L_matrix'].shape[0]}x{bundle['L_matrix'].shape[1]}, "
              f"A {bundle['A_matrix'].shape}, "
              f"Use {bundle['use_table'].shape}, "
              f"VA {bundle['value_added'].shape}, FD {bundle['final_demand'].shape}")

    if built == 0:
        sys.exit("No years constructed — nothing in data/raw/bea matches the range.")
    print(f"Built {built} year pickles -> {OUT_DIR}")
    print("Next: python scripts/V01_validate.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
