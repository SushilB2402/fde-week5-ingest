# NHS GP Practice Data Integration and Quality Assessment Pipeline

## Problem Statement

A fictional NHS analytics team wants to combine prescribing activity, patient registration counts and GP practice reference data to support reliable operational reporting.

Although these datasets describe the same organisations, they are published independently, use different schemas and naming conventions, and contain data quality issues that prevent straightforward integration.

The objective of this project is to build a reproducible Python-based ingestion and validation pipeline that loads multiple NHS datasets, standardises business keys, performs quality checks, validates referential integrity and produces reconciliation and quality reports.

---

## Business Context

Healthcare datasets are commonly published separately for operational and reporting purposes.

Analysts wishing to compare prescribing activity against registered patient populations or organisational status must first integrate multiple datasets into a consistent format.

Without standardisation and validation, reporting can be affected by:

- Missing identifiers
- Missing reference data
- Inactive organisations
- Schema inconsistencies
- Referential integrity failures

This project simulates a realistic data engineering workflow involving ingestion, normalisation, validation, reconciliation and reporting.

---

## Source Systems

### Source 1 – English Prescribing Dataset (EPD)

A transactional prescribing dataset containing prescription items, quantities, costs and SNOMED mappings for prescribing organisations (mostly GP practices).

Characteristics:

- Uses `PRACTICE_CODE`
- Multiple records per organisation
- Includes prescription quantities and costs
- Contains GP and non-GP organisations
- South East regional extract
- Partial extract: 63,839 of the 2,537,185 records reported for the South East filter (about 2.5%), consistent with one part of a 40-part export

Observed quality issues:

- 78 rows with a missing postcode
- 38 rows with a missing SNOMED code
- 5 practice codes (20 rows) not found in reference data
- 1 row with a zero cost

---

### Source 2 – GP Practice Patient Registrations

A monthly snapshot containing registered patient counts by GP practice.

Characteristics:

- Uses `CODE`
- One row per practice
- Monthly population snapshot

Observed quality issues:

- 16 practices with fewer than 100 registered patients
- 7 registrations linked to inactive or dormant organisations
- 1 practice above 100,000 registered patients (flagged as an outlier, not treated as an error)

---

### Source 3 – EPRACCUR GP Practice Reference Data

Reference dataset containing organisation details, location information and operational status.

Characteristics:

- No header row
- Uses practice code as the primary identifier
- Contains ACTIVE, INACTIVE and DORMANT organisations
- Used as the reference source for validation

Observed quality issues:

- 3,096 of 15,717 records are INACTIVE or DORMANT (2,843 INACTIVE, 253 DORMANT)

Design decision:

All records will be loaded. Operational status will be retained and reported rather than filtering inactive organisations during ingestion. This allows inactive practices to be distinguished from genuinely unknown codes.

Rows are rejected only when they fail schema validation (for example a blank practice code, a negative count or an invalid status). Data quality rules then flag rows in the report and never remove them from the output.

---

## Integration Challenges

The datasets cannot be joined directly because they contain structural and quality differences:

- Different key names (`PRACTICE_CODE`, `CODE`, unnamed column)
- Different dataset granularity
- Different publication dates
- Missing values
- Headerless source file
- Active and inactive organisations
- Referential integrity failures

These differences create a realistic data engineering problem requiring standardisation and validation before analysis can be performed.

---

## Proposed Solution

Build a Python-based ingestion pipeline that:

1. Loads all source files.
2. Applies schema standardisation.
3. Standardises GP Practice Codes.
4. Performs quality validation.
5. Executes referential integrity checks against EPRACCUR.
6. Produces reconciliation statistics.
7. Generates quality reports.
8. Exports validated outputs.

The pipeline will be deterministic, repeatable and executable from a single command.

---

## Outputs

`data/out/loaded.csv`

Validated records from all three sources in the common schema, with a `source` column identifying each row's origin.

`data/out/rejected.jsonl`

Every rejected record including:

- source
- row number
- raw record
- rejection reason

`reports/run_<timestamp>.md` and `reports/latest.md`

Data quality and reconciliation report (one timestamped file per run, plus the latest) containing:

- rows read
- rows loaded
- rows rejected
- rule outcomes
- rejection reasons
- reconciliation results

---

## Out of Scope

- No database implementation
- No dashboard or visualisation layer
- No workflow scheduling
- No incremental loads
- No API ingestion
- File-based ingestion only
- No analysis of prescribing volumes or costs
- No correction of bad source data

Records failing schema validation will be rejected and logged rather than modified. Quality rules flag rows without changing or removing them.

---

## Data Quality Objectives

The pipeline will assess:

- Missing mandatory fields
- Missing postcodes
- Missing SNOMED codes
- Duplicate practice codes
- Unknown practice codes (not found in EPRACCUR)
- Referential integrity failures
- Inactive organisations
- Cost anomalies
- Quantity anomalies

---

## Success Metrics

- [x] At least 50,000 rows read across all sources (currently 85,684).
- [x] One command (`python -m src.pipeline`) executes the entire pipeline.
- [x] Every rejected record is written to `rejected.jsonl` with a reason.
- [x] 8-10 quality rules execute and appear in the report (10 rules).
- [x] Referential checks report not-found (QR-08) and found-inactive (QR-09) counts; found-active is the remainder.
- [x] For every source: source rows = loaded rows + rejected rows.
- [x] Quality and reconciliation reports are generated successfully.
- [ ] A second person can run the project from the README alone by Friday 4 Dec 2026.
  - Status: not yet met. Author self-run on 29 Nov 2026 (15:27 to 15:45) from a fresh clone: first run without data failed cleanly (3 sources named, `FAILED` report written, message points to `docs/Sources.md`); second run with data reconciled with `diff=0` across all sources, quality gate `PASS` in `6.83 s`, and all 34 tests passed; fixed stray root files and truncated profiling tables across commits `4b92e31`, `1e547a5` and `aa53d76`. An independent run is still outstanding.

---

## Known Limitations

Prescribing data represents September 2026, South East only. The local file holds 63,839 of the 2,537,185 records reported for the South East filter (approximately 2.5%), consistent with one part of a 40-part export. The pipeline reads one file per source, so combining parts must keep a single header row.

NHSBSA's September 2026 dataset notice flags a higher than expected number of "Nationally Unidentified" records, with a corrected file planned.

Patient registrations are recorded as at 1 September 2026.

EPRACCUR was downloaded on 23 November 2026 and includes ACTIVE, INACTIVE and DORMANT organisations.

Source 1 includes non-GP organisations represented by Y-prefixed organisation codes.

The source datasets do not represent identical snapshots in time and may therefore contain expected differences in organisational status.