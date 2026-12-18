"""Pilot tests: the TUI driven by key presses against a real, isolated store."""

from pathlib import Path

import pytest
from conftest import Recorder, host_answer, save
from rich.syntax import Syntax
from textual.pilot import Pilot
from textual.widgets import DataTable, Input, Markdown, Static, TabbedContent, Tree
from textual.widgets.tree import TreeNode

from codelens.application import Browser
from codelens.domain import Record
from codelens.tui import MARKS, Picker, SessionView, first_line, section_states

pytestmark = pytest.mark.anyio
SIZE = (140, 40)


def title(screen: SessionView) -> str:
    return str(screen.query_one("#source-title", Static).content)


def code(screen: SessionView) -> str:
    view = screen.query_one("#source", Static).content
    assert isinstance(view, Syntax)
    return view.code


async def open_file(pilot: Pilot[None], screen: SessionView, path: str) -> None:
    """Move the tree cursor to `path` and press Enter, as a user would."""
    tree: Tree[Record] = screen.query_one("#files", Tree)
    tree.focus()
    for node in tree.root.children:
        node.expand_all()
    await pilot.pause()
    node: TreeNode[Record] | None = None
    for line in range(tree.last_line + 1):
        candidate = tree.get_node_at_line(line)
        if candidate is not None and candidate.data is not None and candidate.data["path"] == path:
            node = candidate
            break
    assert node is not None, path
    tree.move_cursor(node)
    await pilot.press("enter")
    await pilot.pause()


async def test_picker_lists_sessions_and_opens_one_with_arrows(repo: Path) -> None:
    browser = Browser()
    older = browser.open(str(repo))["session_id"]
    newer = browser.open(str(repo))["session_id"]
    app = Recorder(Browser())
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert isinstance(app.screen, Picker)
        table = app.screen.query_one("#sessions", DataTable)
        assert [key.value for key in table.rows] == [newer, older]  # newest first
        await pilot.press("down", "enter")
        await pilot.pause()
        assert isinstance(app.screen, SessionView)
        assert app.screen.sid == older


async def test_capture_from_the_picker_opens_the_new_session(repo: Path) -> None:
    app = Recorder(Browser())
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert app.screen.query_one("#capture", Input).has_focus  # no sessions yet
        await pilot.press(*str(repo), "enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert isinstance(app.screen, SessionView)
        assert app.screen.sid == Browser().resolve("last")


async def test_source_pages_through_a_long_file(repo: Path) -> None:
    sid = Browser().open(str(repo))["session_id"]
    app = Recorder(Browser(), sid)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, SessionView)
        await open_file(pilot, screen, "src/big.py")
        assert "lines 1–200 of 450" in title(screen)
        assert code(screen).startswith("line_1 = 1\n")
        await pilot.press("n")
        assert "lines 201–400 of 450" in title(screen)
        await pilot.press("n")
        assert "lines 401–450 of 450" in title(screen)
        await pilot.press("n")  # already at the end
        assert "lines 401–450 of 450" in title(screen)
        await pilot.press("p")
        assert "lines 201–400 of 450" in title(screen)
        assert code(screen).startswith("line_201 = 201\n")


async def test_excluded_files_are_marked_and_not_opened(repo: Path) -> None:
    sid = Browser().open(str(repo))["session_id"]
    app = Recorder(Browser(), sid)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, SessionView)
        await open_file(pilot, screen, "data.bin")
        assert any("excluded from text capture" in m for m in app.messages)
        assert screen.path is None


async def test_search_jumps_to_the_hit_and_highlights_it(repo: Path) -> None:
    sid = Browser().open(str(repo))["session_id"]
    app = Recorder(Browser(), sid)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, SessionView)
        await pilot.press("slash")
        assert screen.query_one("#query", Input).has_focus
        await pilot.press(*"list_items", "enter")
        await pilot.pause()
        hits = screen.query_one("#hits", DataTable)
        assert hits.has_focus and hits.row_count == 1
        await pilot.press("enter")
        await pilot.pause()
        assert screen.query_one("#tabs", TabbedContent).active == "source-tab"
        assert screen.path == "src/routes.py"
        view = screen.query_one("#source", Static).content
        assert isinstance(view, Syntax) and view.highlight_lines == {1, 2}


