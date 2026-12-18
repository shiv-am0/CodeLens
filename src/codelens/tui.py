"""Full-screen terminal adapter (`codelens tui`) over the same application services as the CLI.

Textual is an optional extra, so only `cli.tui` imports this module. Every screen reads through
`application.Browser` and generates through `generation.Analysis`, so the TUI follows the CLI's
rules: stored reads never need the network, offline mode blocks capture from GitHub and all
inference, and one session generates one answer at a time. The generation modules are imported
only when the user generates, so browsing never loads them.

Generation runs in a worker thread. Streamed text reaches the screen through
`call_from_thread`, and Escape sets an event that makes the stream callback raise `Cancelled`,
which saves the partial answer as cancelled. The cancel takes effect at the next streamed text.

Repository and model text is untrusted. It is shown as plain text: widgets are built with
`markup=False` or from rich `Text`/`Syntax` objects, notifications pass `markup=False`, control
characters are escaped with `printable`, and links in saved answers are not opened.
"""

import sqlite3
import threading
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import ClassVar

from rich.syntax import Syntax
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding, BindingType
from textual.command import DiscoveryHit, Hit, Hits, Provider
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
from .domain import MAX_FILES, Cancelled, GenerationError, Missing, PolicyError, Record, printable
from .records import render, transcript, write_new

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


class SessionCommands(Provider):
    """Ctrl+P commands for the open session: generate, show, search, ask, export and switch."""

    def commands(self) -> list[tuple[str, Callable[[], object], str]]:
        screen = self.screen
        assert isinstance(screen, SessionView)
        items: list[tuple[str, Callable[[], object], str]] = [
            ("Generate all sections", screen.action_generate_all, "Completed sections are reused."),
        ]
        for name in SECTIONS:
            items += [
                (f"Generate {name}", partial(screen.generate_section, name, False), "Reuses a saved answer."),
                (
                    f"Regenerate {name}",
                    partial(screen.generate_section, name, True),
                    "Ignores saved answers.",
                ),
                (f"Show {name}", partial(screen.show_named, name), "Open the saved answer."),
            ]
        items += [
            ("Search the snapshot", screen.action_search, ""),
            ("Ask a question", partial(screen.action_tab, "chat-tab"), ""),
            ("Cancel generation", screen.action_cancel, "Keeps the partial answer."),
            ("Export Markdown", screen.action_export, "Writes codelens-<session>.md here."),
            ("Export diagram", partial(screen.action_export, True), "Writes codelens-<session>.mmd here."),
            ("Switch session", screen.action_switch, ""),
        ]
        return items

    async def discover(self) -> Hits:
        for name, command, help_text in self.commands():
            yield DiscoveryHit(name, command, help=help_text)

    async def search(self, query: str) -> Hits:
        matcher = self.matcher(query)
        for name, command, help_text in self.commands():
            score = matcher.match(name)
            if score > 0:
                yield Hit(score, matcher.highlight(name), command, help=help_text)


