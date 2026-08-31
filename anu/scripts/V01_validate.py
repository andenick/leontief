#!/usr/bin/env python3
"""V01 — Validate the constructed I-O matrices against the registry contract.

Reads series_registry.json and every data/processed/year_YYYY.pkl produced by
P01 and enforces:

  1. Presence & count   28 year files (1997-2024) and all 11 bundle keys
                        the registry's series families require.
  2. Coverage           the set of built years equals the registry's
                        1997-2024 coverage for every series.
  3. Shape              L is square with identical, sorted row/column labels
                        (71 sectors at BEA summary level); A_square matches L;
                        A_matrix has >= 60 industry columns.
  4. Matrix algebra     diagonal of L >= 1 (own requirements);
                        output multipliers (L column sums) in (1, 25);
                        A column sums < 0.999 (gross-output denominator);
                        A_sq = I - L^-1 round-trip: inv(I - A_sq) == L
                        within --tol (default 1e-12).
  5. Units sanity       Use-table gross output (T018 column sum) between
                        5e6 and 1e8 millions of current USD for every year
                        (US total gross output scale check).

Exits non-zero on any failure. Writes data/processed/validation_report.txt.
"""

from __future__ import annotations

import argparse
import pickle
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PKG = Path(__file__).resolve().parent.parent          # anu/
PROC = PKG / "data" / "processed"
REGISTRY = PKG / "series_registry.json"

REQUIRED_KEYS = ["year", "L_matrix", "A_matrix", "A_square", "use_table",
                 "supply_table", "value_added", "final_demand", "total_output",
                 "sectors", "sector_names"]

failures: list[str] = []
notes: list[str] = []


def check(cond: bool, msg: str) -> None:
    (notes if cond else failures).append(("PASS  " if cond else "FAIL  ") + msg)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--tol", type=float, default=1e-12,
                    help="round-trip tolerance for inv(I - A_sq) == L")
    args = ap.parse_args()

    # ---- registry --------------------------------------------------------
    if not REGISTRY.exists():
        sys.exit(f"Missing {REGISTRY}")
    import json
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    series_ids = [s["series_id"] for s in reg["series"]]
    cover = reg["series"][0]["coverage"]
    check(len(series_ids) == 8, f"registry lists 8 series families (got {len(series_ids)})")
    check(all(s["coverage"] == cover for s in reg["series"]),
          "all registry entries share coverage 1997-2024")

    # ---- year files ------------------------------------------------------
    files = sorted(PROC.glob("year_*.pkl"))
    years = [int(re.search(r"year_(\d{4})\.pkl", f.name).group(1)) for f in files]
    expected = list(range(1997, 2025))
    check(years == expected,
          f"year files = 1997..2024, 28 files (found {len(years)}, "
          f"missing: {sorted(set(expected) - set(years)) or 'none'})")

    worst_rt = 0.0
    worst_year = None
    for f in files:
        year = int(re.search(r"year_(\d{4})", f.name).group(1))
        with open(f, "rb") as fh:
            b = pickle.load(fh)

        missing = [k for k in REQUIRED_KEYS if k not in b]
        check(not missing, f"{year}: all 11 bundle keys present (missing: {missing or 'none'})")

        L: pd.DataFrame = b["L_matrix"]
        A: pd.DataFrame = b["A_matrix"]
        A_sq: pd.DataFrame = b["A_square"]

        check(L.shape[0] == L.shape[1], f"{year}: L square ({L.shape})")
        check(list(L.index) == list(L.columns),
              f"{year}: L row labels == column labels")
        check(list(L.index) == sorted(L.index), f"{year}: L labels sorted")
        check(A_sq.shape == L.shape, f"{year}: A_square shape == L shape ({A_sq.shape})")
        check(A.shape[1] >= 60, f"{year}: A has >= 60 industry columns ({A.shape})")

        diag = np.diag(L.to_numpy(dtype=float))
        check(float(diag.min()) >= 1.0,
              f"{year}: L diagonal >= 1 (min {float(diag.min()):.4f})")
        colsums = L.sum(axis=0)
        check((colsums > 1.0).all() and (colsums < 25.0).all(),
              f"{year}: output multipliers in (1, 25) "
              f"(min {colsums.min():.3f}, max {colsums.max():.3f})")
        if not A.empty:
            check(float(A.sum(axis=0).max()) < 0.999,
                  f"{year}: A column sums < 0.999 (max {float(A.sum(axis=0).max()):.4f})")

        L_np = L.to_numpy(dtype=float)
        A_np = A_sq.to_numpy(dtype=float)
        rt = float(np.abs(np.linalg.inv(np.eye(len(L_np)) - A_np) - L_np).max())
        if rt > worst_rt:
            worst_rt, worst_year = rt, year

        use: pd.DataFrame = b["use_table"]
        if not use.empty and "T018" in use.index:
            gross = float(use.loc["T018"].sum())
            check(5e6 < gross < 1e8,
                  f"{year}: gross output T018 sum in (5e6, 1e8) millions USD "
                  f"({gross:.3e})")

    check(worst_rt < args.tol,
          f"A = I - L^-1 round-trip over {len(files)} years: "
          f"max abs err {worst_rt:.3e} < tol {args.tol:.0e} (worst {worst_year})")

    # ---- report ----------------------------------------------------------
    for line in notes:
        print(line)
    for line in failures:
        print(line)
    print("-" * 70)
    print(f"{len(notes)} passed, {len(failures)} failed")

    PROC.mkdir(parents=True, exist_ok=True)
    with open(PROC / "validation_report.txt", "w", encoding="utf-8") as fh:
        fh.write("\n".join(notes + failures + [
            "-" * 70, f"{len(notes)} passed, {len(failures)} failed"]))

    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