async def test_sections_show_status_partial_attempts_and_raw_mermaid(repo: Path) -> None:
    sid = Browser().open(str(repo))["session_id"]
    host_answer(sid)
    save(sid, "readme", "failed", "Half an answer", error="Provider rejected the request.")
    save(sid, "diagram", "complete", "flowchart TD\n  A --> B")
    app = Recorder(Browser(), sid)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, SessionView)
        await pilot.press("3")
        await pilot.pause()
        table = screen.query_one("#sections", DataTable)
        assert table.has_focus and screen.query_one("#tabs", TabbedContent).active == "sections-tab"
        assert screen.query_one("#tabs").region.right <= SIZE[0]  # the tabs fit beside the tree
        marks = {str(table.get_row(key)[1]): str(table.get_row(key)[0]) for key in table.rows}
        assert marks["api"] == MARKS["complete"]
        assert marks["readme"] == MARKS["failed"]
        assert marks["database"] == MARKS["none"]

        async def select(name: str) -> tuple[str, str]:
            table.move_cursor(row=table.get_row_index(name))
            await pilot.press("enter")
            await pilot.pause()
            banner = str(screen.query_one("#banner", Static).render())
            return banner, screen.query_one("#section", Markdown).source

        banner, body = await select("api")
        assert "Saved by [bold]assistant over MCP." in banner  # markup stays literal
        assert "[bold]an empty list[/bold]" in body
        banner, body = await select("readme")
        assert "Saved failed attempt" in banner and "Provider rejected the request." in banner
        assert body == "Half an answer"
        banner, body = await select("diagram")
        assert "codelens export" in banner
        assert body == "```mermaid\nflowchart TD\n  A --> B\n```"
        banner, body = await select("database")
        assert "has not been generated yet" in banner and body == ""
        assert f"codelens analyze {sid[:8]} --section database" in banner


async def test_repository_text_is_shown_literally(repo: Path) -> None:
    sid = Browser().open(str(repo))["session_id"]
    app = Recorder(Browser(), sid)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, SessionView)
        await open_file(pilot, screen, "[bold]odd.py")
        assert "[bold]odd.py" in title(screen)
        text = code(screen)
        assert "[bold]loud[/bold]" in text
        assert "\x1b" not in text and "\\x1b[31m" in text  # the escape is printed, not obeyed
        await pilot.press("slash", *"loud", "enter")
        await pilot.pause()
        assert str(screen.query_one("#hits", DataTable).get_row_at(0)[0]) == "[bold]odd.py"


async def test_tab_moves_focus_and_s_switches_sessions(repo: Path) -> None:
    browser = Browser()
    first = browser.open(str(repo))["session_id"]
    second = browser.open(str(repo))["session_id"]
    app = Recorder(Browser(), second)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, SessionView)
        assert screen.query_one("#files", Tree).has_focus
        await pilot.press("tab")
        assert not screen.query_one("#files", Tree).has_focus
        await pilot.press("shift+tab")
        assert screen.query_one("#files", Tree).has_focus
        await pilot.press("s")
        await pilot.pause()
        assert isinstance(app.screen, Picker)
        await pilot.press("down", "enter")
        await pilot.pause()
        assert isinstance(app.screen, SessionView) and app.screen.sid == first
        await pilot.press("q")
        await pilot.pause()
    assert not app.is_running


async def test_offline_shows_a_badge_and_blocks_github_capture(repo: Path) -> None:
    sid = Browser().open(str(repo))["session_id"]
    app = Recorder(Browser(offline=True))
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        app.screen.query_one("#capture", Input).focus()
        await pilot.press(*"https://github.com/pallets/click", "enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert any("Offline mode blocks GitHub capture" in m for m in app.messages)
        assert isinstance(app.screen, Picker)
        app.open_session(sid)
        await pilot.pause()
        assert "OFFLINE" in app.screen.sub_title


async def test_an_unknown_session_is_reported_and_the_picker_stays() -> None:
    app = Recorder(Browser(), "0" * 32)
    async with app.run_test(size=SIZE) as pilot:
        await pilot.pause()
        assert isinstance(app.screen, Picker)
        assert "Session not found." in app.messages


def test_section_states_prefer_a_completed_version() -> None:
    artifacts = [
        {"section": "api", "status": "complete"},
        {"section": "api", "status": "failed"},
        {"section": "readme", "status": "failed"},
        {"section": "readme", "status": "cancelled"},
    ]
    states = section_states(artifacts)
    assert states["api"] == "complete"  # a later failure does not hide the completed answer
    assert states["readme"] == "cancelled"  # otherwise the latest attempt
    assert states["database"] == "none"
    assert list(states) == list(section_states([]))  # every section, in the standard order


def test_first_line_previews_one_trimmed_escaped_line() -> None:
    assert first_line("\n   \n  def f():\n    pass\n") == "def f():"
    assert first_line("x" * 100, width=10) == "x" * 9 + "…"
    assert first_line("\x1b[2J") == "\\x1b[2J"
    assert first_line("") == ""
