# Leontief — Technical Pipeline

**What this directory is:** the data-construction half of the repository. It
collects U.S. Bureau of Economic Analysis (BEA) input-output tables from the
public BEA API, derives the standard I-O matrices, runs the analytical models,
and writes Excel/CSV outputs that the website in `webapp/` then serves.

**Language:** Python 3.11+

---

## Architecture overview

**Type:** a library of single-purpose modules plus thin runner scripts.
There is no framework and no plugin system — each module in `src/` exposes a
small number of functions or one class, and the runners in `src/run_*.py`
compose them into an end-to-end pass.

Four layers:

- **Acquisition** — `src/bea_api_collector.py`, `src/download_satellite_*.py`,
  `scripts/download_bea_tables.py`, `scripts/download_wiod_data.py`.
- **Parsing / standardization** — `src/bea_api_parser.py`,
  `src/gdp_industry_parser.py`, `src/bea_*_parser.py`, `src/io_loader.py`.
- **Analysis** — the bulk of `src/`: `io_analysis.py`, `ghosh_model.py`,
  `price_model.py`, `enhanced_linkages.py`, `hypothetical_extraction.py`,
  `structural_decomposition.py`, `network_centrality.py`, and ~50 more.
- **Reporting** — `src/run_all_analyses.py`,
  `src/run_historical_analysis.py`, `src/run_enhanced_analysis.py`, and the
  LaTeX templates in `docs/`.

## Technology stack

### Core dependencies
```
pandas>=2.0.0          # Data manipulation
numpy>=1.24.0          # Numerical computing
openpyxl>=3.1.0        # Excel file handling
xlrd>=2.0.0            # Excel file reading (legacy formats)
requests>=2.31.0       # BEA API access
```

### Analysis
```
scipy>=1.10.0          # Scientific computing (matrix operations)
networkx>=3.0          # Network analysis of the I-O structure
```

### Visualization (optional)
```
matplotlib>=3.7.0      # Static plots
seaborn>=0.12.0        # Statistical visualizations
```

### Streamlit exploration app (optional)
See `apps/requirements.txt`.

## Setup

```bash
# From the repository root
python -m venv venv

# Windows:
venv\Scripts\activate
# macOS/Linux:
# source venv/bin/activate

pip install -r requirements.txt
```

You need a free BEA API key to run the collectors. Register at
<https://apps.bea.gov/API/signup/> and set `BEA_API_KEY` in your environment
(see the root `README.md` for the full environment-variable table).

## Data strategy

### Data sources

**U.S. input-output tables (the pipeline's actual input):**
- Source: Bureau of Economic Analysis (BEA)
- URL: <https://www.bea.gov/industry/input-output-accounts-data>
- Vintages collected: annual Summary-level tables, 1997–2024
- Access: the BEA API (`src/bea_api_collector.py`), not manual download
- Landing directory: `Technical/data/raw/bea/`

**International tables (experimental, not wired into the website):**
- OECD I-O and TiVA: <https://www.oecd.org/sti/ind/input-outputtables.htm>
- WIOD: <http://www.wiod.org/>
- Landing directory: `Technical/data/raw/international/`
- Status: `src/oecd_data_access.py`, `src/oecd_icio_processor.py`,
  `src/wiod_processor.py`, `src/wiod_integration.py`, `src/tiva_analysis.py`,
  `src/international_integration.py` and `src/classification_crosswalk.py`
  are standalone and consumed by nothing the website runs. Treat them as
  work in progress.

### Data organization

None of the directories below are committed — the repository is code-only and
they are created by the collectors on first run.

```
Technical/data/
├── raw/                    # Original I-O tables as published
│   ├── bea/                # BEA U.S. I-O tables (by year)
│   └── international/      # OECD / WIOD downloads
└── processed/              # Standardized tables (e.g. processed/annual_71/)
```

Analysis output is written under `Outputs/Data/` at the repository root.

## Code organization

### `src/` (74 files)
BEA collectors and parsers, the I-O loader, and one module per analytical
model. Runner entry points:

- `run_all_analyses.py` — the standard battery over the processed annual tables
- `run_historical_analysis.py` — the long-run pass; writes the `Outputs/Data`
  workbooks the website's cache builder consumes
- `run_enhanced_analysis.py` — enhanced linkages, price model, value analysis,
  sectoral balances
- `vintage_walkthrough.py` — vintage-by-vintage comparison

### `scripts/` (17 files)
One-off comparison, download, transformation and ad-hoc test scripts. These are
not a test suite: there is no runner configured for them and they are not part
of any documented workflow. They are kept because they document how the
benchmark comparisons were produced.

### `apps/` (3 files)
`leontief_platform.py`, a Streamlit exploration UI over the computed matrices.
See `apps/README.md`.

### `docs/` (4 files)
LaTeX templates used to typeset analysis reports.

### `research/` (4 files)
Research notes on BEA vintage/regime changes and I-O source availability.

## Input-output analysis methods implemented

1. **Leontief inverse** — direct-requirements matrix `A`; total-requirements
   matrix `L = (I − A)⁻¹`
2. **Multipliers** — output, income and employment multipliers
3. **Linkages** — forward (supply-side), backward (demand-side),
   Rasmussen indices
4. **Structural analysis** — key-sector identification, hypothetical
   extraction, structural decomposition
5. **Comparative analysis** — time-series change in structure, structural
   change metrics
6. **Extended models** — Ghosh supply-side model, price model, dynamic
   Leontief, closed model, Miyazawa decomposition, RAS updating, embodied
   energy/water/inequality, and others

## Known constraints

- **Data availability** — not every BEA vintage is published at every
  aggregation level; the annual series is Summary-level (71 sectors) only.
- **Format variation** — vintages and countries use different classifications;
  crosswalking is only partially implemented.
- **Matrix asymmetry** — `A` is 70×71 and `A_square` is 71×71 for the reasons
  described in the root `README.md`. This is a property of the source data, not
  a bug.
- **International coverage** — the international modules listed above are not
  integrated and should not be assumed to work end to end.

## Testing

There is no test suite for `Technical/`. The website's suite lives in
`webapp/tests/` and is run with `pytest webapp/tests/`. Correctness of the
pipeline is instead checked by comparison against BEA's published benchmark
figures — see `scripts/compare_bea_benchmarks.py`.
