"""Serialize one session's generation while leaving SQLite available to readers."""

import sqlite3
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import closing
from dataclasses import asdict
from uuid import uuid4

from . import context, persistence, records, settings
from .application import Browser
from .domain import Cancelled, Evidence, GenerationError, Message, PolicyError, Record


class Analysis:
    """Run one section or chat turn: cache lookup, request assembly, streaming and checkpointing."""

    def __init__(self, browser: Browser) -> None:
        self.browser = browser

    def sections(
        self,
        sid: str,
        names: Sequence[str],
        regenerate: bool = False,
        on_text: Callable[[str, str], None] | None = None,
    ) -> Iterator[Record]:
        """Generate `names` in order, yielding one summary per section.

        A GenerationError (a bad response or provider reply) affects only its section, so it
        is yielded as a failed summary and the run goes on. Any other error (offline, lock
        held, unknown session, missing settings, a cancel) applies to every section, so it
        stops the run. `on_text(section, delta)` receives streamed text.
        """
        for name in names:
            stream = None if on_text is None else (lambda delta, name=name: on_text(name, delta))
            try:
                item = self.run(sid, name, regenerate=regenerate, on_text=stream)
            except GenerationError as exc:
                yield {"section": name, "id": None, "status": "failed", "cached": False, "error": str(exc)}
                continue
            yield {k: item[k] for k in ("section", "id", "status", "cached")}

    def run(
        self,
        sid: str,
        section: str,
        question: str | None = None,
        regenerate: bool = False,
        request_id: str | None = None,
        on_text: Callable[[str], None] | None = None,
    ) -> Record:
        if section not in context.SECTIONS and section != "chat":
            raise ValueError("Choose a section: " + ", ".join(context.SECTIONS))
        if section == "chat" and (not question or not question.strip()):
            raise ValueError("Enter a question.")
        if request_id is not None and not 1 <= len(request_id) <= 128:
            raise ValueError("Request ID must be 1–128 characters.")
        with persistence.connect(self.browser.locations) as db:
            snapshot = persistence.session(db, sid)["snapshot_id"]
            with records.session_lock(self.browser.locations, sid) as acquired:
                if not acquired:
                    raise PolicyError("Generation in progress for this session. Retry after it finishes.")
                records.interrupted(db, sid)
                if request_id:
                    prior = db.execute(
                        "SELECT * FROM generation WHERE session_id=? AND request_id=?", (sid, request_id)
                    ).fetchone()
                    if prior:
                        if (prior["section"], prior["question"]) != (section, question):
                            raise ValueError("Request ID already belongs to a different request.")
                        if prior["status"] != "complete":
                            raise PolicyError(
                                f"Saved attempt is {prior['status']}. Use a new request ID to retry."
                            )
                        return dict(records.unpack(prior), cached=True)
                if self.browser.offline:
                    raise PolicyError("Offline mode blocks inference. Use show, history or export.")
                config = settings.load(self.browser.locations)
                history: list[sqlite3.Row] = []
                if section == "chat":
                    history = list(
                        reversed(
                            db.execute(
                                """SELECT question,body FROM generation WHERE session_id=?
                                AND section='chat' AND status='complete' ORDER BY id DESC LIMIT 32""",
                                (sid,),
                            ).fetchall()
                        )
                    )
                else:
                    # Look the answer up before selecting evidence: the key does not need it.
                    key = context.section_key(snapshot, section, asdict(config))
                    hit = None
                    if not regenerate:
                        hit = db.execute(
                            """SELECT * FROM generation WHERE cache_key=? AND status='complete'
                                          ORDER BY id DESC LIMIT 1""",
                            (key,),
                        ).fetchone()
                    if hit:
                        with persistence.writer(db):
                            db.execute("INSERT OR REPLACE INTO artifact_link VALUES(?,?)", (sid, hit["id"]))
                        return dict(records.unpack(hit), session_id=sid, cached=True)
                messages, evidence = context.request(
                    db, snapshot, section, question, history, config.input_bytes
                )
                if section == "chat":  # Chat turns are never served from the cache.
                    key = context.signature(
                        [snapshot, section, messages, evidence, asdict(config), context.PROMPT_VERSION]
                    )
                with persistence.writer(db):
                    gid = persistence.insert(
                        db,
                        """INSERT INTO generation(session_id,snapshot_id,section,question,
                        request_id,cache_key,settings,prompt_version,evidence,status,format)
                        VALUES(?,?,?,?,?,?,?,?,?,'running',?)""",
                        (
                            sid,
                            snapshot,
                            section,
                            question,
                            request_id or uuid4().hex,
                            key,
                            context.encode(asdict(config)),
                            context.PROMPT_VERSION,
                            context.encode(evidence),
                            "mermaid" if section == "diagram" else "markdown",
                        ),
                    )
                    if section != "chat":
                        db.execute("INSERT INTO artifact_link VALUES(?,?)", (sid, gid))
                return self._generate(db, gid, config, messages, section, evidence, on_text)

    @staticmethod
    def _generate(
        db: sqlite3.Connection,
        gid: int,
        config: settings.Settings,
        messages: list[Message],
        section: str,
        evidence: Sequence[Evidence],
        on_text: Callable[[str], None] | None,
    ) -> Record:
        """Stream into the 'running' row `gid`, checkpointing at most every 0.25 s.

        Each checkpoint is a short autocommit UPDATE, so readers in other
        processes see partial text while no write transaction spans a network
        read. Any exception, including Ctrl+C, records the partial body with a
        failed or cancelled status before propagating.
        """
        from .providers import stream  # Imported only when inference actually runs.

        body = ""
        usage: str | None = None
        checkpoint = 0.0
        try:
            with closing(stream(config, messages)) as events:
                for event in events:
                    if event.usage is not None:
                        usage = context.encode(event.usage)
                    if event.text:
                        body += event.text
                        if len(body) > 2_000_000:
                            raise GenerationError("Response exceeded local output limit.")
                        if time.monotonic() >= checkpoint:
                            db.execute(
                                "UPDATE generation SET body=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                                (body, gid),
                            )
                            checkpoint = time.monotonic() + 0.25
                        if on_text:
                            on_text(event.text)
                    if event.done:
                        break
                else:
                    raise GenerationError("Stream ended without a completion event.")
            final = context.finish(body, section, evidence)
            db.execute(
                """UPDATE generation SET body=?,status='complete',usage=?,updated_at=CURRENT_TIMESTAMP
                       WHERE id=?""",
                (final, usage, gid),
            )
        except BaseException as exc:
            status = "cancelled" if isinstance(exc, (KeyboardInterrupt, Cancelled)) else "failed"
            error = str(exc) if isinstance(exc, (GenerationError, PolicyError)) else status
            db.execute(
                """UPDATE generation SET body=?,status=?,error=?,usage=?,updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND status='running'""",
                (body, status, error, usage, gid),
            )
            raise
        return dict(
            records.unpack(db.execute("SELECT * FROM generation WHERE id=?", (gid,)).fetchone()), cached=False
        )
