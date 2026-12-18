"""Full-screen terminal adapter (`codelens tui`) over the same application services as the CLI.

Textual is an optional extra, so only `cli.tui` imports this module. Every screen reads through
`application.Browser`, so the TUI follows the CLI's rules: stored reads never need the network,
and offline mode blocks GitHub capture.

Repository and model text is untrusted. It is shown as plain text: widgets are built with
`markup=False` or from rich `Text`/`Syntax` objects, notifications pass `markup=False`, control
characters are escaped with `printable`, and links in saved answers are not opened.
"""

import sqlite3
from collections.abc import Callable
from typing import ClassVar

from rich.syntax import Syntax
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.containers import Horizontal, ScrollableContainer, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import (
    DataTable,
    Footer,
    Header,
    Input,
    Markdown,
    Static,
    TabbedContent,
    TabPane,
    Tree,
)
from textual.widgets.tree import TreeNode

from .application import Browser
from .context import SECTIONS
from .domain import MAX_FILES, GenerationError, Missing, PolicyError, Record, printable

# Errors a user action can cause. They become notifications; anything else is a bug and
# reaches Textual's own error screen.
EXPECTED = (Missing, PolicyError, ValueError, GenerationError, sqlite3.Error, OSError)
PAGE = 200  # Lines per source page: persistence.source reads at most 200 lines per call.
MARKS = {
    "complete": "✓",
    "failed": "✗",
    "cancelled": "⏸",
    "interrupted": "⏸",
    "running": "⋯",
    "none": "·",
}


def section_states(artifacts: list[Record]) -> dict[str, str]:
    """The status `show` would display for each section: complete if any version is, else the latest.

    `artifacts` are a session's linked generations in link order, as `Browser.resume` lists them.
    """
    states = dict.fromkeys(SECTIONS, "none")
    for item in artifacts:
        if states.get(item["section"]) != "complete":
            states[item["section"]] = item["status"]
    return states


def first_line(text: str, width: int = 80) -> str:
    """A one-line preview of a search hit."""
    line = next((line.strip() for line in text.splitlines() if line.strip()), "")
    return printable(line if len(line) <= width else line[: width - 1] + "…")


class Picker(Screen[None]):
    """Saved sessions, newest first, and a box to capture a new folder or GitHub repository."""

    BINDINGS: ClassVar[list[BindingType]] = [Binding("q", "app.quit", "Quit")]

    def compose(self) -> ComposeResult:
        yield Header()
        yield Input(placeholder="Capture a folder path or GitHub URL, then press Enter", id="capture")
        yield DataTable(id="sessions", cursor_type="row", zebra_stripes=True)
        yield Static(id="empty", markup=False)
        yield Footer()

    def on_mount(self) -> None:
        self.query_one("#sessions", DataTable).add_columns("Source", "Ref", "Created", "Session")
        self.reload()

    def on_screen_resume(self) -> None:
        self.reload()

    def reload(self) -> None:
        table = self.query_one("#sessions", DataTable)
        table.clear()
        rows = self.app_.attempt(self.app_.browser.sessions, 200) or []
        for row in rows:
            table.add_row(
                Text(printable(row["source"])),
                Text(printable(row["ref"] or "")),
                Text(str(row["created_at"])),
                Text(row["session_id"][:8]),
                key=row["session_id"],
            )
        self.query_one("#empty", Static).update(
            "" if rows else "No saved sessions yet. Type a folder path or GitHub URL above."
        )
        (table if rows else self.query_one("#capture", Input)).focus()

    @property
    def app_(self) -> "CodeLensApp":
        assert isinstance(self.app, CodeLensApp)
        return self.app

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        if event.row_key.value is not None:
            self.app_.open_session(event.row_key.value)

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.value.strip():
            self.notify("Capturing…", markup=False)
            self.capture(event.value.strip())

    @work(thread=True, exit_on_error=False, exclusive=True)
    def capture(self, source: str) -> None:
        """Capture off the UI thread: a GitHub download or a large folder can take seconds."""
        try:
            record = self.app_.browser.open(source)
        except EXPECTED as exc:
            self.app.call_from_thread(self.app_.report, exc)
            return
        self.app.call_from_thread(self.app_.open_session, record["session_id"])


