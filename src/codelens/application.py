"""Local application boundary. Only explicit online GitHub capture uses a transport."""

import os
import shutil
import sqlite3
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import ingestion, persistence, records
from .domain import Locations, PolicyError, Record


class Browser:
    """Use cases shared by every adapter. Each call opens its own short-lived connection."""

    def __init__(self, offline: bool = False, locations: Locations | None = None) -> None:
        self.locations = locations or Locations.configured()
        self.offline = offline or os.environ.get("CODELENS_OFFLINE", "").lower() in {"1", "true", "yes"}

    def open(self, source: str, ref: str | None = None, parent: Record | None = None) -> Record:
        if "://" in source or source.startswith("git@"):
            canonical = ingestion.github_identity(source)
            if self.offline:
                raise PolicyError("Offline mode blocks GitHub capture. Resume a saved session.")
            capture = ingestion.remote_capture(canonical, ref)
        else:
            if ref is not None:
                raise ValueError("--ref applies to GitHub sources.")
            capture = ingestion.local_capture(Path(source).expanduser().resolve(), self.locations)
        with persistence.connect(self.locations) as db:
            return persistence.publish(db, capture, ref, parent)

    def refresh(self, sid: str) -> Record:
        parent = self._read(persistence.session, sid)
        return self.open(parent["source"], parent["ref"], parent)

    def resume(self, sid: str) -> Record:
        return self._session_read(records.resume, sid)

    def archive(self, sid: str) -> Record:
        return self._session_read(records.saved, sid)

    def history(self, sid: str) -> list[Record]:
        return self._session_read(records.history, sid)

    def artifact(self, sid: str, section: str, version: int | None = None) -> Record:
        return self._session_read(records.linked, sid, section, version)

    def _session_read[T](self, operation: Callable[..., T], sid: str, *args: Any) -> T:
        """Read saved records in one transaction after classifying abandoned generations."""
        with persistence.connect(self.locations) as db:
            persistence.session(db, sid)
            records.recover(db, self.locations, sid)
            with db:
                db.execute("BEGIN")
                return operation(db, sid, *args)

    def resolve(self, value: str) -> str:
        """The full session ID for a full ID, `last` or a unique prefix."""
        return self._read(persistence.resolve_session, value)

    def sessions(self, limit: int = 50, offset: int = 0) -> list[Record]:
        return self._read(persistence.sessions, limit, offset)

    def files(self, sid: str, limit: int = 50, offset: int = 0) -> list[Record]:
        return self._read(persistence.file_list, sid, limit, offset)

    def source(self, sid: str, path: str, start: int = 1, end: int | None = None) -> Record:
        return self._read(persistence.source, sid, path, start, end)

    def search(self, sid: str, query: str, limit: int = 10) -> list[Record]:
        return self._read(persistence.search, sid, query, limit)

    def _read[T](self, operation: Callable[..., T], *args: Any) -> T:
        with persistence.connect(self.locations) as db:
            return operation(db, *args)

    def doctor(self) -> Record:
        with persistence.connect(self.locations) as db:
            return dict(
                database=str(self.locations.data / "codelens.sqlite3"),
                config=str(self.locations.config),
                cache=str(self.locations.cache),
                schema=db.execute("PRAGMA user_version").fetchone()[0],
                journal=db.execute("PRAGMA journal_mode").fetchone()[0],
                sqlite=sqlite3.sqlite_version,
                git=shutil.which("git"),
                retrieval="fts5"
                if persistence.has_fts(db) and persistence.index_present(db)
                else "bounded lexical scan",
                offline=self.offline,
            )
