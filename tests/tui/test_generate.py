"""Pilot tests for generating, chatting, cancelling, exporting and the command palette.

The provider stream is replaced by a scripted fake (never a real model), and sockets stay blocked.
"""

import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from conftest import Recorder, save
from textual.pilot import Pilot
from textual.widgets import DataTable, Markdown

from codelens import providers, records, settings
from codelens.application import Browser
from codelens.context import SECTIONS
from codelens.providers import Event
from codelens.tui import MARKS, SessionView

pytestmark = [pytest.mark.anyio, pytest.mark.generates]
SIZE = (140, 40)
CITED = ["The routes ", "are listed here [E1]."]
UNCITED = ["A long answer that cites nothing. " * 20]
DIAGRAM = ["flowchart TD\n  %% [E1]\n  ", "A --> B\n"]


class Fake:
    """A provider stream that plays scripted replies and can pause before its second chunk."""

    def __init__(self, *replies: list[str]) -> None:
        self.replies = iter(replies)
        self.gate: threading.Event | None = None

    def stream(self, config: Any, messages: Any) -> Iterator[Event]:
        for index, chunk in enumerate(next(self.replies)):
            if index == 1 and self.gate is not None:
                assert self.gate.wait(10), "test never released the stream"
            yield Event(text=chunk)
        yield Event(done=True)


@pytest.fixture
def session(repo: Path) -> str:
    browser = Browser()
    settings.configure(browser.locations, "ollama", "fake-model", None, 12000, 2048)
    return str(browser.open(str(repo))["session_id"])


def fake(monkeypatch: pytest.MonkeyPatch, *replies: list[str]) -> Fake:
    stream = Fake(*replies)
    monkeypatch.setattr(providers, "stream", stream.stream)
    return stream


async def opened(pilot: Pilot[None]) -> SessionView:
    await pilot.pause()
    screen = pilot.app.screen
    assert isinstance(screen, SessionView)
    return screen


async def finish(pilot: Pilot[None]) -> None:
    await pilot.app.workers.wait_for_complete()
    await pilot.pause()


async def until(pilot: Pilot[None], condition: Any) -> None:
    for _ in range(100):
        if condition():
            return
        await pilot.pause(0.05)
    raise AssertionError("condition never became true")


def marks(screen: SessionView) -> dict[str, str]:
    table = screen.query_one("#sections", DataTable)
    return {name: str(table.get_row(name)[0]) for name in SECTIONS}


