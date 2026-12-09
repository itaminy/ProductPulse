import json
import os
from pathlib import Path

import pytest

from analytics import Analytics
from pipelines.orchestration import readiness, source_path, write_report


def test_source_is_confined_to_mount(tmp_path):
    root = tmp_path / "sources"
    valid = root / "small" / "clean"
    valid.mkdir(parents=True)
    (valid / "manifest.json").touch()
    (tmp_path / "manifest.json").touch()
    assert source_path(root, "small/clean") == valid
    for relative in ("../", "missing", str(tmp_path), "."):
        with pytest.raises(ValueError, match="source mount"):
            source_path(root, relative)


def test_report_export_is_isolated_and_replaceable(tmp_path, monkeypatch):
    monkeypatch.setenv("PRODUCTPULSE_REPORT_DIR", str(tmp_path))
    first = Path(write_report("../unsafe", "activity", [{"dau": 1}], "json"))
    other = Path(write_report("another", "activity", [{"dau": 2}], "json"))
    assert first.parent.parent == other.parent.parent == tmp_path
    assert first.parent != other.parent
    assert first == Path(write_report("../unsafe", "activity", [{"dau": 3}], "json"))
    assert json.loads(first.read_text(encoding="utf-8")) == [{"dau": 3}]
    assert list(first.parent.iterdir()) == [first]


def test_readiness_distinguishes_migrated_and_empty_postgresql():
    migrated = os.getenv("TEST_API_EMPTY_DATABASE_URL")
    empty = os.getenv("TEST_API_UNMIGRATED_DATABASE_URL")
    if not migrated or not empty:
        pytest.skip("Set the dedicated migrated and unmigrated test database URLs.")
    with Analytics(migrated).snapshot() as conn:
        readiness(conn)
    with Analytics(empty).snapshot() as conn:
        with pytest.raises(RuntimeError, match="requires the current Alembic migration"):
            readiness(conn)
