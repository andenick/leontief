# D01: BEA Input-Output API — Source Data Provenance Record

## What this covers

The single upstream source of every series family in this package: the U.S.
Bureau of Economic Analysis **InputOutput API dataset**, summary-level annual
input-output tables, 1997–2024.

## Source

- **Name**: BEA Input-Output Use Tables / Supply Tables (annual, summary level),
  served through the BEA Data API (`DatasetName=InputOutput`)
- **URL**: `https://apps.bea.gov/api/data?&UserID=<KEY>&method=GetData&DatasetName=InputOutput&TableID=<ID>&Year=<YYYY>`
- **API signup (free)**: https://apps.bea.gov/api/signup/
- **License**: Public domain — work of the U.S. federal government
  (17 U.S.C. § 105). No attribution legally required; we credit BEA regardless.
- **Retrieved**: 2026-08-14 (cached raw responses under `data/raw/bea/`)
- **Format**: JSON, long format — one record per (RowCode, ColCode, Year) cell

## Tables fetched

| TableID | Table | Role here |
|---|---|---|
| 61  | Total Requirements, industry × industry (summary) | The **Leontief inverse** L, BEA-published (series D001) |
| 259 | Use of Commodities (summary) | Use table (D004), from which A (D002), value added (D006), final demand (D007), total output (D008) are extracted |
| 262 | Supply of Commodities (summary) | Supply table (D005) |

Table IDs were enumerated via the API's `GetParameterValues` for the
`InputOutput` dataset; `TableID` values may be re-listed at any time with
`method=GetParameterValuesFiltered&TargetParameter=TableID&DatasetName=InputOutput`.

## Units and scale

All nominal BEA annual I-O tables at summary level are in **millions of
current (nominal) U.S. dollars**. The API does not embed units in the data
records; this convention is documented by BEA in the I-O Use table read-me and
is enforced here by a scale check in V01 (T018 column sum between 5×10⁶ and
10⁸ millions USD, i.e. $5T–$100T of gross output).

## Vintage awareness

BEA revises annual I-O tables: comprehensive revisions (about every 5 years)
and annual updates both change history. Two fetches in different months can
legitimately differ for the same year. Consequences:

- Raw JSON responses are cached with the fetch date stamped in this DPR, and
  are never silently overwritten (`--force` required).
- Reproducers comparing against printed BEA tables should state which BEA
  news release / comprehensive revision they compare with.
- The site's deployed cache was built from vintages retrieved 2025–2026.

## Access constraints

- A free API key is **required** — keyless requests are rejected
  (`APIErrorCode 1: Invalid API UserId`).
- Documented throttle with a key: 100 requests/minute. This pipeline makes
  84 requests (3 tables × 28 years) at 0.5 s spacing — well under the limit.
- No authentication beyond the key; no ToS restriction on redistribution of
  the data itself (public domain).

## Known issues

- Some cells legitimately carry no value in the API response (suppressed or
  zero); these pivot to NaN and are filled with 0 in coefficient computation
  (documented in D02 § Construction).
- The year 2024 is the newest available as of 2026-08; the 1997–2024 span can
  extend at the top end as BEA publishes (edit `YEARS_DEFAULT` in
  `L01_fetch_bea.py`).

## Validation

V01 checks, per year: presence of all three raw tables, L square with sorted
identical labels, L diagonal ≥ 1, output multipliers in (1, 25), gross-output
scale band, and the A = I − L⁻¹ round-trip gate.
