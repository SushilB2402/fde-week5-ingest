"""
Week 5 ingestion pipeline.
"""

import csv
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import ValidationError

from src.connectors.common import ensure_parent_dir
from src.connectors.source1 import read_source1
from src.connectors.source2 import read_source2
from src.connectors.source3 import read_source3
from src.normalise import (
    map_source1_row,
    map_source2_row,
    map_source3_row,
)
from src.quality import load_dataset, run_quality_checks
from src.report import write_run_reports

LOADED_CSV_PATH = Path("data/out/loaded.csv")
LOADED_STAGING_PATH = Path("data/out/.loaded.csv.tmp")
REJECTED_JSONL_PATH = Path("data/out/rejected.jsonl")
REPORTS_DIR = Path("reports")
LOAD_CHUNK_SIZE = 10_000

# (read_fn, map_fn, data_path, has_header)
CONNECTOR_REGISTRY = {
    "epd": (
        read_source1,
        map_source1_row,
        "data/raw/epd_snomed_202609.csv",
        True,
    ),
    "registrations": (
        read_source2,
        map_source2_row,
        "data/raw/gp-reg-pat-prac-all.csv",
        True,
    ),
    "epraccur": (
        read_source3,
        map_source3_row,
        "data/raw/epraccur.csv",
        False,
    ),
}

logger = logging.getLogger("pipeline")


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def ensure_output_dirs() -> None:
    Path("data/out").mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)


