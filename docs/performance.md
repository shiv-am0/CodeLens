# Performance baseline

`tests/load/load_test.py` measures the local `codelens` package under load. It is offline and free:
inference goes to a fake Ollama server on loopback that streams a fixed 40-piece answer, 2 ms per
piece (80 ms per answer). That isolates CodeLens's own cost from a model's. Every scenario uses
temporary stores and copies of the repositories it captures.

```bash
python tests/load/load_test.py                 # full run, about 3.5 minutes
python tests/load/load_test.py --quick         # about a fifth of the samples, about 1 minute
python tests/load/load_test.py --json out.json # also save every number
```

The corpora:
- **codelens**: the tracked files of this repository (135 files, 0.7 MB when these baselines were measured; the hosted app's removal on 2026-12-10 shrank it, so later runs of this corpus are not comparable with the tables below).
- **stdlib**: the Python standard library's own sources without tests (633 files, 10.9 MB, about
  325,000 lines).

## Baseline: 2026-12-10, commit 0b774cc

Machine: Intel Core i7-1065G7 (4 cores, 8 threads, 1.3 GHz base), Python 3.13.18, SQLite 3.53.1,
Linux. A single full run on a laptop. Timings move by 10–40% with CPU frequency scaling and
background load. With 5–10 samples, p95 and p99 are close to the maximum and not meaningful.

| Scenario | n | p50 | p95 | Throughput / notes |
|---|---|---|---|---|
| Capture codelens | 5 | 39 ms | 62 ms | 3,462 files/s, 3.1 MB database, 30 MB peak RSS |
| Capture stdlib | 5 | 411 ms | 420 ms | 1,539 files/s, 26.5 MB/s, 43.7 MB database (4.0× source), 41 MB peak RSS |
| Open connection | 300 | 0.1 ms | 0.2 ms | 6,873/s |
| Search (FTS5), one warm client | 300 | 1.6 ms | 4.4 ms | 500/s |
| List files / read source | 300 | 0.4 ms | 0.9–1.1 ms | about 2,000/s |
| CLI `search`, new process | 25 | 185 ms | 222 ms | Python start-up alone: 17 ms |
| CLI `files` / `doctor`, new process | 25 | 265–270 ms | 295–326 ms | |
| Concurrent search, 1 / 2 / 4 / 8 processes | 150–1,200 | 1.7 / 1.8 / 2.8 / 4.7 ms | 5.3 / 5.5 / 8.6 / 15.0 ms | 444 / 816 / 945 / 1,182 searches/s, 0 errors |
| 4 readers while a writer captures for 12 s | 4,690 | 7.6 ms | 27.5 ms | 391 searches/s, 0 errors |
| The writer during that time | 82 | 147 ms | 201 ms | 2.2 MB of database per new snapshot |
| Evidence selection, stdlib, per section | 10 each | 0.48–3.56 s | 0.66–3.75 s | `diagram` and `architecture` slowest; about 13 s for all 8 |
| Evidence selection, stdlib, chat question | 10 | 145 ms | 155 ms | |
| Uncached `analyze` (codelens, fake model) | 20 | 155 ms | 172 ms | 75 ms p50 / 92 ms p95 on top of the model's 80 ms |
| Chat time to first token (codelens) | 20 | 27 ms | 29 ms | |
| Cached `analyze`, codelens / stdlib | 100 / 5 | 68 ms / 1,181 ms | 79 ms / 1,209 ms | A hit still selected evidence (fixed below) |
| 8 `analyze` at once, one session | 8 | | | 1 succeeds, 7 fail fast: session locked |
| 8 `analyze` at once, 8 sessions | 8 | 220 ms | 227 ms | all succeed, 33.7 analyses/s |

## After the cache-key fix (same day, same machine)

Section answers are now looked up by a key built from the snapshot, section, settings,
`PROMPT_VERSION` and a hash of the selection code (`context.SELECTION_FINGERPRINT`), before any
evidence is selected.

| Scenario | Before p50 / p95 | After p50 / p95 |
|---|---|---|
| Cached `analyze`, stdlib | 1,181 / 1,209 ms | **1.2 / 2.2 ms** |
| Cached `analyze`, codelens | 67.5 / 79.4 ms | **0.7 / 2.3 ms** |
| Uncached `analyze`, codelens (3 A/B rounds) | 145–147 ms p50 | 144–149 ms p50 |
| 8 sessions in parallel (3 A/B rounds) | 203–211 ms p50 | 203–236 ms p50, within run-to-run noise |

The lookup uses the `generation_cache` index (`EXPLAIN QUERY PLAN`: `SEARCH generation USING INDEX
generation_cache`). Answers cached before this change were keyed differently, so each section
regenerates once after upgrading.

## What the numbers say

1. **A cache hit cost as much as selecting evidence (fixed).** `Analysis.run` built the cache key
   from freshly selected evidence, so a cached `analyze` on the standard library took 1.18 s, of
   which evidence selection for `api` was 1.15 s. The key now uses only inputs that determine the
   evidence, and a hit takes 1.2 ms.
2. **Evidence selection dominates `analyze` on large repositories:** about 13 s of CPU across the
   8 sections before any model call. `diagram` (3.6 s) and `architecture` (2.6 s) run the most
   code-shape patterns over every chunk. Because snapshots never change, per-chunk results could be
   computed once per snapshot.
3. **The CLI's time is start-up, not work.** A search takes 1.6 ms in-process and 185 ms as a
   command. Importing `codelens.cli` takes about 95 ms, and Typer 0.29 imports pydantic at run time
   (about 58 ms; pydantic is a Typer dependency, not a CodeLens one). `ingestion` loads
   `http.client` even for read-only commands.
4. **Each refresh duplicates the whole index.** A new snapshot of the 0.7 MB repository adds
   2.2 MB to the database even when one file changed. File contents are stored once per hash, but
   chunks and the FTS index are stored per snapshot.
5. **Concurrent reads scale and do not fail.** Throughput rose 2.7× from 1 to 8 processes on a
   4-core machine, with p95 going from 5.3 to 15 ms. A writer capturing continuously slowed readers
   (p95 8.6 → 27.5 ms, throughput −59%) but caused no errors.
6. **Generation is serialized per session by design.** Concurrent runs on one session fail fast
   rather than queue. Separate sessions run in parallel.
