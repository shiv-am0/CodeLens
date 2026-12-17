"""Local application boundary. Only explicit online GitHub capture uses a transport."""

import os
import re
import shutil
import sqlite3
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any
from uuid import uuid4

from . import context, ingestion, persistence, records
from .domain import Evidence, GenerationError, Locations, PolicyError, Record

MAX_EVIDENCE = 50  # Passages one saved answer may cite.
MAX_BUDGET = 32 * 1024  # Bytes of source a single evidence request may return.


def inside(path: Path, roots: Sequence[Path]) -> bool:
    """True when `path` lies within one of `roots`. Both sides are resolved real paths,
    so a symlink inside a root cannot point capture somewhere else."""
    real = path.expanduser().resolve()
    return any(real.is_relative_to(root.expanduser().resolve()) for root in roots)


class Browser:
    """Use cases shared by every adapter. Each call opens its own short-lived connection."""

    def __init__(self, offline: bool = False, locations: Locations | None = None) -> None:
        self.locations = locations or Locations.configured()
        self.offline = offline or os.environ.get("CODELENS_OFFLINE", "").lower() in {"1", "true", "yes"}

    def open(
        self,
        source: str,
        ref: str | None = None,
        parent: Record | None = None,
        allowed_roots: Sequence[Path] | None = None,
    ) -> Record:
        """Capture a local directory or public GitHub revision and start a session.

        `allowed_roots`, when given, limits local capture to those folders. The MCP
        server passes it so an assistant cannot snapshot arbitrary folders.
        """
        if "://" in source or source.startswith("git@"):
            canonical = ingestion.github_identity(source)
            if self.offline:
                raise PolicyError("Offline mode blocks GitHub capture. Resume a saved session.")
            capture = ingestion.remote_capture(canonical, ref)
        else:
            if ref is not None:
                raise ValueError("--ref applies to GitHub sources.")
            if allowed_roots is not None and not inside(Path(source), allowed_roots):
                folders = ", ".join(str(root) for root in allowed_roots)
                raise PolicyError(
                    f"Local capture is limited to: {folders}. Start the server with --allow PATH."
                )
            capture = ingestion.local_capture(Path(source).expanduser().resolve(), self.locations)
        with persistence.connect(self.locations) as db:
            return persistence.publish(db, capture, ref, parent)

    def refresh(self, sid: str, allowed_roots: Sequence[Path] | None = None) -> Record:
        parent = self._read(persistence.session, sid)
        return self.open(parent["source"], parent["ref"], parent, allowed_roots)

    def evidence(
        self, sid: str, section: str | None = None, question: str | None = None, budget: int = 16000
    ) -> Record:
        """The labelled source passages CodeLens would send a model for a section or a
        question, without calling one. An assistant cites them as [E1], [E2] ..."""
        if (section is None) == (question is None):
            raise ValueError("Give exactly one of a section or a question.")
        if section is not None and section not in context.SECTIONS:
            raise ValueError("Choose a section: " + ", ".join(context.SECTIONS))
        if not 2048 <= budget <= MAX_BUDGET:
            raise ValueError(f"Budget must be 2048-{MAX_BUDGET} bytes.")
        with persistence.connect(self.locations) as db:
            snapshot = persistence.session(db, sid)["snapshot_id"]
            _, passages = context.request(db, snapshot, section or "chat", question, [], budget)
        return dict(
            session_id=sid, snapshot_id=snapshot, section=section, question=question, evidence=passages
        )

    def save_artifact(
        self,
        sid: str,
        snapshot_id: str,
        section: str,
        content: str,
        evidence: Sequence[Record],
        request_id: str,
        host: str | None = None,
        model: str | None = None,
    ) -> Record:
        """Save a section answer written by an assistant (MCP host) and return a receipt.

        The answer must cite the given evidence as [E1], [E2] ... Each evidence item
        names a path and inclusive line range; the stored lines are read back from the
        snapshot, so what is saved is always the exact source, never the host's copy.
        The same request ID with the same content returns the original receipt.
        """
        if section not in context.SECTIONS:
            raise ValueError("Choose a section: " + ", ".join(context.SECTIONS))
        if not 1 <= len(request_id) <= 128:
            raise ValueError("Request ID must be 1-128 characters.")
        if not 1 <= len(evidence) <= MAX_EVIDENCE:
            raise ValueError(f"Give 1-{MAX_EVIDENCE} evidence passages.")
        provenance = {"host": (host or "")[:100] or None, "model": (model or "")[:100] or None}
        with persistence.connect(self.locations) as db:
            current = persistence.session(db, sid)["snapshot_id"]
            if snapshot_id != current:
                raise ValueError("snapshot_id does not match the session's snapshot. Read it again first.")
            passages = [_stored_passage(db, sid, current, item) for item in evidence]
            if len({p["label"] for p in passages}) != len(passages):
                raise ValueError("Evidence labels must be unique.")
            try:
                body = context.finish(content, section, passages)
            except GenerationError as exc:
                raise ValueError(str(exc)) from None
            with persistence.writer(db):
                prior = db.execute(
                    "SELECT * FROM generation WHERE session_id=? AND request_id=?", (sid, request_id)
                ).fetchone()
                if prior is not None:
                    if (prior["section"], prior["body"], prior["origin"]) != (section, body, "mcp"):
                        raise ValueError("Request ID already belongs to a different saved answer.")
                    return _receipt(prior, created=False)
                gid = persistence.insert(
                    db,
                    """INSERT INTO generation(session_id,snapshot_id,section,request_id,cache_key,body,
                    status,origin,format,settings,prompt_version,evidence)
                    VALUES(?,?,?,?,?,?,'complete','mcp',?,?,'host',?)""",
                    (
                        sid,
                        current,
                        section,
                        request_id,
                        f"host:{uuid4().hex}",  # Never equals a section cache key.
                        body,
                        "mermaid" if section == "diagram" else "markdown",
                        context.encode(provenance),
                        context.encode(passages),
                    ),
                )
                db.execute("INSERT INTO artifact_link VALUES(?,?)", (sid, gid))
                row = db.execute("SELECT * FROM generation WHERE id=?", (gid,)).fetchone()
        return _receipt(row, created=True)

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