def count_source_records(data_path: str | Path, has_header: bool) -> int:
    with open(data_path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        reader = csv.reader(fh)
        if has_header:
            next(reader, None)
        return sum(1 for row in reader if any(cell.strip() for cell in row))


def _count_non_empty_lines(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        return sum(1 for line in handle if line.strip())


def format_validation_reasons(err: ValidationError) -> list[str]:
    reasons: list[str] = []
    for item in err.errors():
        loc = item.get("loc", ())
        field = ".".join(str(part) for part in loc) if loc else "<record>"
        msg = item.get("msg", "invalid value")
        bad_value = item.get("input")
        reasons.append(f"Field '{field}' with value {bad_value!r}: {msg}")
    return reasons

def _format_integer_floats(df: pd.DataFrame) -> pd.DataFrame:
    formatted = df.copy()
    for col in formatted.select_dtypes(include=["float", "float64"]).columns:
        series = formatted[col]
        non_null = series.dropna()
        if not non_null.empty and (non_null % 1 == 0).all():
            formatted[col] = series.map(
                lambda v: "" if pd.isna(v) else str(int(v))
            )
    return formatted


def append_loaded_chunk(
    records: list[dict],
    output_path: Path,
    header_written: bool,
) -> bool:
    if not records:
        return header_written

    ensure_parent_dir(output_path)
    df = _format_integer_floats(pd.DataFrame(records))
    df.to_csv(
        output_path,
        mode="a",
        index=False,
        header=not header_written,
        encoding="utf-8",
    )
    return True


def append_rejected_record(
    rejected_file,
    source: str,
    source_row: int,
    raw_row: dict,
    err: ValidationError,
) -> None:
    entry = {
        "source": source,
        "source_row": source_row,
        "reasons": format_validation_reasons(err),
        "raw_record": raw_row,
    }
    rejected_file.write(json.dumps(entry, ensure_ascii=False) + "\n")


def cleanup_files(*paths: Path) -> None:
    for path in paths:
        if path.exists():
            path.unlink()


def run_pipeline(
    registry: dict = CONNECTOR_REGISTRY,
    loaded_path: Path = LOADED_CSV_PATH,
    rejected_path: Path = REJECTED_JSONL_PATH,
    reports_dir: Path = REPORTS_DIR,
) -> int:
    t0 = time.perf_counter()
    loaded_path = Path(loaded_path)
    rejected_path = Path(rejected_path)
    reports_dir = Path(reports_dir)

    loaded_path.parent.mkdir(parents=True, exist_ok=True)
    rejected_path.parent.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    staging_path = loaded_path.parent / f".{loaded_path.name}.tmp"
    cleanup_files(staging_path, rejected_path)

    stats: dict[str, dict[str, Any]] = {}
    failed_sources: set[str] = set()
    header_written = False
    pending_loaded: list[dict] = []

    with open(rejected_path, "a", encoding="utf-8") as rejected_fh:
        for source_name, (read_fn, map_fn, data_path, has_header) in registry.items():
            logger.info("Starting connector '%s' from '%s'", source_name, data_path)
            source_stats: dict[str, Any] = {
                "read": 0,
                "loaded": 0,
                "rejected": 0,
                "source_rows": 0,
                "failed": False,
            }
            stats[source_name] = source_stats

            file_path = Path(data_path)
            if not file_path.exists():
                logger.error(
                    "Missing input file '%s' for connector '%s' - see docs/Sources.md",
                    data_path,
                    source_name,
                )
                source_stats["failed"] = True
                failed_sources.add(source_name)
                continue

            try:
                for source_row, raw_row in read_fn(data_path):
                    source_stats["read"] += 1
                    try:
                        record = map_fn(source_row, raw_row)
                        pending_loaded.append(record.model_dump())
                        source_stats["loaded"] += 1

                        if len(pending_loaded) >= LOAD_CHUNK_SIZE:
                            header_written = append_loaded_chunk(
                                pending_loaded,
                                staging_path,
                                header_written,
                            )
                            pending_loaded.clear()

                    except ValidationError as exc:
                        source_stats["rejected"] += 1
                        append_rejected_record(
                            rejected_fh,
                            source_name,
                            source_row,
                            raw_row,
                            exc,
                        )

                source_rows = count_source_records(data_path, has_header=has_header)
            except Exception as exc:
                logger.error(
                    "Connector '%s' failed while reading or counting '%s': %s",
                    source_name,
                    data_path,
                    exc,
                )
                source_stats["failed"] = True
                failed_sources.add(source_name)
                continue

            source_stats["source_rows"] = source_rows
            diff = source_rows - (source_stats["loaded"] + source_stats["rejected"])

            logger.info(
                "Reconcile '%s' | source_rows=%d loaded=%d rejected=%d diff=%d",
                source_name,
                source_rows,
                source_stats["loaded"],
                source_stats["rejected"],
                diff,
            )

            if source_stats["read"] == 0:
                logger.error(
                    "Connector '%s' read 0 rows from '%s'",
                    source_name,
                    data_path,
                )
                source_stats["failed"] = True
                failed_sources.add(source_name)

            if diff != 0:
                logger.error(
                    "Reconciliation mismatch for '%s': source_rows=%d, loaded=%d, rejected=%d, diff=%d",
                    source_name,
                    source_rows,
                    source_stats["loaded"],
                    source_stats["rejected"],
                    diff,
                )
                source_stats["failed"] = True
                failed_sources.add(source_name)

            logger.info(
                "Finished '%s' | read=%d loaded=%d rejected=%d",
                source_name,
                source_stats["read"],
                source_stats["loaded"],
                source_stats["rejected"],
            )

        if pending_loaded:
            header_written = append_loaded_chunk(
                pending_loaded,
                staging_path,
                header_written,
            )
            pending_loaded.clear()

    total_rejected_stats = sum(int(s.get("rejected", 0)) for s in stats.values())
    rejected_log_lines = _count_non_empty_lines(rejected_path)
    rejected_log_matches = rejected_log_lines == total_rejected_stats
    if not rejected_log_matches:
        logger.error(
            "Rejected log count mismatch for '%s': log_lines=%d, stats_rejected=%d",
            rejected_path,
            rejected_log_lines,
            total_rejected_stats,
        )
        failed_sources.add("rejected_log")

    logger.info("=== Pipeline Summary ===")
    for source_name, s in stats.items():
        logger.info(
            "%-15s | read=%-7d loaded=%-7d rejected=%-7d",
            source_name,
            s["read"],
            s["loaded"],
            s["rejected"],
        )

    if failed_sources:
        cleanup_files(staging_path)
        elapsed = time.perf_counter() - t0
        ts_report, latest_report = write_run_reports(
            source_stats=stats,
            overall_status="FAILED",
            rule_results=[],
            runtime_seconds=elapsed,
            reports_dir=reports_dir,
            rejected_path=rejected_path,
            rejected_log_lines=rejected_log_lines,
            rejected_log_matches=rejected_log_matches,
        )
        logger.warning(
            "Pipeline failed; staging file removed and any existing '%s' left untouched (may be stale)",
            loaded_path,
        )
        logger.error(
            "Pipeline FAILED: %d source(s) could not be read or reconciled (%s) - report: %s",
            len(failed_sources),
            ", ".join(sorted(failed_sources)),
            latest_report,
        )
        return 1

    if staging_path.exists():
        staging_path.replace(loaded_path)

    if loaded_path.exists():
        loaded_df = load_dataset(loaded_path)
        overall_status, rule_results = run_quality_checks(loaded_df)
        elapsed = time.perf_counter() - t0
        ts_report, latest_report = write_run_reports(
            source_stats=stats,
            overall_status=overall_status,
            rule_results=rule_results,
            runtime_seconds=elapsed,
            reports_dir=reports_dir,
            rejected_path=rejected_path,
            rejected_log_lines=rejected_log_lines,
            rejected_log_matches=rejected_log_matches,
        )
        logger.info("Wrote quality report to %s and %s", ts_report, latest_report)

        if overall_status == "FAIL":
            logger.error("Quality gate FAILED - exiting with code 2")
            return 2

    return 0


def main() -> None:
    setup_logging()
    logger.info("Pipeline started")
    ensure_output_dirs()
    logger.info("Output folders ready")
    exit_code = run_pipeline()
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
