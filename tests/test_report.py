import json
from src.quality import RuleResult
from src.report import count_rejection_reasons, render_report, write_run_reports


def test_rejection_breakdown_parses_field_and_type(tmp_path):
    rejected_file = tmp_path / "rejected.jsonl"
    entries = [
        {
            "source": "registrations",
            "source_row": 12,
            "reasons": ["Field 'patient_count' with value -5: Value should be greater than 0"],
            "raw_record": {"practice_code": "A81001", "patient_count": "-5"},
        },
        {
            "source": "epraccur",
            "source_row": 44,
            "reasons": ["Field 'status' with value 'OPEN': Input should be 'ACTIVE' or 'INACTIVE'"],
            "raw_record": {"practice_code": "A81002", "status": "OPEN"},
        },
        {
            "source": "epd",
            "source_row": 99,
            "reasons": ["Field 'practice_code' with value '': String should have at least 1 character"],
            "raw_record": {"practice_code": ""},
        },
    ]
    rejected_file.write_text(
        "\n".join(json.dumps(e) for e in entries) + "\n",
        encoding="utf-8",
    )

    total, counts = count_rejection_reasons(rejected_file)
    assert total == 3
    assert counts["patient_count_negative"] == 1
    assert counts["status_invalid"] == 1
    assert counts["practice_code_blank"] == 1
    assert "unknown_error" not in counts

    md = render_report(
        source_stats={"epd": {"read": 1, "loaded": 0, "rejected": 1}},
        overall_status="PASS",
        rule_results=[
            RuleResult(
                id="QR-01",
                name="Sample rule",
                severity="error",
                passed=True,
                failed_count=0,
                total=1,
            )
        ],
        runtime_seconds=0.25,
        rejected_path=rejected_file,
    )
    assert "`patient_count_negative` | 1 | 33.3%" in md
    assert "`status_invalid` | 1 | 33.3%" in md
    assert "`practice_code_blank` | 1 | 33.3%" in md


def test_write_run_reports_creates_latest_and_non_overwriting_timestamped(tmp_path):
    from datetime import datetime, timezone

    ts = datetime(2026, 11, 28, 13, 0, tzinfo=timezone.utc)
    rejected_file = tmp_path / "rejected.jsonl"
    rejected_file.write_text("", encoding="utf-8")

    p1, latest1 = write_run_reports(
        source_stats={"epd": {"read": 10, "loaded": 10, "rejected": 0}},
        overall_status="PASS",
        rule_results=[],
        runtime_seconds=1.1,
        reports_dir=tmp_path,
        rejected_path=rejected_file,
        run_at=ts,
        git_commit="abc1234",
    )
    p2, latest2 = write_run_reports(
        source_stats={"epd": {"read": 12, "loaded": 12, "rejected": 0}},
        overall_status="FAIL",
        rule_results=[],
        runtime_seconds=1.2,
        reports_dir=tmp_path,
        rejected_path=rejected_file,
        run_at=ts,
        git_commit="abc1234",
    )

    assert p1.name == "run_20261128_1300.md"
    assert p2.name == "run_20261128_1300_1.md"
    assert p1.exists() and p2.exists()
    assert latest1 == latest2 == tmp_path / "latest.md"
    assert "**FAIL**" in latest2.read_text(encoding="utf-8")

def test_render_report_reconciliation_fail_row(tmp_path):
    report = render_report(
        source_stats={
            "epd": {
                "read": 10,
                "loaded": 8,
                "rejected": 2,
                "source_rows": 11,
                "failed": True,
            }
        },
        overall_status="FAILED",
        rule_results=[],
        runtime_seconds=0.12,
        rejected_path=tmp_path / "rejected.jsonl",
    )

    assert "| `epd` | 11 | 8 | 2 | 1 | FAIL |" in report