class SessionView(Screen[None]):
    """One session: the file tree beside Source, Search, Sections and Chat tabs."""

    COMMANDS = {SessionCommands}

    BINDINGS: ClassVar[list[BindingType]] = [
        Binding("s", "switch", "Sessions"),
        Binding("1", "tab('source-tab')", "Source"),
        Binding("2", "tab('search-tab')", "Search"),
        Binding("3", "tab('sections-tab')", "Sections"),
        Binding("4", "tab('chat-tab')", "Chat"),
        Binding("slash", "search", "Find"),
        Binding("g", "generate", "Generate"),
        Binding("r", "generate(True)", "Regenerate", show=False),
        Binding("G", "generate_all", "Generate all", show=False),
        Binding("escape", "cancel", "Cancel"),
        Binding("e", "export", "Export"),
        Binding("E", "export(True)", "Export diagram", show=False),
        Binding("n", "page(1)", "Next page", show=False),
        Binding("p", "page(-1)", "Previous page", show=False),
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
        self.stop = threading.Event()  # Set by Escape; checked by the worker's stream callback.
        self.busy = False  # One generation at a time, as the session lock enforces anyway.
        self.live: str | None = None  # The section (or "chat") currently streaming.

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
                        with VerticalScroll(id="section-scroll"):
                            yield Markdown(id="section", open_links=False)
                with TabPane("Chat", id="chat-tab"):
                    with VerticalScroll(id="chat-scroll"):
                        yield Markdown(id="transcript", open_links=False)
                        # The streaming answer gets its own widget: Markdown.append drops the
                        # block that was last before streaming began (here the reply heading).
                        yield Markdown(id="reply", open_links=False)
                    yield Input(placeholder="Ask about this snapshot, then press Enter", id="ask")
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
        self.columns = self.query_one("#sections", DataTable).add_columns("", "Section", "Status")
        self.fill_sections(meta.get("artifacts", []))
        self.show_transcript()
        self.query_one("#files", Tree).focus()

    def on_unmount(self) -> None:
        self.stop.set()  # Leaving the session cancels its generation; the partial answer is saved.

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
        """Add one row per section, or update the marks in place so the cursor stays put."""
        for name, state in section_states(artifacts).items():
            self.mark(name, state)

    def mark(self, name: str, state: str) -> None:
        table = self.query_one("#sections", DataTable)
        label = "not generated" if state == "none" else state
        if name in table.rows:
            table.update_cell(name, self.columns[0], MARKS[state])
            table.update_cell(name, self.columns[2], label)
        else:
            table.add_row(MARKS[state], name, label, key=name)

    def refresh_sections(self) -> None:
        meta = self.app_.attempt(self.app_.browser.resume, self.sid)
        if meta is not None:
            self.fill_sections(meta.get("artifacts", []))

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
        target = {
            "source-tab": "#source-scroll",
            "search-tab": "#query",
            "sections-tab": "#sections",
            "chat-tab": "#ask",
        }[tab]
        self.query_one(target).focus()

    def action_search(self) -> None:
        self.action_tab("search-tab")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        if event.input.id == "ask":
            self.ask_question(event.value)
            return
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
        name = event.row_key.value
        if event.data_table.id == "sections" and name is not None and name != self.live:
            self.show_section(name)

    def show_section(self, name: str) -> None:
        banner = self.query_one("#banner", Static)
        view = self.query_one("#section", Markdown)
        try:
            item = self.app_.browser.artifact(self.sid, name)
        except Missing:
            banner.update(
                f"{name} has not been generated yet. Press g to generate it (after codelens setup), "
                f"or run in a shell: codelens analyze {self.sid[:8]} --section {name}"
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

    def show_named(self, name: str) -> None:
        self.action_tab("sections-tab")
        self.query_one("#sections", DataTable).move_cursor(row=list(SECTIONS).index(name))

    def action_switch(self) -> None:
        self.app.pop_screen()

    # Generation

    def action_generate(self, regenerate: bool = False) -> None:
        cursor = self.query_one("#sections", DataTable).cursor_row
        self.generate_section(list(SECTIONS)[cursor], regenerate)

    def action_generate_all(self) -> None:
        self.begin(list(SECTIONS), regenerate=False)

    def generate_section(self, name: str, regenerate: bool) -> None:
        self.show_named(name)
        self.begin([name], regenerate)

    def begin(self, names: list[str], regenerate: bool) -> None:
        if self.claim():
            self.action_tab("sections-tab")
            self.generate(names, regenerate)

    def claim(self) -> bool:
        """Mark the screen busy, or say why another generation cannot start."""
        if self.busy:
            self.notify("A generation is running. Press Escape to cancel it.", markup=False)
            return False
        self.busy = True
        self.stop.clear()
        return True

    @work(thread=True, exit_on_error=False, group="generate")
    def generate(self, names: list[str], regenerate: bool) -> None:
        from .generation import Analysis  # Imported only when the user generates.

        def run() -> None:
            sections = Analysis(self.app_.browser).sections(self.sid, names, regenerate, self.streamed)
            for summary in sections:
                self.ui(self.section_done, summary)

        self.guarded(run)

    def ask_question(self, question: str) -> None:
        if not question.strip() or not self.claim():
            return
        self.query_one("#ask", Input).value = ""
        earlier = self.app_.attempt(self.app_.browser.history, self.sid) or []
        so_far = transcript(earlier) + "\n\n" if earlier else ""
        self.query_one("#transcript", Markdown).update(
            printable(f"{so_far}### You\n\n{question}\n\n### CodeLens")
        )
        self.query_one("#reply", Markdown).update("")
        self.ask(question)

    @work(thread=True, exit_on_error=False, group="generate")
    def ask(self, question: str) -> None:
        from .generation import Analysis  # Imported only when the user generates.

        self.guarded(
            lambda: Analysis(self.app_.browser).run(
                self.sid, "chat", question, on_text=partial(self.streamed, "chat")
            )
        )

    def guarded(self, job: Callable[[], object]) -> None:
        """Run a generation job in the worker thread; report its outcome on the UI thread."""
        try:
            job()
        except Cancelled:
            self.ui(self.notify, "Cancelled. The partial answer is saved.", markup=False)
        except Exception as exc:  # Expected errors and bugs alike: the worker must not end silently.
            self.ui(self.app_.report, exc)
        finally:
            self.ui(self.generation_over)

    def ui(self, callback: Callable[..., object], *args: object, **kwargs: object) -> None:
        """From the worker thread, run `callback` on the UI thread, unless this screen was closed.

        Leaving the session (or quitting) cancels the generation; its last updates then have
        no screen to draw on, and the saved record already holds the outcome.
        """
        if self.is_attached:
            self.app.call_from_thread(callback, *args, **kwargs)

    def streamed(self, section: str, delta: str) -> None:
        """The stream callback, called in the worker thread for each piece of text."""
        if self.stop.is_set():
            raise Cancelled
        self.ui(self.show_stream, section, delta)

    def show_stream(self, section: str, delta: str) -> None:
        if section == "chat":
            self.query_one("#reply", Markdown).append(printable(delta))
            self.query_one("#chat-scroll", VerticalScroll).scroll_end(animate=False)
            return
        if self.live != section:  # The first text of a section: clear the view for it.
            self.live = section
            self.mark(section, "running")
            self.query_one("#sections", DataTable).move_cursor(row=list(SECTIONS).index(section))
            self.query_one("#banner", Static).update(f"Generating {section}… Press Escape to cancel.")
            self.query_one("#section", Markdown).update("")
        self.query_one("#section", Markdown).append(printable(delta))
        self.query_one("#section-scroll", VerticalScroll).scroll_end(animate=False)

    def section_done(self, summary: Record) -> None:
        self.live = None
        self.refresh_sections()
        if summary["status"] == "failed":
            self.app_.report(GenerationError(f"{summary['section']}: {summary['error']}"))
        elif summary["cached"]:
            self.notify(f"{summary['section']}: reused the saved answer.", markup=False)
        self.show_section(summary["section"])

    def generation_over(self) -> None:
        self.busy = False
        self.live = None
        self.refresh_sections()
        self.show_transcript()
        table = self.query_one("#sections", DataTable)
        self.show_section(list(SECTIONS)[table.cursor_row])

    def action_cancel(self) -> None:
        if self.busy and not self.stop.is_set():
            self.stop.set()
            self.notify("Cancelling at the next streamed text…", markup=False)

    def show_transcript(self) -> None:
        messages = self.app_.attempt(self.app_.browser.history, self.sid) or []
        text = transcript(messages) if messages else "No questions yet. Type one below and press Enter."
        self.query_one("#transcript", Markdown).update(printable(text))
        self.query_one("#reply", Markdown).update("")

    # Export

    def action_export(self, diagram: bool = False) -> None:
        """Write the session's Markdown export, or its diagram, as a new file in the current folder."""
        browser = self.app_.browser
        path = Path.cwd() / f"codelens-{self.sid[:8]}.{'mmd' if diagram else 'md'}"
        try:
            if diagram:
                item = browser.artifact(self.sid, "diagram")
                if item["status"] != "complete":
                    raise PolicyError("No completed diagram to export.")
                text = item["body"]
            else:
                text = render(browser.archive(self.sid), "markdown")
            write_new(path, text)
        except FileExistsError:
            self.app_.report(PolicyError(f"{path} already exists. Move or delete it, then export again."))
        except EXPECTED as exc:
            self.app_.report(exc)
        else:
            self.notify(f"Exported {path}", markup=False)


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
    #chat-scroll { height: 1fr; }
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
