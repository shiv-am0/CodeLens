# Changelog

All notable changes to CodeLens are listed here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [0.5.0] - 2026-12-18

### Added
- **A terminal UI: `codelens tui`.** A full-screen, keyboard-driven view of your sessions.
  - Install it with the new optional extra: `pipx install 'codelens-terminal[tui]'`. The core install is unchanged.
  - A session picker that can also capture a folder or GitHub URL; `codelens tui SESSION` opens one directly.
  - A file tree of the snapshot, with excluded files marked; source pages of 200 lines with syntax highlighting.
  - Search with `/`; Enter opens the file at the match, with the matching lines highlighted.
  - The eight sections with status marks, including failed, cancelled and partial attempts and answers saved over MCP.
  - Generate one section (`g`), regenerate it (`r`) or generate all eight (`G`), with the answer streaming in.
  - A Chat tab that streams answers into the saved conversation.
  - Escape cancels a generation and keeps the partial answer as cancelled.
  - Export the session as Markdown (`e`) or the diagram as Mermaid (`E`) to a new file.
  - A command palette (Ctrl+P) with every action by name.
- Repository and model text is shown literally: no markup, escaped control characters, links not opened.

### Notes
- `codelens analyze --all` now uses the same section loop as the TUI. Its behaviour and output are unchanged.

## [0.4.0] - 2026-12-17

### Added
- **An MCP server for AI assistants: `codelens mcp serve`.** Claude Code, Codex and other MCP clients can use CodeLens directly.
  - Install it with the new optional extra: `pipx install 'codelens-terminal[mcp]'`.
  - Register it with your assistant, for example `claude mcp add codelens -- codelens mcp serve`.
  - The assistant writes with its own model, so no OpenAI key is needed.
- **Nine tools:**
  - `open_repository` and `refresh_repository` capture and update snapshots;
  - `list_sessions`, `list_files`, `search_code` and `read_source` find and read code (lines are exact, at most 200 per read);
  - `get_context` returns CodeLens's selected evidence, labelled E1, E2 …;
  - `read_artifact` reads a saved answer;
  - `save_artifact` saves a cited section answer, which you can read later with `codelens show`.
- **Rules the server enforces:**
  - Local capture is limited to the folder the server starts in plus `--allow` folders.
  - Every citation in a saved answer is checked against the snapshot, and CodeLens stores its own copy of those lines.
  - Repeating a save with the same `request_id` returns the same receipt.
  - Results are capped at 50 items and 32 KiB per call.

### Notes
- The core install is unchanged: the MCP SDK (`mcp` 2.x) is only installed with the `[mcp]` extra, and other commands never load it.
- No database migration: answers saved by an assistant use the existing schema, with `origin` set to `mcp` and the host and model kept as provenance.

## [0.3.3] - 2026-12-12

### Added
- **Short session names.** Every command that takes a session ID also accepts `last` (the most recently created session) or a unique prefix of at least 6 characters, like git's short hashes: `codelens analyze last --all`, `codelens ask c37dce8e "..."`. A too-short or ambiguous prefix is a usage error (exit 2), and an unknown one is exit 3. Full IDs work as before.

## [0.3.2] - 2026-12-10

### Added
- `codelens show SESSION SECTION --render` and `codelens history SESSION --render` format saved answers and the chat for reading in the terminal. Diagrams show their Mermaid source with a hint on how to draw them. `rich`, which Typer already installs, is now a declared dependency.

### Fixed
- **README generation failed every time with some models.** The section gave the model nowhere to put citations, so it wrote a README without any (5 of 5 attempts with gpt-4o-mini). READMEs now cite in HTML comments such as `<!-- [E1] -->`, and their reference list is written as comments too, so the rendered README shows no labels.
- **A rejected API key, model or endpoint stops `analyze --all` at once.** HTTP 401, 403 and 404 used to fail each of the eight sections in turn. Now they stop after the first call with exit code 4. Rate limits and server errors still fail only their section.
- **Uncited answers must be brief.** An answer without citations is accepted only as a short "insufficient evidence" reply. Before, a long uncited answer passed if it mentioned the phrase anywhere.

