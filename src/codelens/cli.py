"""Command adapter for the local repository browser."""

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Annotated

import typer

from .application import Browser
from .domain import GenerationError, Missing, PolicyError, Record, printable

app = typer.Typer(
    no_args_is_help=True, add_completion=False, help="Capture and browse local repository snapshots."
)
history = typer.Typer(no_args_is_help=True, help="Browse independent saved sessions.")
app.add_typer(history, name="sessions")
mcp_app = typer.Typer(no_args_is_help=True, help="Serve CodeLens to AI assistants over MCP.")
app.add_typer(mcp_app, name="mcp")
MCP_INSTALL = (
    "The MCP server needs the optional extra: pipx install 'codelens-terminal[mcp]' "
    "(or add it to an existing install: pipx inject codelens-terminal 'mcp>=2.3,<3')."
)
TUI_INSTALL = (
    "The terminal UI needs the optional extra: pipx install 'codelens-terminal[tui]' "
    "(or add it to an existing install: pipx inject codelens-terminal 'textual>=8.2,<9')."
)
Json = Annotated[bool, typer.Option("--json", help="Write one JSON result.")]
Offline = Annotated[bool, typer.Option("--offline", help="Block network operations.")]
Limit = Annotated[int, typer.Option(min=1, max=100)]
Offset = Annotated[int, typer.Option(min=0)]


def resolve_session(value: str) -> str:
    # Typer calls this for every SESSION argument before the command runs. It reads only the
    # local store, so it never needs the network; errors reach main()'s exit-code mapping.
    return Browser().resolve(value)


SessionId = Annotated[
    str,
    typer.Argument(
        callback=resolve_session,
        help="A session ID, a unique prefix of at least 6 characters, or `last` for the newest session.",
        show_default=False,
    ),
]
Render = Annotated[bool, typer.Option("--render", help="Format the Markdown for reading in the terminal.")]
# The PyPI distribution name. The command and the import name are both `codelens`.
DISTRIBUTION = "codelens-terminal"


def show_version(value: bool) -> None:
    """Print the installed distribution's version, the single source being pyproject.toml."""
    if not value:
        return
    from importlib.metadata import PackageNotFoundError, version

    try:
        installed = version(DISTRIBUTION)
    except PackageNotFoundError:  # Running from a source tree that was never installed.
        installed = "unknown (not installed)"
    typer.echo(f"codelens {installed}")
    raise typer.Exit()


@app.callback()
def root(
    version: Annotated[
        bool,
        typer.Option("--version", callback=show_version, is_eager=True, help="Show the version and exit."),
    ] = False,
) -> None:
    # Typer calls this before any command; it only hosts the global --version option.
    return


def display(result: Record | list[Record], as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(result))
        return
    rows = result if isinstance(result, list) else [result]
    if not rows:
        typer.echo("No results.")
    for row in rows:
        if "text" in row:
            typer.echo(f"{printable(row['path'])}  lines {row['start']}–{row['end']}")
            typer.echo(printable(row["text"].replace("\r\n", "\n")))
        else:
            for key, value in row.items():
                if value is not None:
                    typer.echo(f"{key}: {printable(value)}")
            typer.echo()


@app.command("open")
def open_repository(
    source: str, ref: str | None = None, offline: Offline = False, json_output: Json = False
) -> None:
    """Capture a directory or public GitHub repository and start a session."""
    display(Browser(offline).open(source, ref), json_output)


@app.command()
def refresh(session_id: SessionId, offline: Offline = False, json_output: Json = False) -> None:
    """Capture the source again. Changed content starts a linked session."""
    display(Browser(offline).refresh(session_id), json_output)


@history.command("list")
def list_sessions(
    limit: Limit = 50, offset: Offset = 0, offline: Offline = False, json_output: Json = False
) -> None:
    """List saved sessions, newest first."""
    display(Browser(offline).sessions(limit, offset), json_output)


@history.command()
def resume(session_id: SessionId, offline: Offline = False, json_output: Json = False) -> None:
    """Reopen a session and report its saved identity."""
    data = Browser(offline).resume(session_id)
    if json_output:
        display(data, True)
        return
    artifacts = data.pop("artifacts", [])
    messages = data.pop("messages", [])
    display(data, False)
    for item in artifacts:
        typer.echo(f"{item['section']}  version {item['id']}  {item['status']}")
    for message in messages:
        typer.echo(f"\n{message['role']} ({message['status']})\n{printable(message['content'])}")


@app.command()
def files(
    session_id: SessionId,
    limit: Limit = 50,
    offset: Offset = 0,
    offline: Offline = False,
    json_output: Json = False,
) -> None:
    """List paths and coverage from the saved snapshot."""
    display(Browser(offline).files(session_id, limit, offset), json_output)