async def test_g_streams_a_section_and_marks_it_complete(
    session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake(monkeypatch, CITED)
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        screen = await opened(pilot)
        await pilot.press("3", "g")
        await finish(pilot)
        assert marks(screen)["overview"] == MARKS["complete"]
        body = screen.query_one("#section", Markdown).source
        assert body.startswith("The routes are listed here [E1].") and "[E1] " in body  # with references
    assert Browser().artifact(session, "overview")["status"] == "complete"


async def test_escape_cancels_mid_stream_and_keeps_the_partial_answer(
    session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream = fake(monkeypatch, CITED)
    stream.gate = threading.Event()
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        screen = await opened(pilot)
        await pilot.press("3", "g")
        await until(pilot, lambda: screen.live == "overview")
        assert marks(screen)["overview"] == MARKS["running"]
        assert screen.query_one("#section", Markdown).source == "The routes "
        await pilot.press("escape")
        stream.gate.set()
        await finish(pilot)
        assert marks(screen)["overview"] == MARKS["cancelled"]
        assert "Cancelled. The partial answer is saved." in app.messages
        assert not screen.busy
    saved = Browser().artifact(session, "overview")
    assert saved["status"] == "cancelled" and saved["body"].startswith("The routes ")


async def test_leaving_the_session_cancels_its_generation(
    session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream = fake(monkeypatch, CITED)
    stream.gate = threading.Event()
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        screen = await opened(pilot)
        await pilot.press("3", "g")
        await until(pilot, lambda: screen.live == "overview")
        await pilot.press("s")  # back to the picker
        stream.gate.set()
        await finish(pilot)
    assert Browser().artifact(session, "overview")["status"] == "cancelled"


async def test_generate_all_goes_on_after_one_bad_answer(
    session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    replies = {name: CITED for name in SECTIONS} | {"folders": UNCITED, "diagram": DIAGRAM}
    fake(monkeypatch, *replies.values())
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        screen = await opened(pilot)
        await pilot.press("G")
        await finish(pilot)
        states = marks(screen)
        assert states["folders"] == MARKS["failed"]
        assert all(states[name] == MARKS["complete"] for name in SECTIONS if name != "folders")
        assert any(m.startswith("folders: Response needs valid supplied citations") for m in app.messages)


async def test_a_second_generation_waits_and_a_saved_answer_is_reused(
    session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream = fake(monkeypatch, CITED)
    stream.gate = threading.Event()
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        screen = await opened(pilot)
        await pilot.press("3", "g")
        await until(pilot, lambda: screen.live == "overview")
        await pilot.press("g")
        assert "A generation is running. Press Escape to cancel it." in app.messages
        stream.gate.set()
        await finish(pilot)
        await pilot.press("g")  # same section again: the cache answers, no stream is needed
        await finish(pilot)
        assert "overview: reused the saved answer." in app.messages


async def test_chat_streams_an_answer_into_the_transcript(
    session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    stream = fake(monkeypatch, ["Items come from ", "`list_items` [E1]."])
    stream.gate = threading.Event()
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        screen = await opened(pilot)
        await pilot.press("4")
        assert "No questions yet" in screen.query_one("#transcript", Markdown).source
        await pilot.press(*"Where do items come from?", "enter")
        await until(pilot, lambda: screen.live is None and screen.query_one("#reply", Markdown).source)
        # Mid-stream, both headings ("You" and "CodeLens") are still drawn above the reply.
        blocks = screen.query_one("#transcript", Markdown).children
        headings = [block for block in blocks if type(block).__name__ == "MarkdownH3"]
        assert len(headings) == 2
        assert screen.query_one("#reply", Markdown).source == "Items come from "
        stream.gate.set()
        await finish(pilot)
        text = screen.query_one("#transcript", Markdown).source
        assert "### You\n\nWhere do items come from?" in text
        assert "### CodeLens\n\nItems come from `list_items` [E1]." in text
    assert [m["role"] for m in Browser().history(session)] == ["user", "assistant"]


async def test_offline_missing_settings_and_a_held_lock_are_reported(
    session: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake(monkeypatch, CITED)
    app = Recorder(Browser(offline=True), session)
    async with app.run_test(size=SIZE) as pilot:
        await opened(pilot)
        await pilot.press("g")
        await finish(pilot)
        assert any("Offline mode blocks inference" in m for m in app.messages)

    browser = Browser()
    app = Recorder(browser, session)
    with records.session_lock(browser.locations, session) as acquired:
        assert acquired  # as if another codelens process were generating in this session
        async with app.run_test(size=SIZE) as pilot:
            await opened(pilot)
            await pilot.press("g")
            await finish(pilot)
            assert any("Generation in progress for this session" in m for m in app.messages)

    (browser.locations.config / "generation.json").unlink()
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        await opened(pilot)
        await pilot.press("g")
        await finish(pilot)
        assert any("Run codelens setup" in m for m in app.messages)


async def test_export_writes_new_files_and_refuses_to_overwrite(
    session: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    save(session, "diagram", "complete", "flowchart TD\n  A --> B")
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        await opened(pilot)
        await pilot.press("e", "E")
        markdown = tmp_path / f"codelens-{session[:8]}.md"
        diagram = tmp_path / f"codelens-{session[:8]}.mmd"
        assert markdown.read_text().startswith(f"# CodeLens session {session}")
        assert diagram.read_text() == "flowchart TD\n  A --> B"
        await pilot.press("e")
        assert any(m.endswith("already exists. Move or delete it, then export again.") for m in app.messages)
    assert markdown.read_text().startswith("# CodeLens session")  # unchanged


async def test_the_palette_runs_a_generate_command(session: str, monkeypatch: pytest.MonkeyPatch) -> None:
    fake(monkeypatch, CITED)
    app = Recorder(Browser(), session)
    async with app.run_test(size=SIZE) as pilot:
        screen = await opened(pilot)
        await pilot.press("ctrl+p")
        await pilot.pause()
        await pilot.press(*"Generate api")
        await pilot.pause(0.3)
        await pilot.press("enter")
        await finish(pilot)
        assert marks(screen)["api"] == MARKS["complete"]