def _stored_passage(db: sqlite3.Connection, sid: str, snapshot: str, item: Record) -> Evidence:
    """Validate one host evidence item and return it with the exact stored text."""
    label, path, start, end = item.get("label"), item.get("path"), item.get("start"), item.get("end")
    if not isinstance(label, str) or not re.fullmatch(r"E\d+", label):
        raise ValueError("Evidence labels look like E1, E2, ...")
    if not isinstance(path, str) or not isinstance(start, int) or not isinstance(end, int):
        raise ValueError(f"{label}: give a path and integer start and end lines.")
    read = persistence.source(db, sid, path, start, end)  # Missing / PolicyError / ValueError
    if read["end"] != end:
        raise ValueError(f"{label}: {path} has {read['line_count']} lines.")
    chunk = db.execute(
        """SELECT chunk.id FROM chunk JOIN file ON file.id=chunk.file_id
           WHERE file.snapshot_id=? AND file.path=? AND chunk.start<=? AND chunk.end>=? LIMIT 1""",
        (snapshot, path, start, start),
    ).fetchone()
    if chunk is None:
        raise ValueError(f"{label}: {path} has no stored lines to cite.")
    return {
        "label": label,
        "path": path,
        "start": start,
        "end": end,
        "chunk_id": chunk[0],
        "text": read["text"],
    }


def _receipt(row: sqlite3.Row, created: bool) -> Record:
    return dict(
        id=row["id"],
        session_id=row["session_id"],
        snapshot_id=row["snapshot_id"],
        section=row["section"],
        request_id=row["request_id"],
        status=row["status"],
        origin=row["origin"],
        created=created,
    )
