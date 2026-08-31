# D02: I-O Matrix Construction — Data Provenance Record

## What this covers

How the raw BEA JSON (D01) becomes the eight constructed series families of
`series_registry.json`: the Leontief inverse, the two direct-requirements
matrices, the Use and Supply tables, and the value-added / final-demand /
total-output extracts. Executed by `scripts/P01_construct_io.py`.

## Construction method

Per year y ∈ {1997, …, 2024}:

1. **L (Leontief inverse)** — pivot the Total Requirements JSON
   (`TableID=61`) to a matrix; drop BEA total rows/columns (codes `T0xx`);
   intersect row and column industry codes; sort; fill NaN with 0. Result: a
   square 71×71 matrix at summary level. **L is BEA's published Total
   Requirements table — it is parsed here, not computed.**

2. **Use / Supply tables** — pivot `TableID=259` / `TableID=262` as-is. No
   rows, columns or totals are dropped: the full tables (including `V`-rows,
   `F`-columns and `T`-rows) are retained.

3. **Value added / final demand / total output** — extracted sub-blocks of the
   Use table:
   - `value_added` = rows starting `V` × industry columns
   - `final_demand` = industry rows × columns starting `F`
   - `total_output` = row `T018` ("Total industry output") × industry columns

4. **A (commodity × industry direct requirements)** —
   `A = Z / x` where `Z` is the intermediate block of the Use table
   (commodity rows × industry columns) and `x` is the `T018` gross-output row.
   Division is by column; zero denominators become NaN then 0.

5. **A_square (industry × industry direct requirements)** —
   `A_sq = I − L⁻¹`, numpy float64 inversion, carrying L's own labels.
   Recovers BEA's implicit industry-by-industry A exactly, by the definition
   L = (I − A)⁻¹.

## Transformations applied and why

| Transformation | Justification |
|---|---|
| Pivot long → wide | BEA serves one record per cell; matrices are the analysis form |
| Drop `T0xx` rows/cols from L only | Totals must not appear in a requirements matrix; Use/Supply keep their totals |
| `fillna(0)` on pivots | BEA omits zero/suppressed cells; a missing flow is a 0 flow |
| Column-normalise Z by `T018` | Definition of technical coefficients: dollars of input per dollar of **gross** output |
| `A_sq = I − L⁻¹` | Exact algebraic recovery; avoids any squaring assumption on the commodity×industry A |

## Load-bearing details (defect history)

**The denominator rule.** An earlier construction selected the first BEA
total row *positionally*. BEA `T`-codes sort alphabetically
(`T005` < `T018` < `T0OSUB` < `T0OTOP` < `T0SUB` < `T0TOP`), so the first row
was `T005` = **total intermediate inputs**, not gross output. Dividing Z by
intermediate spend forces every A column to sum to ~1.0000 by construction —
a share-of-intermediate-purchases matrix, silently wrong as technical
coefficients. Fixed by naming `T018` explicitly; two guards now fail loudly:
a construction-time sentinel (any A column sum ≥ 0.999 aborts) and a V01
check. The identity `T018 ≈ T005 + VABAS` holds to ~1e-6 relative across all
28 vintages and serves as the documented fallback if `T018` is ever absent.

**Two different A matrices.** `A_matrix` (commodity × industry, ~70×71) and
`A_square` (industry × industry, 71×71) are *different measures* published
under different BEA definitions — neither is a subset of the other. The
round-trip gate below applies to `A_square` only.

## Known issues

- **Vintage drift**: BEA revises; matrices rebuilt from a later vintage can
  differ from the deployed site cache (see D01 § Vintage awareness).
- **Suppressed cells** pivot to NaN and enter coefficients as 0; at summary
  level this is rare and small.
- **1997–2024 only**: BEA's annual I-O API coverage; the pre-1997 benchmark
  tables (1947+) live in other BEA products outside this package's scope.

## Validation (V01)

- Presence: 28 year pickles × 11 bundle keys each
- Shape: L square, sorted, identical labels; `A_square` shape == L shape
- Algebra: L diagonal ≥ 1; output multipliers (L column sums) ∈ (1, 25);
  A column sums < 0.999; `inv(I − A_sq) == L` to 1e-12 over all 28 years
- Scale: `T018` sum ∈ (5×10⁶, 10⁸) millions USD (units band)
- Validator exits non-zero on any failure; report written to
  `data/processed/validation_report.txt`
