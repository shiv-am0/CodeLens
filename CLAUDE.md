# CodeLens — project instructions

Project rules override the global CLAUDE.md where they conflict.

## What this repo is
- **The product:** `src/codelens/` is the `codelens` CLI. It captures a local directory or a public GitHub revision into SQLite and provides offline search, section analysis, chat and export.
- **The website:** `frontend/` is a static Next.js 15 marketing site deployed by Vercel. It has no backend and must never call one.
- **Retired:** the hosted web app (FastAPI backend, Render/Docker deployment) was removed on 2026-12-10; its last version is the git tag `hosted-final`. Don't restore it.

Work happens on one branch per roadmap phase. Python 3.12+ is declared (`.python-version` 3.12.8); CI tests 3.12, 3.13 and 3.14. The package is published to PyPI as `codelens-terminal` (the command and import name stay `codelens`); `pyproject.toml` holds the only version number.

## Before you edit: phase gate
1. Read `docs/migration/PLAN.md` (its "Release roadmap" section sets the current phase order), `DECISIONS.md` and `STATE.json`, then check them against `git status`.
2. Never start a phase until the user explicitly says "Implement Phase N", where N refers to the release roadmap. `STATE.json` → `next_phase` / `authorization_required` shows what comes next.
3. When a phase finishes, add its commands and real results to `STATE.json` → `checks`, and its decisions to `DECISIONS.md`. That file is this project's decision log; don't create a separate `docs/decisions.md`.

## Layout (`src/codelens`)
- `domain`: IDs, sections, line ranges, typed errors (`Missing`, `PolicyError`, `GenerationError`)
- `application`: use cases, including the offline/network policy check
- `ingestion`: local traversal, GitHub archive capture, manifest, coverage, hard exclusions
- `retrieval`: line-preserving chunks, FTS5/BM25 search with a bounded-scan fallback
- `persistence`: SQLite connection policy, schema versions (`PRAGMA user_version`), ordered migrations with backups
- `context`: section definitions, prompts, `PROMPT_VERSION`, evidence budgeting
- `providers`: stdlib HTTP streaming adapters (OpenAI SSE, Ollama NDJSON), imported lazily
- `generation`: attempts, checkpoints, citation validation, cache
- `records`: projections of saved outputs (show, history, export)
- `settings`: platformdirs paths and user settings
- `cli`: Typer commands and the exit-code mapping in `main()`
- `mcp_server`, `tui`: optional adapters (extras `[mcp]`, `[tui]`), imported only by `codelens mcp serve` and `codelens tui`

Tests: `tests/unit` (pure functions, including evidence selection), `tests/local` (capture, search, sessions), `tests/generation` (generation, plus `wire_fixture.py` for deterministic streams), `tests/mcp` (SDK client, in-memory and stdio), `tests/tui` (Textual Pilot key presses). Manual scripts, not collected by pytest: `tests/generation/loopback_smoke.py`, `tests/eval/evidence_report.py` (offline evidence-selection score, `--suite all`) and `tests/load/load_test.py` (latency and throughput; see `docs/performance.md`).

## Commands (repo root, root `.venv`)
```bash
python -m pip install -e ".[dev]"
python -m pytest -q                                     # unit, local, generation, mcp, tui
ruff check . && ruff format --check .
mypy                                                    # strict, configured in pyproject.toml
timeout 25 python tests/generation/loopback_smoke.py    # needs loopback socket permission
python -m build && twine check --strict dist/* && python tests/package/check_dist.py dist   # what a release ships
```
Build from a clean checkout: stale `build/` or `*.egg-info` folders can leak old files into a wheel. Releases: `docs/releasing.md`.
Website (run when `frontend/` changes; CI runs the same in `.github/workflows/site.yml`):
```bash
cd frontend && npm ci && npm run lint && NEXT_TELEMETRY_DISABLED=1 npm run build   # static export to out/
```
Content that quotes the CLI lives in `frontend/src/content/` and must be real captured output. Demo videos come from `npm run media` (`frontend/media/README.md`; paid OpenAI calls, needs vhs and ttyd).
For manual CLI runs, set `CODELENS_HOME=$(mktemp -d)` so the user's real store is never touched. Use `CODELENS_OFFLINE=1` or `--offline` to exercise offline paths.

## Overrides of the global defaults
- `src/codelens` uses the stdlib and dataclasses: no Pydantic, SQLAlchemy, Alembic, httpx or provider SDKs. Core dependencies are only `typer` and `platformdirs`. Ask before adding any. Future optional features (tui, mcp, other providers) go in extras.
- Schema changes are new ordered migrations in `persistence.py`: bump `user_version` in the same transaction, back up before upgrading, and add a test that upgrades from the previous version.
- Ruff and mypy exclude `frontend/`, which keeps its own tooling (npm, ESLint, TypeScript).

## Invariants (backed by tests or DECISIONS.md)
- Snapshots never change once written. A refresh that finds changes creates a new session on a new snapshot, and the old one stays readable. Plain `open` always creates a new session.
- Source is stored as exact bytes. Line ranges are inclusive. CRLF and an unterminated final line are preserved.
- Offline is enforced in the application layer before any transport. Strict offline also blocks loopback inference. Stored reads never need the network.
- CLI exit codes: 0 ok, 1 other, 2 usage/`ValueError`, 3 `Missing`, 4 `PolicyError`, 130 interrupt. `--json` writes one result to stdout; diagnostics go to stderr.
- Credentials come only from the environment (`OPENAI_API_KEY`). Never store them in settings or the DB, or log them.
- Repository content is untrusted data inside prompts. Hard exclusions (`.env`, key files, symlinks, nested repos, DB files) apply to both capture modes.
- Citations must point at selected stored lines. Failed or incomplete attempts are never returned as cache hits.

## Testing rules
- Use fresh CLI subprocesses with isolated `CODELENS_HOME`, and block network/provider imports on read paths.
- Never call a real LLM in tests; use `wire_fixture.py`. Live OpenAI/Ollama smoke runs are paid or manual, so run them only when asked and record them separately.

## Never (unless explicitly asked)
- Read `.env`, or anything left under a local `backend/` folder (old local secrets).
- Publish a release or deploy the site. Releases go only through the tag-triggered workflow, never an upload from a local machine; the site deploys only through Vercel's Git integration.
- Edit `frontend/` as a side effect of CLI work, or `src/codelens` as a side effect of website work.
