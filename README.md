# CodeLens

**Understand any codebase from your terminal.**

CodeLens is a command-line tool that captures a repository into a local snapshot, searches it offline, and writes citation-backed explanations of its architecture, API, database and more using OpenAI or a local Ollama model. Every answer cites the exact files and lines it used.

**Website:** https://code-lens-chi.vercel.app · **PyPI:** [`codelens-terminal`](https://pypi.org/project/codelens-terminal/)

- **Local and offline-first.** Snapshots, search and saved answers live in SQLite on your machine. Reading them never needs the network.
- **Grounded answers.** Eight analysis sections and a chat, each citing `path:Lstart-Lend` evidence. Uncited answers are rejected.
- **Many languages.** Evidence selection recognises routes, entry points and models in Python, JavaScript/TypeScript, Java, Go and Rust.
- **Your choice of model.** OpenAI (cloud) or Ollama (fully local).
- **A terminal UI.** `codelens tui` browses sessions, files and search results, and generates, chats and exports in one full-screen view.
- **Works with your AI assistant.** An MCP server lets Claude Code, Codex and other MCP clients search snapshots, read exact lines and save cited answers.

## Requirements

- Python 3.12 or newer (tested on 3.12, 3.13 and 3.14).
- Linux or macOS. Capture uses descriptor-relative file access and generation uses file locks, so Windows is not supported yet.
- Git, to respect a repository's ignore rules and to capture GitHub revisions.

## Install

