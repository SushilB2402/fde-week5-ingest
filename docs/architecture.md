# Pipeline Architecture

This document gives two views of the Week 5 NHS ingestion and data quality pipeline: a technical diagram mapped to the repository modules and exit codes, and a plain-English overview.

---

## 1. Technical Architecture

```mermaid
flowchart TB
    subgraph raw["data/raw (not in git)"]
        R1[("EPD prescribing")]
        R2[("GP registrations")]
        R3[("EPRACCUR, no header")]
    end

    subgraph run["python -m src.pipeline (pipeline.py)"]
        C["source1.py, source2.py, source3.py<br/>chunked readers"]
        M["normalise.py<br/>map row to Record<br/>(schema.py validates)"]
        STG[(".loaded.csv.tmp<br/>staging")]
        REJ[("rejected.jsonl<br/>row + reasons")]
        REC["Reconcile per source<br/>source rows = loaded + rejected<br/>rejected log lines match"]
        Q["quality.py<br/>10 rules: error or warning"]
        GATE{"Quality gate"}
    end

    R1 --> C
    R2 --> C
    R3 --> C
    R1 -. "independent row count" .-> REC
    R2 -.-> REC
    R3 -.-> REC
    C -->|raw rows| M
    M -->|valid Record| STG
    M -->|invalid row| REJ
    STG --> REC
    REJ --> REC

    REC -->|"mismatch, 0 rows or missing file"| F["report.py<br/>FAILED report"]
    F --> X1(["exit 1"])
    REC -->|balanced| L[("loaded.csv")]
    L --> Q
    Q --> REP[("report.py<br/>reports/latest.md and run_timestamp.md")]
    Q --> GATE
    GATE -->|"an error rule fails"| X2(["exit 2"])
    GATE -->|"pass or warnings only"| X0(["exit 0"])
```

**How to read this diagram:** Follow it top to bottom. Three raw NHS files are read in chunks, mapped to a validated `Record` and split into a staging file (`.loaded.csv.tmp`) and `rejected.jsonl`. Row counts are then reconciled per source against an independent count of each raw file. A mismatch, an empty source or a missing file writes a FAILED report and exits with code 1. If the counts balance, the staging file becomes `loaded.csv`, ten quality rules run, and a report is written. The quality gate then decides the exit code: 2 if an error rule fails, otherwise 0.

**Legend:** Rectangles are processing steps, cylinders are stored files, diamonds are decisions, rounded pills are exit codes, and dotted arrows are the independent raw file row counts used for reconciliation.

---

## 2. Simple Overview (Non-Technical)

```mermaid
flowchart LR
    S[("Three NHS<br/>data files")] --> C["Read, clean and<br/>check each row"]
    C -->|good rows| G[("Good rows saved")]
    C -->|bad rows| B[("Bad rows set aside<br/>with a reason")]
    G --> K{"Do the counts add up?<br/>rows in = saved + set aside"}
    B --> K
    K -->|no| STOP["Run stops and<br/>reports the problem"]
    K -->|yes| Q["Quality checks"]
    Q --> R[("One report per run")]
```

**How to read this diagram:** Three NHS files are cleaned and checked row by row. Good rows are saved and bad rows are set aside with a reason. The run only continues if the counts add up, then quality checks run and one report is produced.

**Legend:** Rectangles are automated steps, cylinders are stored files and the diamond is a check.
