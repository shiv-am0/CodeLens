"""The ordered schema migration runner in persistence.connect."""

import sqlite3
from pathlib import Path

import pytest

from codelens import persistence
from codelens.domain import Locations, PolicyError


@pytest.fixture
def locations(tmp_path: Path) -> Locations:
    return Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")


def store(locations: Locations) -> Path:
    return locations.data / "codelens.sqlite3"


def version(path: Path) -> int:
    with sqlite3.connect(path) as db:
        result: int = db.execute("PRAGMA user_version").fetchone()[0]
        return result


def make_v1_store(locations: Locations) -> None:
    locations.data.mkdir(parents=True)
    with sqlite3.connect(store(locations)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        persistence.MIGRATIONS[0](db)
        db.execute("INSERT INTO repository(kind,source) VALUES('local','/old')")
        db.execute("PRAGMA user_version=1")


def test_new_store_gets_latest_schema_wal_and_private_file(locations: Locations) -> None:
    with persistence.connect(locations) as db:
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        tables = {row[0] for row in db.execute("SELECT name FROM sqlite_schema")}
    assert {"repository", "snapshot", "session", "generation", "artifact_link", "message"} <= tables
    assert version(store(locations)) == persistence.LATEST
    assert store(locations).stat().st_mode & 0o777 == 0o600
    assert not list(locations.data.glob("*.bak"))  # Nothing to back up for a new store.


def test_old_store_is_backed_up_then_upgraded_with_data_kept(locations: Locations) -> None:
    make_v1_store(locations)
    with persistence.connect(locations) as db:
        assert db.execute("SELECT source FROM repository").fetchone()[0] == "/old"
    assert version(store(locations)) == persistence.LATEST
    backup = locations.data / "codelens.v1.bak"
    assert version(backup) == 1
    with sqlite3.connect(backup) as db:
        assert db.execute("SELECT source FROM repository").fetchone()[0] == "/old"


def test_newer_store_is_rejected_unchanged(locations: Locations) -> None:
    locations.data.mkdir(parents=True)
    with sqlite3.connect(store(locations)) as db:
        db.execute(f"PRAGMA user_version={persistence.LATEST + 1}")
    with pytest.raises(PolicyError, match="newer"), persistence.connect(locations):
        pass
    assert version(store(locations)) == persistence.LATEST + 1


def test_failed_step_rolls_back_every_step(locations: Locations, monkeypatch: pytest.MonkeyPatch) -> None:
    make_v1_store(locations)

    def broken(db: sqlite3.Connection) -> None:
        db.execute("CREATE TABLE half_done(x)")
        raise sqlite3.OperationalError("simulated failure")

    monkeypatch.setattr(persistence, "MIGRATIONS", (*persistence.MIGRATIONS, broken))
    monkeypatch.setattr(persistence, "LATEST", len(persistence.MIGRATIONS))
    with pytest.raises(sqlite3.OperationalError, match="simulated"), persistence.connect(locations):
        pass
    assert version(store(locations)) == 1
    with sqlite3.connect(store(locations)) as db:
        names = {row[0] for row in db.execute("SELECT name FROM sqlite_schema")}
    assert "half_done" not in names and "generation" not in names
