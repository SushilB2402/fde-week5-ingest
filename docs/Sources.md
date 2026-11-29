# Data Sources

This document describes the three public NHS datasets used by the pipeline, where to download them, what filters or export formats apply, and how to name and place them under `data/raw/`.

---

## 1. English Prescribing Dataset (EPD) — SNOMED Extract

- **Source / Portal:** NHS Business Services Authority (NHSBSA) Open Data Portal — English Prescribing Dataset (EPD) with SNOMED codes (`202609` release).
- **Portal URL:** `https://opendata.nhsbsa.net/`
- **Filter applied:** South East region filter.
- **Record count note:** The local file holds **63,839** of the **2,537,185** records the NHSBSA portal reports for the South East filter. The cause is unconfirmed, and the pipeline works on whatever file is supplied.
- **Export & file naming:** NHSBSA exports multi-part files (such as `EPD_SNOMED_202609-000000000000.csv` and numbered `.csv.gz` parts `000000000000` through `000000000039`). Ensure any literal backticks (`` ` ``) in downloaded filenames are removed, extract/decompress to CSV if `.gz` is downloaded, and place the target file at:
  - `data/raw/epd_snomed_202609.csv`

---

## 2. Patients Registered at a GP Practice

- **Source / Portal:** NHS England / NHS Digital — Patients Registered at a GP Practice.
- **Portal URL:** `https://digital.nhs.uk/data-and-information/publications/statistical/patients-registered-at-a-gp-practice`
- **Filter / format:** Published as a CSV (often distributed inside a `.zip` archive).
- **Target path & filename:** Extract/copy the CSV (removing any backticks) to:
  - `data/raw/gp-reg-pat-prac-all.csv`

---

## 3. ODS GP Practices and Prescribing Cost Centres (`epraccur.csv`)

- **Source / Portal:** NHS England Organisation Data Service (ODS) — Other Organisation / GP Practice Reference Data (`epraccur`).
- **Portal URL:** `https://digital.nhs.uk/services/organisation-data-service/data-downloads/gp-and-gp-practice-related-data`
- **Format note:** Ships as a CSV **without a header row** and is parsed positionally by the ingestion connector.
- **Target path & filename:** Place the file (without backticks) at:
  - `data/raw/epraccur.csv`

---

## Quick Placement Checklist for `data/raw/`

1. Confirm `docs/Sources.md` lives inside `docs/` (so error messages and `README.md` links resolve cleanly).
2. Confirm `data/raw/` contains these exact three files with no stray backticks:
   - `data/raw/epd_snomed_202609.csv`
   - `data/raw/gp-reg-pat-prac-all.csv`
   - `data/raw/epraccur.csv`
3. Run `python -m src.pipeline` from the repository root.

## Profiling and Measured Defects
Row counts, null counts, duplicate checks, key uniqueness and postcode counts below come from `scripts/profile_sources.py`. Run it from the project root:

    python scripts\profile_sources.py | Out-File -Encoding utf8 docs\profiling_output.txt

The saved output is in `docs/profiling_output.txt`. The cross-source figures (practice codes not in EPRACCUR, practices with fewer than 100 patients, inactive or dormant practices) were measured separately.