class SessionView(Screen[None]):
    """One session: the snapshot's file tree beside source, search and saved-section tabs."""

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("s", "switch", "Sessions"),
        Binding("1", "tab('source-tab')", "Source"),
        Binding("2", "tab('search-tab')", "Search"),
        Binding("3", "tab('sections-tab')", "Sections"),
        Binding("slash", "search", "Find"),
        Binding("n", "page(1)", "Next page"),
        Binding("p", "page(-1)", "Previous page"),
        Binding("q", "app.quit", "Quit"),
    ]

    def __init__(self, sid: str) -> None:
        super().__init__()
        self.sid = sid
        self.path: str | None = None
        self.start = 1
        self.end = 0
        self.line_count = 0
        self.hits: list[Record] = []

    @property
    def app_(self) -> "CodeLensApp":
        assert isinstance(self.app, CodeLensApp)
        return self.app

    def compose(self) -> ComposeResult:
        yield Header()
        with Horizontal():
            yield Tree("files", id="files")
            with TabbedContent(id="tabs"):
                with TabPane("Source", id="source-tab"):
                    yield Static("Select a file in the tree.", id="source-title", markup=False)
                    with ScrollableContainer(id="source-scroll"):
                        yield Static(id="source", markup=False)
                with TabPane("Search", id="search-tab"):
                    yield Input(placeholder="Search this snapshot, then press Enter", id="query")
                    yield DataTable(id="hits", cursor_type="row")
                with TabPane("Sections", id="sections-tab"), Horizontal():
                    yield DataTable(id="sections", cursor_type="row")
                    with Vertical(id="section-pane"):
                        yield Static(id="banner", markup=False)
                        with VerticalScroll():
                            yield Markdown(id="section", open_links=False)
        yield Footer()

    def on_mount(self) -> None:
        browser = self.app_.browser
        meta = self.app_.attempt(browser.resume, self.sid)
        if meta is None:
            self.app.pop_screen()
            return
        badge = " · OFFLINE" if browser.offline else ""
        self.title = printable(meta["source"])
        self.sub_title = f"session {self.sid[:8]} · snapshot {meta['snapshot_id'][:8]}{badge}"
        self.fill_tree(self.app_.attempt(browser.files, self.sid, MAX_FILES) or [])
        self.query_one("#hits", DataTable).add_columns("Path", "Lines", "Match")
        sections = self.query_one("#sections", DataTable)
        sections.add_columns("", "Section", "Status")
        self.fill_sections(meta.get("artifacts", []))
        self.query_one("#files", Tree).focus()

    def fill_tree(self, rows: list[Record]) -> None:
        """Build folder nodes from the stored paths; excluded files are dimmed and say why."""
        tree: Tree[Record] = self.query_one("#files", Tree)
        tree.root.expand()
        folders: dict[str, TreeNode[Record]] = {"": tree.root}
        for row in rows:
            parts = row["path"].split("/")
            for depth in range(1, len(parts)):
                key = "/".join(parts[:depth])
                if key not in folders:
                    folders[key] = folders["/".join(parts[: depth - 1])].add(
                        Text(printable(parts[depth - 1]))
                    )
            label = Text(printable(parts[-1]))
            if row["coverage"] != "full":
                label = Text(f"{printable(parts[-1])} ({row['coverage']})", style="dim")
            folders["/".join(parts[:-1])].add_leaf(label, data=row)

    def fill_sections(self, artifacts: list[Record]) -> None:
        table = self.query_one("#sections", DataTable)
        table.clear()
        for name, state in section_states(artifacts).items():
            table.add_row(MARKS[state], name, "not generated" if state == "none" else state, key=name)

    # Source

    def on_tree_node_selected(self, event: Tree.NodeSelected[Record]) -> None:
        row = event.node.data
        if row is None:
            return  # A folder: Textual expands or collapses it.
        if row["coverage"] != "full":
            self.app_.report(PolicyError(f"{row['path']} was excluded from text capture: {row['coverage']}"))
            return
        self.show_source(row["path"])

    def show_source(self, path: str, start: int = 1, highlight: range = range(0)) -> None:
        read = self.app_.attempt(self.app_.browser.source, self.sid, path, start)
        if read is None:
            return
        self.path, self.start, self.end, self.line_count = (
            path,
            read["start"],
            read["end"],
            read["line_count"],
        )
        text = printable(read["text"].replace("\r\n", "\n"))
        where = (
            f"lines {read['start']}–{read['end']} of {read['line_count']}" if read["end"] else "empty file"
        )
        self.query_one("#source-title", Static).update(f"{printable(path)}  ·  {where}  ·  n/p: page")
        self.query_one("#source", Static).update(
            Syntax(
                text,
                Syntax.guess_lexer(path, text),
                line_numbers=True,
                start_line=max(1, read["start"]),
                highlight_lines=set(highlight),
                word_wrap=False,
            )
        )
        self.query_one("#tabs", TabbedContent).active = "source-tab"
        self.query_one("#source-scroll", ScrollableContainer).scroll_home(animate=False)

    def action_page(self, step: int) -> None:
        if self.path is None:
            return
        if step > 0 and self.end < self.line_count:
            self.show_source(self.path, self.end + 1)
        elif step < 0 and self.start > 1:
            self.show_source(self.path, max(1, self.start - PAGE))

    # Search

    def action_tab(self, tab: str) -> None:
        """Show a tab and focus its main widget, so arrow keys work there at once."""
        self.query_one("#tabs", TabbedContent).active = tab
        target = {"source-tab": "#source-scroll", "search-tab": "#query", "sections-tab": "#sections"}[tab]
        self.query_one(target).focus()

    def action_search(self) -> None:
        self.action_tab("search-tab")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        table = self.query_one("#hits", DataTable)
        table.clear()
        self.hits = self.app_.attempt(self.app_.browser.search, self.sid, event.value, 50) or []
        for index, hit in enumerate(self.hits):
            table.add_row(
                Text(printable(hit["path"])),
                f"{hit['start']}–{hit['end']}",
                Text(first_line(hit["text"])),
                key=str(index),
            )
        if self.hits:
            table.focus()
        else:
            self.notify("No matches.", markup=False)

    # Sections

    def on_data_table_row_selected(self, event: DataTable.RowSelected) -> None:
        key = event.row_key.value
        if key is None:
            return
        if event.data_table.id == "hits":
            hit = self.hits[int(key)]
            self.show_source(hit["path"], hit["start"], range(hit["start"], hit["end"] + 1))
            # Focus must leave the search tab, or TabbedContent switches back to the tab holding it.
            self.query_one("#source-scroll", ScrollableContainer).focus()
        elif event.data_table.id == "sections":
            self.show_section(key)

    def on_data_table_row_highlighted(self, event: DataTable.RowHighlighted) -> None:
        if event.data_table.id == "sections" and event.row_key.value is not None:
            self.show_section(event.row_key.value)

    def show_section(self, name: str) -> None:
        banner = self.query_one("#banner", Static)
        view = self.query_one("#section", Markdown)
        try:
            item = self.app_.browser.artifact(self.sid, name)
        except Missing:
            banner.update(
                f"{name} has not been generated yet. The terminal UI shows saved answers; "
                f"to generate this one, run in a shell: codelens analyze {self.sid[:8]} --section {name}"
            )
            view.update("")
            return
        except EXPECTED as exc:
            self.app_.report(exc)
            return
        notes = []
        if item["status"] != "complete":
            notes.append(f"Saved {item['status']} attempt {item['id']}: {printable(item['error'] or '')}")
        if item["origin"] == "mcp":
            host = (item["settings"] or {}).get("host") or "an AI assistant"
            notes.append(f"Saved by {printable(host)} over MCP.")
        body = printable(item["body"] or "")
        if item["format"] == "mermaid":
            notes.append(
                "Mermaid source. To draw it: "
                f"codelens export {self.sid[:8]} --format mermaid --output diagram.mmd"
            )
            body = f"```mermaid\n{body}\n```"
        banner.update("\n".join(notes))
        view.update(body)

    def action_switch(self) -> None:
        self.app.pop_screen()


