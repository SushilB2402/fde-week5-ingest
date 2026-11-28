"""
Markdown report generator for Week 5 pipeline + data quality runs.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.quality import RuleResult

REPORTS_DIR = Path("reports")
DEFAULT_REJECTED_PATH = Path("data/out/rejected.jsonl")
MAX_SAMPLE_STR_LEN = 40
REDACTED_KEYS = {"name", "patient_name", "address", "nhs_number", "email", "phone"}


def get_git_commit() -> str:
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def _clean_sample_value(val: Any) -> Any:
    if val is None:
        return None
    if isinstance(val, float):
        return round(val, 4)
    text = str(val).strip()
    if not text:
        return None
    if len(text) > MAX_SAMPLE_STR_LEN:
        return text[: MAX_SAMPLE_STR_LEN - 3] + "..."
    return text


def sanitise_sample(row: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for k, v in row.items():
        key_lower = str(k).lower()
        if key_lower in REDACTED_KEYS:
            cleaned[k] = "[redacted]" if v not in (None, "") else None
        else:
            cleaned[k] = _clean_sample_value(v)
    return cleaned


FIELD_PATTERN = re.compile(r"Field '([^']+)'", re.IGNORECASE)


def _infer_reason_suffix(msg: str) -> str:
    m = msg.lower()
    if any(
        tok in m
        for tok in (
            "negative",
            "less than 0",
            "greater than 0",
            "greater than or equal to 0",
            "> 0",
            ">= 0",
            "< 0",
        )
    ):
        return "negative"
    if any(tok in m for tok in ("blank", "empty", "whitespace", "at least 1 character")):
        return "blank"
    if any(tok in m for tok in ("missing", "required", "field required")):
        return "missing"
    if any(tok in m for tok in ("date", "datetime", "isoformat")):
        return "bad_date"
    if any(tok in m for tok in ("postcode",)):
        return "bad_postcode"
    if any(
        tok in m
        for tok in (
            "valid input",
            "input should",
            "not a valid",
            "enum",
            "literal",
            "permitted",
        )
    ):
        return "invalid"
    if any(tok in m for tok in ("number", "numeric", "float", "integer", "parsed as a number")):
        return "bad_number"

    cleaned = re.sub(r"[^a-z0-9]+", "_", m).strip("_")
    stop = {
        "input",
        "value",
        "should",
        "be",
        "a",
        "the",
        "of",
        "or",
        "have",
        "at",
        "least",
        "1",
        "character",
        "characters",
    }
    parts = [p for p in cleaned.split("_") if p and p not in stop]
    return "_".join(parts[:3]) or "invalid"


def _extract_reason_code(record: dict[str, Any]) -> str:
    for field_name in ("reason_code", "error_code", "code"):
        val = record.get(field_name)
        if val:
            code = re.sub(r"[^a-z0-9_]+", "_", str(val).strip().lower()).strip("_")
            if code:
                return code

    reasons_list = record.get("reasons")
    raw_item: str | None = None
    if isinstance(reasons_list, list) and reasons_list:
        raw_item = str(reasons_list[0])
    else:
        fallback = record.get("reason") or record.get("error") or record.get("message")
        if fallback:
            raw_item = str(fallback)

    if not raw_item:
        return "unknown_error"

    field_match = FIELD_PATTERN.search(raw_item)
    if field_match:
        field_name = re.sub(r"[^a-z0-9_]+", "_", field_match.group(1).strip().lower()).strip("_")
        msg_part = raw_item.split(":", 1)[1].strip() if ":" in raw_item else raw_item
        suffix = _infer_reason_suffix(msg_part)
        return f"{field_name}_{suffix}" if field_name else suffix

    return _infer_reason_suffix(raw_item)


def count_rejection_reasons(rejected_path: Path = DEFAULT_REJECTED_PATH) -> tuple[int, Counter[str]]:
    counts: Counter[str] = Counter()
    total_rejected = 0

    if not rejected_path.exists():
        return 0, counts

    with rejected_path.open("r", encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            total_rejected += 1
            try:
                obj = json.loads(line)
                if isinstance(obj, dict):
                    counts[_extract_reason_code(obj)] += 1
                else:
                    counts["malformed_entry"] += 1
            except json.JSONDecodeError:
                counts["invalid_json"] += 1

    return total_rejected, counts


def render_report(
    *,
    source_stats: dict[str, dict[str, Any]],
    overall_status: str,
    rule_results: list[RuleResult],
    runtime_seconds: float,
    rejected_path: Path = DEFAULT_REJECTED_PATH,
    rejected_log_lines: int | None = None,
    rejected_log_matches: bool | None = None,
    run_at: datetime | None = None,
    git_commit: str | None = None,
) -> str:
    ts = run_at or datetime.now(timezone.utc)
    commit = git_commit or get_git_commit()
    total_rejected_from_log, reason_counts = count_rejection_reasons(rejected_path)

    total_read = sum(int(s.get("read", 0)) for s in source_stats.values())
    total_loaded = sum(int(s.get("loaded", 0)) for s in source_stats.values())
    total_rejected_stats = sum(int(s.get("rejected", 0)) for s in source_stats.values())
    rejected_total = total_rejected_from_log if rejected_path.exists() else total_rejected_stats

    log_lines = total_rejected_from_log if rejected_log_lines is None else int(rejected_log_lines)
    log_matches = (
        (log_lines == total_rejected_stats)
        if rejected_log_matches is None
        else bool(rejected_log_matches)
    )
    log_match_label = "matches" if log_matches else "MISMATCH"

    lines: list[str] = [
        "# Pipeline & Data Quality Report",
        "",
        f"- **Run time (UTC):** `{ts.strftime('%Y-%m-%d %H:%M:%S UTC')}`",
        f"- **Git commit:** `{commit}`",
        f"- **Runtime:** `{runtime_seconds:.2f}s`",
        f"- **Quality gate status:** **{overall_status}**",
        "",
        "## Per-Source Summary",
        "",
        "| Source | Rows Read | Rows Loaded | Rows Rejected |",
        "| :--- | ---: | ---: | ---: |",
    ]

    for src, stats in source_stats.items():
        r_cnt = int(stats.get("read", 0))
        l_cnt = int(stats.get("loaded", 0))
        rej_cnt = int(stats.get("rejected", 0))
        lines.append(f"| `{src}` | {r_cnt:,} | {l_cnt:,} | {rej_cnt:,} |")

    lines.append(
        f"| **Total** | **{total_read:,}** | **{total_loaded:,}** | **{total_rejected_stats:,}** |"
    )

    lines.extend(
        [
            "",
            "## Reconciliation",
            "",
            "| Source | Source Rows | Loaded | Rejected | Diff | Status |",
            "| :--- | ---: | ---: | ---: | ---: | :--- |",
        ]
    )

    total_source_rows = 0
    total_diff = 0
    any_row_failed = False
    for src, stats in source_stats.items():
        src_rows = int(stats.get("source_rows", stats.get("read", 0)))
        l_cnt = int(stats.get("loaded", 0))
        rej_cnt = int(stats.get("rejected", 0))
        src_failed = bool(stats.get("failed", False))
        diff = src_rows - (l_cnt + rej_cnt)
        row_ok = (diff == 0) and not src_failed
        row_status = "OK" if row_ok else "FAIL"
        if not row_ok:
            any_row_failed = True
        total_source_rows += src_rows
        total_diff += diff
        lines.append(
            f"| `{src}` | {src_rows:,} | {l_cnt:,} | {rej_cnt:,} | {diff:,} | {row_status} |"
        )

    overall_recon_status = "OK" if (total_diff == 0 and not any_row_failed) else "FAIL"
    lines.append(
        f"| **Total** | **{total_source_rows:,}** | **{total_loaded:,}** | **{total_rejected_stats:,}** | **{total_diff:,}** | **{overall_recon_status}** |"
    )
    lines.extend(
        [
            "",
            f"Rejected log lines: {log_lines} ({log_match_label})",
        ]
    )

    lines.extend(
        [
            "",
            "## Quality Rule Results",
            "",
            "| ID | Rule | Severity | Status | Failed | Total |",
            "| :--- | :--- | :--- | :--- | ---: | ---: |",
        ]
    )

    for res in rule_results:
        status_label = "PASS" if res.passed else "FAIL"
        lines.append(
            f"| {res.id} | {res.name} | {res.severity.upper()} | {status_label} | {res.failed_count:,} | {res.total:,} |"
        )

    lines.extend(
        [
            "",
            "## Rejection Reasons Breakdown",
            "",
            "| Reason | Count | Share |",
            "| :--- | ---: | ---: |",
        ]
    )

    if not reason_counts:
        lines.append("| `none` | 0 | 0.0% |")
    else:
        denom = rejected_total if rejected_total > 0 else sum(reason_counts.values())
        for reason, cnt in reason_counts.most_common():
            share = (cnt / denom * 100.0) if denom else 0.0
            lines.append(f"| `{reason}` | {cnt:,} | {share:.1f}% |")

    failed_rules = [r for r in rule_results if not r.passed]
    lines.extend(["", "## Sample Bad Rows (Failed Rules)", ""])

    if not failed_rules:
        lines.append("No failed rules.")
    else:
        for res in failed_rules:
            lines.append(f"### {res.id} - {res.name} (`{res.severity.upper()}`)")
            lines.append(f"- Failed count: `{res.failed_count:,}` / `{res.total:,}`")
            samples = [sanitise_sample(s) for s in res.samples[:5]]
            if not samples:
                lines.append("- Sample rows: none captured")
            else:
                lines.append("- Sample rows:")
                for item in samples:
                    lines.append(f"  - `{json.dumps(item, default=str)}`")
            lines.append("")

    return "\n".join(lines).strip() + "\n"


def write_run_reports(
    *,
    source_stats: dict[str, dict[str, Any]],
    overall_status: str,
    rule_results: list[RuleResult],
    runtime_seconds: float,
    reports_dir: Path = REPORTS_DIR,
    rejected_path: Path = DEFAULT_REJECTED_PATH,
    rejected_log_lines: int | None = None,
    rejected_log_matches: bool | None = None,
    run_at: datetime | None = None,
    git_commit: str | None = None,
) -> tuple[Path, Path]:
    ts = run_at or datetime.now(timezone.utc)
    reports_dir.mkdir(parents=True, exist_ok=True)

    content = render_report(
        source_stats=source_stats,
        overall_status=overall_status,
        rule_results=rule_results,
        runtime_seconds=runtime_seconds,
        rejected_path=rejected_path,
        rejected_log_lines=rejected_log_lines,
        rejected_log_matches=rejected_log_matches,
        run_at=ts,
        git_commit=git_commit,
    )

    base_name = f"run_{ts.strftime('%Y%m%d_%H%M')}.md"
    timestamped_path = reports_dir / base_name
    if timestamped_path.exists():
        idx = 1
        while (reports_dir / f"run_{ts.strftime('%Y%m%d_%H%M')}_{idx}.md").exists():
            idx += 1
        timestamped_path = reports_dir / f"run_{ts.strftime('%Y%m%d_%H%M')}_{idx}.md"

    timestamped_path.write_text(content, encoding="utf-8")

    latest_path = reports_dir / "latest.md"
    latest_path.write_text(content, encoding="utf-8")

    return timestamped_path, latest_path
