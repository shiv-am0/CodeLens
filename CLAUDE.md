# CodeLens — project instructions

Project rules override the global CLAUDE.md where they conflict.

## What this repo is
Two products share the repo:
- **Local package (active work):** `src/codelens/` is the `codelens` CLI. It captures a local directory or a public GitHub revision into SQLite and provides offline search, section analysis, chat and export.
- **Hosted demo (legacy):** `backend/` (FastAPI, PostgreSQL/Alembic, its own `.venv`) and `frontend/` (Next.js 15). Both must keep running independently. Don't import from them in `src/codelens`.

Work happens on `migration/local-python-phase-N` branches. Python 3.12+ is declared (`.python-version` 3.12.8), but only 3.13 has been tested.

## Before you edit: migration gate
1. Read `docs/migration/PLAN.md`, `DECISIONS.md` and `STATE.json`, then check them against `git status`.
2. Never start a phase until the user explicitly says "Implement Phase N". `STATE.json` → `next_phase` / `authorization_required` shows what comes next.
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

Tests: `tests/local` (capture, search, sessions), `tests/generation` (generation, plus `wire_fixture.py` for deterministic streams). `tests/generation/loopback_smoke.py` is a manual script, not collected by pytest.

## Commands (repo root, root `.venv`)
```bash
python -m pip install -e ".[dev]"
python -m pytest -q tests/local tests/generation
ruff check . && ruff format --check .
mypy                                                    # strict, configured in pyproject.toml
timeout 25 python tests/generation/loopback_smoke.py    # needs loopback socket permission
```
Hosted baselines (run when shared files or root tooling change):
```bash
cd backend && PYTHONDONTWRITEBYTECODE=1 timeout 60 .venv/bin/python -m pytest -q -p no:cacheprovider
cd frontend && NEXT_TELEMETRY_DISABLED=1 npm run build
```
For manual CLI runs, set `CODELENS_HOME=$(mktemp -d)` so the user's real store is never touched. Use `CODELENS_OFFLINE=1` or `--offline` to exercise offline paths.

## Overrides of the global defaults
- `src/codelens` uses the stdlib and dataclasses: no Pydantic, SQLAlchemy, Alembic, httpx or provider SDKs. Core dependencies are only `typer` and `platformdirs`. Ask before adding any. Future optional features (tui, mcp, other providers) go in extras.
- Schema changes are new ordered migrations in `persistence.py`: bump `user_version` in the same transaction, back up before upgrading, and add a test that upgrades from the previous version.
- Ruff and mypy exclude `backend/` and `frontend/`, which keep their own tooling. Don't reformat them.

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
- Read `.env`, `backend/.env*` or `backend/data/` (local secrets).
- Deploy, publish, or change `render.yaml`, `docker-compose.yml`, `nginx.conf` or `DEPLOY.md`.
- Edit `backend/`/`frontend/` as a side effect of migration work.
