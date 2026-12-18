"""In-process tests of Analysis.sections and cancellation, with a scripted fake provider stream."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from codelens import providers, settings
from codelens.application import Browser
from codelens.domain import Cancelled, PolicyError
from codelens.generation import Analysis
from codelens.providers import Event

CITED = "The `items` route lists items [E1]."
UNCITED = "A long answer that cites nothing at all. " * 20


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv("CODELENS_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("CODELENS_OFFLINE", raising=False)
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "routes.py").write_text("@app.get('/items')\ndef items():\n    return []\n")
    browser = Browser()
    settings.configure(browser.locations, "ollama", "fake-model", None, 12000, 2048)
    return str(browser.open(str(repo))["session_id"])


def script(monkeypatch: pytest.MonkeyPatch, *replies: list[str]) -> None:
    """Replace the provider stream: each call streams the next reply's chunks, then completes."""
    queue = iter(replies)

    def stream(config: Any, messages: Any) -> Iterator[Event]:
        for chunk in next(queue):
            yield Event(text=chunk)
        yield Event(done=True)

    monkeypatch.setattr(providers, "stream", stream)


def test_a_cancel_saves_the_partial_answer_as_cancelled(
    session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    script(monkeypatch, ["The first part. ", "The rest [E1]."])
    seen: list[str] = []

    def stop_after_first(delta: str) -> None:
        seen.append(delta)
        raise Cancelled

    with pytest.raises(Cancelled):
        Analysis(Browser()).run(session, "overview", on_text=stop_after_first)
    saved = Browser().artifact(session, "overview")
    assert (saved["status"], saved["body"], saved["error"]) == ("cancelled", "The first part. ", "cancelled")
    assert seen == ["The first part. "]


def test_sections_continue_after_a_bad_answer(session: str, monkeypatch: pytest.MonkeyPatch) -> None:
    script(monkeypatch, [CITED], [UNCITED], ["Folders ", "are cited [E1]."])
    streamed: list[tuple[str, str]] = []
    summaries = list(
        Analysis(Browser()).sections(
            session, ["overview", "architecture", "folders"], on_text=lambda s, d: streamed.append((s, d))
        )
    )
    assert [(s["section"], s["status"]) for s in summaries] == [
        ("overview", "complete"),
        ("architecture", "failed"),
        ("folders", "complete"),
    ]
    assert "citations" in summaries[1]["error"]
    assert streamed[0] == ("overview", CITED) and streamed[-1] == ("folders", "are cited [E1].")


def test_sections_stop_on_errors_that_affect_every_section(session: str) -> None:
    run = Analysis(Browser(offline=True)).sections(session, ["overview", "architecture"])
    with pytest.raises(PolicyError, match="Offline mode blocks inference"):
        next(run)