@app.command()
def source(
    session_id: SessionId,
    path: str,
    start: int = 1,
    end: int | None = None,
    offline: Offline = False,
    json_output: Json = False,
) -> None:
    """Read an inclusive range of stored source lines."""
    display(Browser(offline).source(session_id, path, start, end), json_output)


@app.command()
def search(
    session_id: SessionId, query: str, limit: Limit = 10, offline: Offline = False, json_output: Json = False
) -> None:
    """Find matching chunks in the session's snapshot."""
    display(Browser(offline).search(session_id, query, limit), json_output)


@app.command()
def doctor(offline: Offline = False, json_output: Json = False) -> None:
    """Check local paths, SQLite, search capability and Git."""
    display(Browser(offline).doctor(), json_output)


@app.command()
def setup(
    provider: str | None = None,
    model: str | None = None,
    endpoint: str | None = None,
    input_bytes: int = 12000,
    output_tokens: int = 2048,
    json_output: Json = False,
) -> None:
    """Save user settings. Supply the OpenAI key through OPENAI_API_KEY."""
    from .settings import configure

    if sys.stdin.isatty():
        provider = provider or typer.prompt("Provider (openai or ollama)")
        model = model or typer.prompt("Model ID")
    if not provider or not model:
        raise ValueError("Provide both --provider and --model for noninteractive setup.")
    display(
        configure(Browser().locations, provider, model, endpoint, input_bytes, output_tokens), json_output
    )


@app.command()
def analyze(
    session_id: SessionId,
    section: str | None = None,
    all_sections: Annotated[bool, typer.Option("--all")] = False,
    regenerate: bool = False,
    offline: Offline = False,
    json_output: Json = False,
) -> None:
    """Generate one section or all eight. Rerun to reuse completed sections and retry failed ones."""
    from .context import SECTIONS
    from .generation import Analysis

    if all_sections == bool(section):
        raise ValueError("Choose exactly one of --section NAME and --all.")
    if section and section not in SECTIONS:
        raise ValueError("Available sections: " + ", ".join(SECTIONS))
    service = Analysis(Browser(offline))
    results: list[Record] = []
    # The check above guarantees exactly one of --all and --section was given.
    for name in SECTIONS if section is None else [section]:
        try:
            item = service.run(session_id, name, regenerate=regenerate)
        except KeyboardInterrupt:
            typer.echo("Cancelled. Completed sections and the current partial attempt are saved.", err=True)
            raise typer.Exit(130) from None
        except GenerationError as exc:
            # A bad response or provider reply affects only this section, so record it and go on.
            # Other errors (offline, lock held, unknown session, bad settings) apply to every
            # section, so they still stop the run and main() maps them to an exit code.
            typer.echo(f"{name}: failed: {printable(exc)}", err=True)
            results.append(
                {"section": name, "id": None, "status": "failed", "cached": False, "error": str(exc)}
            )
            continue
        summary = {k: item[k] for k in ("section", "id", "status", "cached")}
        results.append(summary)
        if not json_output:
            display(summary, False)
    if json_output:
        display(results, True)
    failed = [r["section"] for r in results if r["status"] == "failed"]
    if failed:
        typer.echo(f"Failed sections: {', '.join(failed)}. Rerun to retry them.", err=True)
        raise typer.Exit(1)


@app.command()
def ask(
    session_id: SessionId,
    question: str,
    request_id: str | None = None,
    offline: Offline = False,
    json_output: Json = False,
) -> None:
    """Stream a repository answer and persist both turns. Reuse a request ID for explicit replay."""
    from .generation import Analysis

    streamed = 0

    def emit(delta: str) -> None:
        nonlocal streamed
        streamed += len(delta)
        typer.echo(printable(delta), nl=False)

    try:
        result = Analysis(Browser(offline)).run(
            session_id, "chat", question, request_id=request_id, on_text=None if json_output else emit
        )
    except KeyboardInterrupt:
        typer.echo("\nCancelled. The partial turn is available in history.", err=True)
        raise typer.Exit(130) from None
    if json_output:
        display(result, True)
    else:
        typer.echo(printable(result["body"][streamed:]))


@app.command("history")
def conversation(
    session_id: SessionId, offline: Offline = False, json_output: Json = False, render: Render = False
) -> None:
    """Read the saved dialogue, including partial answers, in conversation order."""
    if render and json_output:
        raise ValueError("Choose either --render or --json.")
    messages = Browser(offline).history(session_id)
    if render:
        render_markdown(transcript(messages))
    else:
        display(messages, json_output)