### Upgrade notes
- **Paid regeneration.** The prompt version is now `source-passages-v4`, so cached sections regenerate once.

## [0.3.1] - 2026-12-10

### Fixed
- **Chat now finds the code a question is about.**
  - Question words are matched without their endings: "registered" finds `Register`, and "routes" finds `route`.
  - Questions that mention routes, tables, entry points or errors use the same code patterns as the matching analysis section.
  - Before this fix, "Which HTTP routes does this service expose?" could be answered from handler bodies that mention HTTP, instead of the route table.

### Changed
- Answers use the exact phrase "insufficient evidence" only when the passages cannot answer at all. Partial gaps are now described in plain words. The prompt version is now `source-passages-v3`, so cached sections regenerate once.
- The PyPI "Homepage" link points to the website, https://code-lens-chi.vercel.app.

## [0.3.0] - 2026-12-10

The first release on PyPI, as `codelens-terminal`: `pipx install codelens-terminal`. The command is still `codelens`.

### Added
- `codelens --version`.
- Evidence selection recognises code shapes in Java (Spring, JAX-RS, JPA), Go (gin, echo, chi, net/http, GORM) and Rust (axum, actix, rocket, sqlx, Diesel), alongside Python and JavaScript/TypeScript.

### Changed
- **Better evidence.** Analysis sections receive passages centred on real definitions (routes, entry points, models) instead of import blocks.
  - Lock files, minified bundles and test fixtures are no longer sent as evidence. Test files remain available to `folders`, `suggestions` and chat.
  - On this repository, expected-code coverage rose from 7/22 to 19/22, and wasted passages fell from 44% to 12%.
- **Instant cache hits.** Cached section answers are found without selecting evidence again: 1.18 s → 1.2 ms on a 325,000-line repository.
- **More evidence per request.** Evidence ranking is 2–3× faster with identical results.
- **`analyze --all` keeps going** when one section fails. It names the failed sections and exits with code 1. With `--json` it still prints every result.
- **Stricter citations.** The citation rules in the prompt are stricter; the prompt version is now `source-passages-v2`.
- **Clearer output-limit errors.** A response cut off at the output limit now reports the limit and suggests raising `--output-tokens`. Reasoning models spend part of that budget thinking.

### Fixed
- Diagram answers wrapped in a Markdown code fence are accepted; the fence is removed before saving.
- Token usage is recorded for responses cut off at the output limit. Previously it was lost, although the provider still billed it.

### Removed
- The hosted web app (FastAPI backend and its Render and Docker deployment). Its last version is the git tag `hosted-final`.

### Upgrade notes
- **Paid regeneration.** Cached section answers from 0.2.0 are regenerated once, because the cache key and the evidence changed.
- **Package rename.** The distribution was renamed from `codelens-local` to `codelens-terminal`. The command, the import name and the data directory are unchanged, so existing stores keep working. If you installed 0.2.0 from a checkout, uninstall `codelens-local` first.

## [0.2.0]

Unreleased on PyPI. Local snapshots, offline search, eight analysis sections, chat and export, installed from a checkout.

[0.5.0]: https://github.com/shiv-am0/CodeLens/releases/tag/v0.5.0
[0.4.0]: https://github.com/shiv-am0/CodeLens/releases/tag/v0.4.0
[0.3.3]: https://github.com/shiv-am0/CodeLens/releases/tag/v0.3.3
[0.3.2]: https://github.com/shiv-am0/CodeLens/releases/tag/v0.3.2
[0.3.1]: https://github.com/shiv-am0/CodeLens/releases/tag/v0.3.1
[0.3.0]: https://github.com/shiv-am0/CodeLens/releases/tag/v0.3.0
