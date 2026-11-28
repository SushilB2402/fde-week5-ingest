# NHS Prescribing & Practice Data Ingestion Pipeline

A reproducible Python ingestion, reconciliation, and data-quality pipeline for public NHS England datasets. It normalises and validates records from three heterogeneous CSV sources against a unified Pydantic schema, enforces row-count reconciliation before promoting outputs, and generates a Markdown run report with quality rule results.

## What It Does

- **Reads three NHS files:** Ingests English Prescribing Dataset (EPD) items, GP practice patient registrations, and EPRACCUR organisation reference records from `data/raw/`.
- **Validates each row:** Normalises fields into a unified `Record` schema using Pydantic, writing valid records to staging and logging rejected rows with structured error reasons to `data/out/rejected.jsonl`.
- **Reconciles counts:** Verifies that `source_rows == loaded + rejected` for every source and cross-checks `rejected.jsonl` line counts before atomically promoting staged output to `data/out/loaded.csv`.
- **Writes a quality report:** Runs 10 data-quality checks against the loaded dataset and writes both a timestamped report and `reports/latest.md`.

## Setup (Windows PowerShell)

Requires **Python 3.13** (tested on **3.13.14**). Clone the repository, create and activate a virtual environment, and install dependencies:

```powershell
git clone https://github.com/SushilB2402/fde-week5-ingest.git
cd fde-week5-ingest
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks `Activate.ps1` due to execution policy, run this first in your current session:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

On macOS or Linux, activate the virtual environment with:

```bash
source .venv/bin/activate
```

Create the raw data directory (raw files are not stored in the repository):

```powershell
New-Item -ItemType Directory -Force data\raw
```

## Data

The raw data files are not stored in the repository. Download instructions, URLs, filter steps (South East filter for EPD), expected row counts and file-renaming steps are in [docs/Sources.md](docs/Sources.md). Place the three CSV files in `data/raw/` using these exact filenames:

- `data/raw/epd_snomed_202609.csv` — English Prescribing Dataset (EPD) extract (63,839 of 2,537,185 records reported for the South East filter; consistent with one part of a 40-part export: 63,839 × 40 ≈ 2.55M)
- `data/raw/gp-reg-pat-prac-all.csv` — Patients Registered at a GP Practice (September 2026 release, extract date `2026-09-01`)
- `data/raw/epraccur.csv` — ODS GP Practices and Prescribing Cost Centres (downloaded 23 Nov 2026; no header row)

## Run

Run the pipeline module from the project root:

```powershell
python -m src.pipeline
```

### Expected Result

On a clean run with the local/sample data:

- Completes in roughly **7 seconds**.
- Log lines show balanced per-source counts such as `read=63839 loaded=63839 rejected=0` for EPD alongside `registrations` (`6,128`) and `epraccur` (`15,717`).
- Exits with code `0` and writes `reports/latest.md` with gate status `PASS`.
- Three warnings (`QR-05`, `QR-06`, and `QR-08`) are normal on the current data and do not fail the quality gate.

## Exit Codes

- `0` — Pipeline completed, reconciliation balanced, and quality gate passed (`PASS` or `WARNING` rules only).
- `1` — Ingestion or reconciliation failure (missing input file, zero-row file, read error, `source_rows != loaded + rejected`, or `rejected.jsonl` line count mismatch).
- `2` — Ingestion and reconciliation succeeded, but one or more `ERROR`-severity quality rules failed (`data/out/loaded.csv` and the run report are still written).

## Outputs

- `data/out/loaded.csv` — Unified, validated records promoted atomically after reconciliation passes.
- `data/out/rejected.jsonl` — Line-delimited JSON log of every row rejected during validation, including source metadata and failure reasons (replaced on every run).
- `reports/latest.md` — Latest Markdown run summary (alongside one timestamped `reports/run_YYYYMMDD_HHMM.md` file per run; a failed run still writes a `FAILED` report).

See [docs/sample_report.md](docs/sample_report.md) for a committed example report outside the gitignored `reports/` directory.

## Tests

Run the test suite from the project root:

```powershell
python -m pytest -q
```

All tests should pass.

## Architecture & Quality Rules

- [docs/architecture.md](docs/architecture.md) — Technical pipeline diagram (modules, files, reconciliation, and exit codes) and non-technical overview.
- [docs/quality_rules.md](docs/quality_rules.md) — Data-quality rule definitions, severities, and thresholds.

## Troubleshooting

- **"Missing input file" (`exit 1`):** Check that the exact file names (`epd_snomed_202609.csv`, `gp-reg-pat-prac-all.csv`, `epraccur.csv`) are present in `data/raw/`.
- **Exit code `1`:** Open `reports/latest.md` and check the `Reconciliation` table for the `FAIL` row, row-count diff, or `rejected.jsonl` line count status.
- **Exit code `2`:** Open `reports/latest.md` and inspect the failed `ERROR` rules under `Quality Rule Results` and `Sample Bad Rows (Failed Rules)`.

## Known Limits

- **Partial EPD extract:** The local file holds 63,839 of the 2,537,185 records reported for the South East filter, consistent with one part of a 40-part export (63,839 × 40 ≈ 2.55M). The pipeline reads one file per source; combining parts must keep a single header row.
- **NHSBSA September 2026 data quality notice:** The NHSBSA dataset notice for September 2026 flags higher-than-expected "Nationally Unidentified" records, with a corrected file planned.
- **Potentially stale `loaded.csv` on failed runs:** A failed run leaves any previous `loaded.csv` in place, so it may be stale.
- **Quality rules flag rather than drop:** Quality rules flag rows and never drop them from `data/out/loaded.csv`.
- **Headerless EPRACCUR source:** The EPRACCUR file has no header row and is parsed positionally.
- **QR-10 volume baselines:** The `QR-10` volume baselines are tied to the current extract, so loading a much larger EPD dataset will trigger a warning.
- **Patient count ceiling assumption:** The 100,000 patient ceiling is an assumption.
- **Mixed snapshot dates:** The source snapshots differ in date (EPRACCUR downloaded 23 Nov, the other two from September), so a few registrations point to inactive practices.