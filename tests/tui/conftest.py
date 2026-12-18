import socket
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from codelens import persistence
from codelens.application import Browser
from codelens.domain import Record
from codelens.tui import CodeLensApp

# A file with markup and a terminal escape, to prove both are shown literally.
HOSTILE = "def handler():\n    return '[bold]loud[/bold] \x1b[31mred'\n"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


class NoProvider:
    """Fail any import of the generation modules: browsing must never load them."""

    def find_spec(self, fullname: str, path: object, target: object = None) -> None:
        if fullname in {"codelens.providers", "codelens.settings", "codelens.generation"}:
            raise AssertionError(f"Browsing imported {fullname}")


@pytest.fixture(autouse=True)
def offline_reads(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> Iterator[None]:
    """An isolated store, no sockets and no provider imports for every TUI test.

    Tests marked `generates` may import the generation modules; they replace the provider
    stream with a fake, and sockets stay blocked.
    """
    monkeypatch.setenv("CODELENS_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CODELENS_OFFLINE", raising=False)

    def deny(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("Unexpected network access")

    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "getaddrinfo", deny)
    if request.node.get_closest_marker("generates"):
        yield
        return
    for name in ("codelens.providers", "codelens.settings", "codelens.generation"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    guard = NoProvider()
    sys.meta_path.insert(0, guard)
    yield
    sys.meta_path.remove(guard)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "src").mkdir(parents=True)
    (root / "src" / "big.py").write_text("".join(f"line_{n} = {n}\n" for n in range(1, 451)))
    (root / "src" / "routes.py").write_text("def list_items():\n    return []\n")
    (root / "[bold]odd.py").write_text(HOSTILE)
    (root / "data.bin").write_bytes(b"\x00\x01binary")
    return root


class Recorder(CodeLensApp):
    """The app, keeping every notification so tests can read what the user was told."""

    def __init__(self, browser: Browser, session: str | None = None) -> None:
        super().__init__(browser, session)
        self.messages: list[str] = []

    def notify(self, message: str, **kwargs: Any) -> None:
        self.messages.append(message)
        super().notify(message, **kwargs)


def save(sid: str, section: str, status: str, body: str, error: str | None = None) -> int:
    """Store a generation for `section` the way generation.Analysis would, linked to the session."""
    browser = Browser()
    with persistence.connect(browser.locations) as db:
        snapshot = persistence.session(db, sid)["snapshot_id"]
        with persistence.writer(db):
            gid = persistence.insert(
                db,
                """INSERT INTO generation(session_id,snapshot_id,section,request_id,cache_key,settings,
                prompt_version,evidence,status,format,body,error) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    sid,
                    snapshot,
                    section,
                    f"{section}-{status}",
                    f"test:{section}:{status}",
                    '{"provider": "openai", "model": "test"}',
                    "test",
                    "[]",
                    status,
                    "mermaid" if section == "diagram" else "markdown",
                    body,
                    error,
                ),
            )
            db.execute("INSERT INTO artifact_link VALUES(?,?)", (sid, gid))
    return gid


def host_answer(sid: str) -> Record:
    """Save an assistant's cited `api` answer through the MCP use case, with a markup-like host name."""
    browser = Browser()
    found = browser.evidence(sid, section="api")
    first = next(e for e in found["evidence"] if e["path"] == "src/routes.py")
    item = {"label": first["label"], "path": first["path"], "start": first["start"], "end": first["end"]}
    return browser.save_artifact(
        sid,
        found["snapshot_id"],
        "api",
        f"`list_items` returns [bold]an empty list[/bold] [{first['label']}].",
        [item],
        "host-1",
        host="[bold]assistant",
    )