def render_markdown(markdown: str) -> None:
    """Print Markdown formatted for the terminal.

    rich (also required by Typer) is imported only here, so other commands start as fast as
    before. Control characters are escaped first, so text that reached an answer cannot drive
    the terminal, and rich's Markdown renderer prints [style] markup literally. HTML comments,
    such as a README's citations, are hidden; the plain view still shows them.
    """
    from rich.console import Console
    from rich.markdown import Markdown

    Console().print(Markdown(printable(markdown)))


def transcript(messages: list[Record]) -> str:
    """The saved dialogue as Markdown, one heading per turn, marking unfinished answers."""
    turns = []
    for message in messages:
        speaker = "You" if message["role"] == "user" else "CodeLens"
        note = "" if message["status"] == "complete" else f" *({message['status']})*"
        turns.append(f"### {speaker}{note}\n\n{message['content']}")
    return "\n\n".join(turns) or "No messages yet."


def write_text(body: str) -> None:
    if sys.stdout.isatty():
        typer.echo(printable(body))
    else:
        sys.stdout.buffer.write(body.encode("utf-8"))


@app.command()
def show(
    session_id: SessionId,
    section: str,
    version: int | None = None,
    offline: Offline = False,
    json_output: Json = False,
    render: Render = False,
) -> None:
    """Read the last selected completed section, or inspect a specific version ID."""
    if render and json_output:
        raise ValueError("Choose either --render or --json.")
    item = Browser(offline).artifact(session_id, section, version)
    if json_output:
        display(item, True)
        return
    if item["status"] != "complete":
        typer.echo(f"Saved {item['status']} attempt {item['id']}: {item['error'] or ''}", err=True)
    if not render:
        write_text(item["body"])
    elif item["format"] == "mermaid":
        # A terminal cannot draw the diagram, so show its source and say how to render it.
        typer.echo(
            f"Diagram source below. To see it drawn: codelens export {printable(session_id)} "
            "--format mermaid --output diagram.mmd, then open it in a Mermaid viewer.",
            err=True,
        )
        render_markdown(f"```mermaid\n{item['body']}\n```")
    else:
        render_markdown(item["body"])


@app.command("export")
def export_session(
    session_id: SessionId, format: str = "markdown", output: Path | None = None, offline: Offline = False
) -> None:
    """Export saved text and source evidence. --output must name a new file."""
    from .records import render

    browser = Browser(offline)
    if format == "mermaid":
        diagram = browser.artifact(session_id, "diagram")
        if diagram["status"] != "complete":
            raise PolicyError("No completed diagram to export.")
        body = diagram["body"]
    else:
        body = render(browser.archive(session_id), format)
    if output is None:
        write_text(body)
    else:
        from tempfile import NamedTemporaryFile

        with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
            name = Path(tmp.name)
        try:
            name.write_bytes(body.encode("utf-8"))
            os.link(name, output)
        finally:
            name.unlink(missing_ok=True)


@mcp_app.command("serve")
def mcp_serve(
    allow: Annotated[
        list[Path] | None,
        typer.Option("--allow", help="Another folder the assistant may capture. Repeat for more."),
    ] = None,
    offline: Offline = False,
) -> None:
    """Run the MCP server on stdin/stdout for an AI assistant to launch.

    Local capture is limited to the folder the server starts in and any --allow folders.
    """
    try:
        from .mcp_server import serve
    except ModuleNotFoundError as exc:
        if (exc.name or "").partition(".")[0] in {"mcp", "pydantic"}:
            raise ValueError(MCP_INSTALL) from None
        raise
    serve([Path.cwd(), *(allow or [])], offline)


@app.command()
def tui(
    session_id: Annotated[
        str | None,
        typer.Argument(
            callback=lambda value: None if value is None else resolve_session(value),
            help="Open this session directly: an ID, a unique prefix or `last`. Omit to pick one.",
            show_default=False,
        ),
    ] = None,
    offline: Offline = False,
) -> None:
    """Browse sessions, files, search results and saved sections in a full-screen terminal app."""
    try:
        from .tui import run
    except ModuleNotFoundError as exc:
        if (exc.name or "").partition(".")[0] == "textual":
            raise ValueError(TUI_INSTALL) from None
        raise
    run(Browser(offline), session_id)


def main() -> None:
    try:
        app()
    except (ValueError, Missing, PolicyError, GenerationError, sqlite3.Error, OSError) as exc:
        typer.echo(printable(exc), err=True)
        codes = {ValueError: 2, Missing: 3, PolicyError: 4}
        code = next((code for kind, code in codes.items() if isinstance(exc, kind)), 1)
        sys.exit(code)
