from types import SimpleNamespace

from src.pipeline import run_pipeline


def test_reconciliation_mismatch_exits_1_and_writes_failed_report(tmp_path, monkeypatch):
    raw_csv = tmp_path / "epraccur.csv"
    raw_csv.write_text("P00001,Practice One,ACTIVE,SW1A 1AA\n", encoding="utf-8")

    def fake_reader(_path):
        yield 1, {
            "practice_code": "P00001",
            "name": "Practice One",
            "status": "ACTIVE",
            "postcode": "SW1A 1AA",
        }

    def fake_mapper(_row_num, raw):
        return SimpleNamespace(model_dump=lambda: raw)

    monkeypatch.setattr("src.pipeline.count_source_records", lambda _p, has_header=False: 2)

    registry = {"epraccur": (fake_reader, fake_mapper, str(raw_csv), False)}
    loaded_path = tmp_path / "loaded.csv"
    rejected_path = tmp_path / "rejected.jsonl"
    reports_dir = tmp_path / "reports"

    code = run_pipeline(
        registry=registry,
        loaded_path=loaded_path,
        rejected_path=rejected_path,
        reports_dir=reports_dir,
    )

    assert code == 1
    assert not loaded_path.exists()
    latest = (reports_dir / "latest.md").read_text(encoding="utf-8")
    assert "**FAILED**" in latest
    assert "| `epraccur` | 2 | 1 | 0 | 1 | FAIL |" in latest


def test_quality_rule_qr03_duplicate_practice_code_exits_2(tmp_path):
    raw_csv = tmp_path / "epraccur.csv"
    raw_csv.write_text(
        "P00001,Practice One,ACTIVE,SW1A 1AA\nP00001,Practice Two,ACTIVE,SW1A 1AA\n",
        encoding="utf-8",
    )

    def fake_reader(_path):
        yield 1, {
            "source": "epraccur",
            "practice_code": "P00001",
            "name": "Practice One",
            "status": "ACTIVE",
            "postcode": "SW1A 1AA",
        }
        yield 2, {
            "source": "epraccur",
            "practice_code": "P00001",
            "name": "Practice Two",
            "status": "ACTIVE",
            "postcode": "SW1A 1AA",
        }

    def fake_mapper(row_num, raw):
        payload = {
            "source": "epraccur",
            "source_row": row_num,
            "practice_code": raw["practice_code"],
            "name": raw["name"],
            "status": raw["status"],
            "postcode": raw["postcode"],
            "patient_count": None,
            "quantity": None,
            "actual_cost": None,
            "snomed_code": None,
        }
        return SimpleNamespace(model_dump=lambda: payload)

    registry = {"epraccur": (fake_reader, fake_mapper, str(raw_csv), False)}
    loaded_path = tmp_path / "loaded.csv"
    rejected_path = tmp_path / "rejected.jsonl"
    reports_dir = tmp_path / "reports"

    code = run_pipeline(
        registry=registry,
        loaded_path=loaded_path,
        rejected_path=rejected_path,
        reports_dir=reports_dir,
    )

    assert code == 2
    assert loaded_path.exists()

def test_missing_file_exits_1_and_marks_source_fail_in_report(tmp_path):
    missing_csv = tmp_path / "does_not_exist.csv"

    def fake_reader(_path):
        yield from ()

    def fake_mapper(_row_num, raw):
        return SimpleNamespace(model_dump=lambda: raw)

    registry = {"registrations": (fake_reader, fake_mapper, str(missing_csv), True)}
    loaded_path = tmp_path / "loaded.csv"
    rejected_path = tmp_path / "rejected.jsonl"
    reports_dir = tmp_path / "reports"

    code = run_pipeline(
        registry=registry,
        loaded_path=loaded_path,
        rejected_path=rejected_path,
        reports_dir=reports_dir,
    )

    assert code == 1
    latest = (reports_dir / "latest.md").read_text(encoding="utf-8")
    assert "| `registrations` | 0 | 0 | 0 | 0 | FAIL |" in latest
