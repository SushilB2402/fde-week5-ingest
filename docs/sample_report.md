# Pipeline & Data Quality Report

- **Run time (UTC):** `2026-11-28 17:54:00 UTC`
- **Git commit:** `sample`
- **Runtime:** `3.42s`
- **Quality gate status:** **PASS**

## Per-Source Summary

| Source | Rows Read | Rows Loaded | Rows Rejected |
| :--- | ---: | ---: | ---: |
| `epd` | 63,839 | 63,839 | 0 |
| `registrations` | 6,128 | 6,128 | 0 |
| `epraccur` | 15,717 | 15,717 | 0 |
| **Total** | **85,684** | **85,684** | **0** |

## Reconciliation

| Source | Source Rows | Loaded | Rejected | Diff | Status |
| :--- | ---: | ---: | ---: | ---: | :--- |
| `epd` | 63,839 | 63,839 | 0 | 0 | OK |
| `registrations` | 6,128 | 6,128 | 0 | 0 | OK |
| `epraccur` | 15,717 | 15,717 | 0 | 0 | OK |
| **Total** | **85,684** | **85,684** | **0** | **0** | **OK** |

Rejected log lines: 0 (matches)

## Quality Rule Results

| ID | Rule | Severity | Status | Failed | Total |
| :--- | :--- | :--- | :--- | ---: | ---: |

## Rejection Reasons Breakdown

| Reason | Count | Share |
| :--- | ---: | ---: |
| `none` | 0 | 0.0% |

## Sample Bad Rows (Failed Rules)

No failed rules.