CodeLens is published on PyPI as [`codelens-terminal`](https://pypi.org/project/codelens-terminal/); the command it installs is `codelens`. Install it with [pipx](https://pipx.pypa.io) or [uv](https://docs.astral.sh/uv/). Both put the command on your PATH in its own isolated environment:

```bash
pipx install codelens-terminal
# or
uv tool install codelens-terminal
```

Plain `pip install codelens-terminal` works too, inside a virtual environment.

**Other installs.** Run `pipx upgrade codelens-terminal` to upgrade. To try the latest unreleased code, use `pipx install git+https://github.com/shiv-am0/CodeLens`.

Check the installation:

```bash
codelens --version
codelens doctor
```

## Quick start

```bash
# 1. Capture a repository: a local directory, or a public GitHub repository
#    (codelens open https://github.com/octocat/Hello-World --ref master).
codelens open .

# 2. Browse and search it offline. `last` means the session you just opened.
codelens files last --limit 20
codelens search last "repository"
codelens source last README.md --start 1 --end 20 --offline

# 3. Choose a model, then generate analysis and ask questions.
export OPENAI_API_KEY=...            # only for OpenAI
codelens setup --provider openai --model "$OPENAI_MODEL"
codelens analyze last --all
codelens show last overview --render
codelens ask last "Where does a repository snapshot get saved?"

# 4. Export what you saved.
codelens export last --format markdown --offline --output analysis.md
```

## Capturing and browsing

```bash
codelens sessions list
codelens sessions resume SESSION --offline
codelens files SESSION --limit 20 --offset 0
codelens search SESSION "repository"
codelens source SESSION README.md --start 1 --end 20 --offline
codelens refresh SESSION
```

- **Sessions.** Each `open` starts an independent session. `refresh` returns the same session for an identical snapshot, or a new linked session when the source changed.
- **Naming a session.** Wherever `SESSION` appears, use the full ID printed by `open`, a unique prefix of at least 6 characters (like git's short hashes), or `last` for the most recently created session. `codelens sessions list` shows them all.
- **Snapshots stay readable.** Snapshots never change once saved. Stored paths, search hits and inclusive line numbers keep working after the original directory disappears.
- **Output formats.** Use `--json` for structured results and exact source text, including CRLF.
- **Local capture** reads dirty tracked files and eligible untracked files. Git worktrees respect the repository's ignore rules, and plain directories use built-in exclusions.
- **Always skipped:** hidden entries (including `.env` and `.github`), dependency and build folders, nested repositories, symlinks, common key files and database files.
- **GitHub capture** indexes the published source archive at the resolved commit. For an exact revision, pass a full commit SHA to `--ref`.
- **Files without text bodies.** Binary files, non-UTF-8 files and files over 512 KiB are listed with a coverage record, but their contents are not stored.
- **Limits:** 3,000 candidate files, 100,000 visited entries and 100 MiB of input.
- **Search** uses SQLite FTS5/BM25, or a bounded substring scan if your SQLite lacks FTS5.

Filename exclusions cannot catch every secret embedded in source text. Review what you capture before sending it to a cloud model.

## Analysis and chat

Run `codelens setup` in a terminal to choose a provider and model interactively, or pass them as options:

```bash
codelens setup --provider openai --model "$OPENAI_MODEL"
# Or use a model already installed in your running Ollama instance:
codelens setup --provider ollama --model "$OLLAMA_MODEL"
```

| Provider | Requirements | Streaming and usage |
|---|---|---|
| OpenAI | Set `OPENAI_API_KEY` in the environment. Choose a Chat Completions model that supports streaming and `max_completion_tokens`. | HTTPS server-sent events. Saves the returned token usage. |
| Ollama | Start Ollama and install the model yourself. Default endpoint is `http://127.0.0.1:11434`; use `--endpoint` for another loopback port. | `/api/chat` NDJSON. Saves the returned prompt and evaluation counts. |

**Sections.** `analyze --section NAME` accepts **overview, architecture, folders, api, database, diagram, readme, suggestions**. `analyze --all` runs all eight in order.

**Failures and retries.**
- A failed section is reported by name, and the remaining sections still run. A rejected API key, model or endpoint (HTTP 401, 403 or 404) stops the run at once instead, since every section would fail the same way.
- Rerunning reuses completed sections when the snapshot, settings and CodeLens's evidence selection are unchanged, and retries the rest.
- `--regenerate` creates a new version on the same evidence. `show SESSION SECTION --version ID` reads a specific attempt.

**Streaming.**
- Answers stream as they arrive.
- Ctrl+C saves the partial answer with a cancelled status.
- If the process dies, reopening the session marks its last checkpoint interrupted.
- One generation runs at a time per session; saved reads stay available meanwhile.

**Budgets.**
- Each request sends bounded source passages, with exact file/line references appended to valid citations.
- Tune `--input-bytes` and `--output-tokens` in `setup` to fit your model. Reasoning models spend part of the output budget thinking, so they need a larger `--output-tokens`.
- A response counts as complete only if it ends normally and cites supplied evidence, or briefly states "insufficient evidence". Diagrams cite in `%%` comments and READMEs in `<!-- -->` comments, so neither shows labels when rendered.
- Factual accuracy and Mermaid syntax still deserve review.

```bash
codelens show SESSION overview --offline            # one section, as saved Markdown
codelens show SESSION overview --offline --render   # the same, formatted for the terminal
codelens history SESSION --offline --render         # the chat, formatted
codelens export SESSION --format markdown --offline --output analysis.md
codelens export SESSION --format json --offline --output session.json
codelens export SESSION --format mermaid --offline --output diagram.mmd
```

Markdown and JSON exports include saved versions, chat and the source excerpts used. The Mermaid export writes the selected diagram as raw source. Omit `--output` to write to stdout.

To see the diagram drawn, open the `.mmd` file (or the Markdown export) in a Mermaid-aware viewer, such as VS Code's Markdown preview with Mermaid support or https://mermaid.live. SVGs rendered by Mermaid CLI keep their labels as HTML, which browsers display but many image viewers and editors leave blank; open them in a browser, or render a PNG instead.

## Terminal UI

`codelens tui` opens a full-screen, keyboard-driven view of your sessions: browse and search the snapshot, generate sections, chat, and export. It needs the optional TUI extra:

```bash
pipx install 'codelens-terminal[tui]'
# or add it to an existing install:
pipx inject codelens-terminal 'textual>=8.2,<9'

codelens tui           # pick a session, or capture a folder or GitHub URL
codelens tui last      # open the newest session directly
```

| Key | Action |
|---|---|
| Arrows, Enter | Move and open: sessions, folders, files, search hits, sections |
| `1` `2` `3` `4` | Source, Search, Sections and Chat tabs |
| `/` | Search the snapshot |
| `n` / `p` | Next or previous 200 lines of a file |
| `g` / `r` | Generate the selected section, reusing a saved answer / regenerate it |
| `G` | Generate all eight sections |
| Escape | Cancel the running generation; the partial answer is saved |
| `e` / `E` | Export the session as Markdown / the diagram as Mermaid, to a new file in the current folder |
| Ctrl+P | Command palette: every action above, by name |
| `s` | Back to the session list |
| Tab, Shift+Tab | Move between panes |
| `q` | Quit |

- **Sections tab.** Shows each of the eight sections with its status: ✓ complete, ✗ failed, ⏸ cancelled or interrupted, · not generated. Failed and partial attempts show what was saved and why. The diagram is shown as Mermaid source.
- **Generating and chatting.** Run `codelens setup` once first, as for `analyze` and `ask`; the same model, cache and rules apply. Answers stream in as they are written. In the Chat tab, type a question and press Enter. Answers saved by an AI assistant over MCP appear here too.
- **Cancelling.** Escape takes effect at the next piece of streamed text. Leaving the session or quitting also cancels, and the partial answer is kept as cancelled.
- **Offline.** Browsing, search, saved answers and export work with `--offline`; capturing from GitHub and generating are blocked.
- **Safe display.** Repository and model text is shown exactly as stored: markup-like text such as `[bold]` stays literal, terminal control characters are escaped, and links are not opened.

## Use with AI assistants (MCP)

`codelens mcp serve` runs an [MCP](https://modelcontextprotocol.io) server, so AI coding assistants can use CodeLens directly. The assistant writes answers with **its own model**. CodeLens supplies:
- exact snapshots, search and line-accurate reads;
- its evidence selection;
- a place to save cited answers.

No OpenAI key is needed for this.

Install CodeLens with the MCP extra:

```bash
pipx install 'codelens-terminal[mcp]'
# or add it to an existing install:
pipx inject codelens-terminal 'mcp>=2.3,<3'
```

Register it with your assistant, from your project folder:

```bash
claude mcp add codelens -- codelens mcp serve          # Claude Code (add -s user for every project)
codex mcp add codelens -- codelens mcp serve           # Codex
```

Other MCP clients launch the command `codelens` with the arguments `mcp serve` over stdio.

| Tool | What the assistant can do |
|---|---|
| `open_repository`, `refresh_repository` | Capture a local folder or public GitHub repository into a snapshot session |
| `list_sessions`, `list_files` | Find sessions and the files a snapshot holds |
| `search_code`, `read_source` | Full-text search and exact, line-numbered reads (up to 200 lines per call) |
| `get_context` | CodeLens's selected evidence for a section or a question, labelled E1, E2, ... |
| `read_artifact` | Read a saved answer, whether from `codelens analyze` or from an assistant |
| `save_artifact` | Save a cited section answer; you can read it later with `codelens show` |

**Rules the server enforces:**
- **Capture scope.** Local capture is limited to the folder the server starts in. Allow more with `codelens mcp serve --allow PATH`. Public GitHub repositories are allowed unless the server runs `--offline`.
- **Checked citations.** Saved answers must cite evidence with `[E1]`-style labels. Every cited range is checked against the snapshot, and CodeLens stores its own copy of those lines, not the assistant's.
- **Idempotent saves.** Repeating a save with the same `request_id` returns the same receipt.

## Data, privacy and offline mode

- **Where data lives.** Settings, snapshots and answers are stored per user in the platform's standard data, config and cache directories. `codelens doctor` shows them. Set `CODELENS_HOME` before the first command to keep everything under one directory instead.
- **Credentials.** The OpenAI key is read from `OPENAI_API_KEY` only at generation time. It is never saved in settings or the database.
- **What leaves your machine.** Cloud generation sends the selected source passages and recent conversation to the provider, which may retain data under its own policies. With MCP, the source text your assistant reads goes to **its** model provider, under that provider's policies.
- **Offline mode.** `--offline` or `CODELENS_OFFLINE=1` blocks remote capture and all inference, including local Ollama. Saved reads, `show`, `history` and `export` always work offline.
- **Upgrades.** The first use of an older database creates a verified backup next to it before migrating.

## Development

```bash
git clone https://github.com/shiv-am0/CodeLens && cd CodeLens
python -m venv .venv && . .venv/bin/activate
python -m pip install -e '.[dev]'
ruff check && ruff format --check   # lint and formatting
mypy                                # strict type check of src/codelens
python -m pytest -q                 # tests/unit, tests/local, tests/generation, tests/mcp, tests/tui
```

The integration tests run the installed `codelens` executable in fresh processes, so install the package first. CI runs the same checks on Python 3.12, 3.13 and 3.14, and builds the wheel and sdist and installs each outside the checkout (`tests/package/check_dist.py`). Releases are published by `.github/workflows/release.yml`; see `docs/releasing.md`.

Other tools:
- `tests/eval/evidence_report.py` scores evidence selection offline.
- `tests/load/load_test.py` measures latency and throughput.
- `docs/performance.md` records the baseline.

Schema changes go in a new step appended to `MIGRATIONS` in `src/codelens/persistence.py`. Never edit a released step.

## Project status

- **Hosted demo retired.** CodeLens began as a hosted web app (FastAPI and Next.js). That app has been retired in favour of this CLI; its last version is preserved at the git tag [`hosted-final`](https://github.com/shiv-am0/CodeLens/tree/hosted-final).
- **Next:** more model providers, and testing on macOS.

## License

MIT. See [LICENSE](https://github.com/shiv-am0/CodeLens/blob/main/LICENSE).