class CodeLensApp(App[None]):
    """Start on the session picker, or directly on one session when the command names it."""

    TITLE = "CodeLens"
    CSS = """
    #files { width: 34%; min-width: 24; border-right: solid $panel; }
    #tabs { width: 1fr; }
    #source { width: auto; }  /* as wide as the longest line, so long lines scroll sideways */
    #source-title, #banner { padding: 0 1; color: $text-muted; }
    #sections { width: 34; }
    #section-pane { width: 1fr; padding-left: 1; }
    #empty { padding: 1 2; color: $text-muted; }
    """

    def __init__(self, browser: Browser, session: str | None = None) -> None:
        super().__init__()
        self.browser = browser
        self.initial = session

    def on_mount(self) -> None:
        self.push_screen(Picker())
        if self.initial:
            self.open_session(self.initial)

    def open_session(self, sid: str) -> None:
        self.push_screen(SessionView(sid))

    def report(self, exc: BaseException) -> None:
        self.notify(printable(exc), severity="error", markup=False, timeout=8)

    def attempt[**P, T](self, operation: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T | None:
        """Run a Browser call; show an expected failure as a notification and return None."""
        try:
            return operation(*args, **kwargs)
        except EXPECTED as exc:
            self.report(exc)
            return None


def run(browser: Browser, session: str | None = None) -> None:
    CodeLensApp(browser, session).run()
