"""Load and latency test for the local codelens package.

Offline and free: inference goes to a fake Ollama server on loopback that streams a
fixed answer with a fixed delay per token, so the numbers show CodeLens's own cost,
not a model's. Nothing touches your real store: every scenario uses temporary
CODELENS_HOME directories and copies of the repositories it captures.

    python tests/load/load_test.py                 # full run, a few minutes
    python tests/load/load_test.py --quick         # about a fifth of the samples
    python tests/load/load_test.py --json out.json # also save every number

Latencies are wall-clock milliseconds per operation. p95 means 95% of operations
finished at or below that time. Throughput is operations per second across all
concurrent workers. Needs loopback socket permission for the generation scenarios.
"""

import argparse
import json
import os
import platform
import random
import shutil
import sqlite3
import statistics
import subprocess
import sys
import sysconfig
import tempfile
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from multiprocessing import Process, Queue
from pathlib import Path
from typing import Any

from codelens import context, persistence, settings
from codelens.application import Browser
from codelens.domain import Locations
from codelens.generation import Analysis

ROOT = Path(__file__).resolve().parents[2]
CLI = Path(sys.executable).with_name("codelens")
QUERIES = [
    "socket timeout",
    "parse",
    "ValueError",
    "thread lock",
    "json decode",
    "import",
    "class",
    "http client",
    "encode",
    "retry",
    "path join",
    "asyncio event loop",
]
TOKENS, DELAY = 40, 0.002  # Fake model: 40 streamed pieces, 2 ms apart, about 80 ms per answer.


# ---------------------------------------------------------------- statistics


def summarize(seconds: list[float], wall: float | None = None, errors: int = 0) -> dict[str, float]:
    """Latency summary in milliseconds. Percentiles use statistics.quantiles (inclusive)."""
    ms = sorted(s * 1000 for s in seconds)
    if len(ms) >= 2:
        cuts = statistics.quantiles(ms, n=100, method="inclusive")
        p50, p95, p99 = cuts[49], cuts[94], cuts[98]
    else:
        p50 = p95 = p99 = ms[0] if ms else 0.0
    result = {
        "n": len(ms),
        "mean": statistics.fmean(ms) if ms else 0.0,
        "p50": p50,
        "p95": p95,
        "p99": p99,
        "max": ms[-1] if ms else 0.0,
        "errors": errors,
        "error_rate": errors / (len(ms) or 1),
    }
    if wall:
        result["throughput"] = len(ms) / wall
    return result


def timed(operation: Callable[[], Any], times: int) -> list[float]:
    samples = []
    for _ in range(times):
        start = time.perf_counter()
        operation()
        samples.append(time.perf_counter() - start)
    return samples


# ---------------------------------------------------------------- corpora and stores


def locations(home: Path) -> Locations:
    return Locations(home / "data", home / "config", home / "cache")


def copy_codelens(target: Path) -> Path:
    """Copy the tracked files of this checkout, so captures never see the working tree."""
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout
    for name in filter(None, listed.decode().split("\0")):
        if (ROOT / name).is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / name, target / name)
    return target


def copy_stdlib(target: Path, limit: int = 2500) -> Path:
    """Copy this interpreter's standard library sources, without tests or installed packages."""
    source = Path(sysconfig.get_paths()["stdlib"])
    skip = {"test", "tests", "idle_test", "site-packages", "__pycache__"}
    copied = 0
    for path in sorted(source.rglob("*.py")):
        relative = path.relative_to(source)
        if skip & set(relative.parts):
            continue
        (target / relative).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target / relative)
        copied += 1
        if copied == limit:
            break
    return target


def capture(home: Path, repo: Path) -> str:
    sid: str = Browser(offline=True, locations=locations(home)).open(str(repo))["session_id"]
    return sid


def database_size(home: Path) -> int:
    return sum(p.stat().st_size for p in (home / "data").glob("codelens.sqlite3*"))


# ---------------------------------------------------------------- fake model server


def fake_pieces(tokens: int = TOKENS) -> list[str]:
    """Streamed answer pieces. Ends with a supplied citation so validation accepts it."""
    return ["Observation "] + ["word "] * (tokens - 2) + ["[E1]"]


def serve(ports: "Queue[int]", tokens: int, delay: float) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # The name BaseHTTPRequestHandler expects.
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            for piece in fake_pieces(tokens):
                self.wfile.write((json.dumps({"message": {"content": piece}, "done": False}) + "\n").encode())
                self.wfile.flush()
                time.sleep(delay)
            done = {"done": True, "done_reason": "stop", "eval_count": tokens}
            self.wfile.write((json.dumps(done) + "\n").encode())

        def log_message(self, *args: Any) -> None:
            return

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    ports.put(server.server_address[1])
    server.serve_forever()


# ---------------------------------------------------------------- worker processes


def wait_until(start: float) -> None:
    time.sleep(max(0.0, start - time.time()))


def read_worker(job: tuple[str, str, list[str], float, float]) -> tuple[list[float], Counter[str]]:
    """Search as one independent client from `start` (wall clock): run the queries once,
    or, when `seconds` is above zero, keep cycling through them for that long."""
    home, sid, queries, seconds, start = job
    browser = Browser(offline=True, locations=locations(Path(home)))
    wait_until(start)
    samples: list[float] = []
    errors: Counter[str] = Counter()
    deadline = time.perf_counter() + seconds
    for i in range(10**9 if seconds else len(queries)):
        if seconds and time.perf_counter() >= deadline:
            break
        query = queries[i % len(queries)]
        began = time.perf_counter()
        try:
            browser.search(sid, query, 10)
        except Exception as exc:  # A load test counts failures instead of stopping.
            errors[type(exc).__name__] += 1
        samples.append(time.perf_counter() - began)
    return samples, errors


def write_worker(job: tuple[str, str, float, float]) -> tuple[list[float], Counter[str]]:
    """Capture a changing repository again and again, so each capture writes a new snapshot."""
    home, repo, start, seconds = job
    browser = Browser(offline=True, locations=locations(Path(home)))
    wait_until(start)
    samples: list[float] = []
    errors: Counter[str] = Counter()
    deadline = time.perf_counter() + seconds
    count = 0
    while time.perf_counter() < deadline:
        count += 1
        (Path(repo) / "loadtest_touch.txt").write_text(f"capture {count}\n")
        began = time.perf_counter()
        try:
            browser.open(repo)
        except Exception as exc:
            errors[type(exc).__name__] += 1
        samples.append(time.perf_counter() - began)
    return samples, errors


def generate_worker(job: tuple[str, str, bool, float]) -> tuple[float, str]:
    home, sid, regenerate, start = job
    analysis = Analysis(Browser(locations=locations(Path(home))))
    wait_until(start)
    began = time.perf_counter()
    try:
        analysis.run(sid, "api", regenerate=regenerate)
        outcome = "ok"
    except Exception as exc:
        outcome = type(exc).__name__ + (": session locked" if "in progress" in str(exc) else "")
    return time.perf_counter() - began, outcome


def parallel(worker: Callable[..., Any], jobs: list[Any]) -> tuple[list[Any], float]:
    """Run one job per process, all starting at the same wall-clock moment."""
    start = time.time() + 1.0  # Leave time for every worker process to start.
    with ProcessPoolExecutor(max_workers=len(jobs)) as pool:
        results = list(pool.map(worker, [(*job, start) for job in jobs]))
    return results, time.time() - start


def merge(results: list[tuple[list[float], Counter[str]]]) -> tuple[list[float], Counter[str]]:
    samples = [s for latencies, _ in results for s in latencies]
    errors: Counter[str] = sum((e for _, e in results), Counter())
    return samples, errors


# ---------------------------------------------------------------- scenarios


CAPTURE_SCRIPT = """
import json, resource, sys, time
from pathlib import Path
from codelens.application import Browser
from codelens.domain import Locations
home, repo = Path(sys.argv[1]), sys.argv[2]
start = time.perf_counter()
Browser(offline=True, locations=Locations(home / "data", home / "config", home / "cache")).open(repo)
print(json.dumps({"seconds": time.perf_counter() - start,
                  "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024}))
"""


def scenario_capture(repos: dict[str, Path], tmp: Path, times: int) -> dict[str, Any]:
    """Capture each repository into a fresh store, in a fresh interpreter, to see peak memory."""
    results = {}
    for name, repo in repos.items():
        files = [p for p in repo.rglob("*") if p.is_file()]
        size = sum(p.stat().st_size for p in files)
        runs, homes = [], []
        for i in range(times):
            home = tmp / f"capture-{name}-{i}"
            homes.append(home)
            out = subprocess.run(
                [sys.executable, "-c", CAPTURE_SCRIPT, str(home), str(repo)],
                capture_output=True,
                text=True,
                check=True,
            ).stdout
            runs.append(json.loads(out))
        seconds = [r["seconds"] for r in runs]
        results[name] = {
            **summarize(seconds),
            "files": len(files),
            "source_mb": size / 2**20,
            "files_per_second": len(files) / statistics.median(seconds),
            "mb_per_second": size / 2**20 / statistics.median(seconds),
            "peak_rss_mb": max(r["peak_rss_mb"] for r in runs),
            "database_mb": database_size(homes[0]) / 2**20,
        }
    return results


def scenario_reads(home: Path, sid: str, times: int) -> dict[str, Any]:
    """One warm client, inside one process: the cost of the store itself."""
    browser = Browser(offline=True, locations=locations(home))
    paths = [
        (f["path"], f["line_count"])
        for f in browser.files(sid, 5000, 0)
        if f["coverage"] == "full" and f["line_count"]
    ]
    pick = random.Random(7)

    def connect() -> None:
        with persistence.connect(browser.locations):
            pass

    def search() -> None:
        browser.search(sid, pick.choice(QUERIES), 10)

    def files() -> None:
        browser.files(sid, 50, pick.randrange(0, max(1, len(paths) - 50)))

    def source() -> None:
        path, line_count = pick.choice(paths)
        browser.source(sid, path, 1, min(40, line_count))

    results = {}
    for name, operation in (("connect", connect), ("search", search), ("files", files), ("source", source)):
        timed(operation, 5)  # Warm up caches before measuring.
        began = time.perf_counter()
        samples = timed(operation, times)
        results[name] = summarize(samples, time.perf_counter() - began)
    return results


def scenario_cli(home: Path, sid: str, times: int) -> dict[str, Any]:
    """The real command, a new process each time: what a user waits for."""
    env = {**os.environ, "CODELENS_HOME": str(home), "CODELENS_OFFLINE": "1"}
    commands = {
        "search": [str(CLI), "search", sid, "socket timeout", "--json"],
        "files": [str(CLI), "files", sid, "--json"],
        "doctor": [str(CLI), "doctor", "--json"],
        "python_only": [sys.executable, "-c", "pass"],  # Interpreter start-up alone, for comparison.
    }
    results = {}
    for name, command in commands.items():
        samples = []
        for _ in range(times):
            began = time.perf_counter()
            subprocess.run(command, env=env, capture_output=True, check=True)
            samples.append(time.perf_counter() - began)
        results[name] = summarize(samples)
    return results


def scenario_concurrent_reads(home: Path, sid: str, per_worker: int) -> dict[str, Any]:
    results = {}
    for workers in (1, 2, 4, 8):
        jobs = [
            (str(home), sid, [QUERIES[(w + i) % len(QUERIES)] for i in range(per_worker)], 0.0)
            for w in range(workers)
        ]
        outcome, wall = parallel(read_worker, jobs)
        samples, errors = merge(outcome)
        results[f"{workers} readers"] = {
            **summarize(samples, wall, sum(errors.values())),
            "kinds": dict(errors),
        }
    return results


def scenario_reads_during_writes(home: Path, sid: str, repo: Path, seconds: float) -> dict[str, Any]:
    """For `seconds`, four readers search nonstop while one writer keeps capturing new
    snapshots of a changing repository into the same store. Compare the readers with
    the "4 readers" row of the concurrent-searches scenario, which has no writer."""
    before = database_size(home)
    start = time.time() + 1.0
    with ProcessPoolExecutor(max_workers=5) as pool:
        writer = pool.submit(write_worker, (str(home), str(repo), start, seconds))
        reads = [
            pool.submit(read_worker, (str(home), sid, QUERIES[w:] + QUERIES[:w], seconds, start))
            for w in range(4)
        ]
        samples, errors = merge([f.result() for f in reads])
        write_samples, write_errors = writer.result()
    snapshots = len(write_samples) - sum(write_errors.values())
    growth = (database_size(home) - before) / 2**20
    return {
        "readers": {**summarize(samples, seconds, sum(errors.values())), "kinds": dict(errors)},
        "writer": {
            **summarize(write_samples, seconds, sum(write_errors.values())),
            "kinds": dict(write_errors),
        },
        "database_growth_mb": growth,
        "growth_per_snapshot_mb": growth / max(1, snapshots),
    }


def scenario_evidence(home: Path, sid: str, times: int) -> dict[str, Any]:
    results = {}
    with persistence.connect(locations(home)) as db:
        snapshot = persistence.session(db, sid)["snapshot_id"]
        for section in context.SECTIONS:
            results[section] = summarize(
                timed(lambda s=section: context.request(db, snapshot, s, None, [], 12000), times)
            )
        results["chat"] = summarize(
            timed(
                lambda: context.request(db, snapshot, "chat", "how are socket timeouts handled", [], 12000),
                times,
            )
        )
    return results


def first_token(analysis: Analysis, sid: str, question: str) -> float:
    """Seconds from asking a chat question until the first streamed text arrives."""
    began = time.perf_counter()
    arrivals: list[float] = []
    analysis.run(sid, "chat", question, on_text=lambda _text: arrivals.append(time.perf_counter()))
    return arrivals[0] - began


def scenario_generation(
    home: Path, sid: str, repo: Path, large_home: Path, large_sid: str, port: int, times: int
) -> dict[str, Any]:
    settings.configure(locations(home), "ollama", "fake-model", f"http://127.0.0.1:{port}", 12000, 2048)
    analysis = Analysis(Browser(locations=locations(home)))
    model_ms = TOKENS * DELAY * 1000
    results: dict[str, Any] = {"fake_model_ms": model_ms}

    uncached = summarize(timed(lambda: analysis.run(sid, "api", regenerate=True), times))
    results["analyze uncached"] = uncached
    results["codelens overhead p50"] = uncached["p50"] - model_ms
    results["codelens overhead p95"] = uncached["p95"] - model_ms

    first = [first_token(analysis, sid, f"how are socket timeouts handled, take {i}?") for i in range(times)]
    results["chat time to first token"] = summarize(first)

    results["analyze cache hit"] = summarize(timed(lambda: analysis.run(sid, "api"), times * 5))
    # A cache hit still selects evidence, because the cache key is built from it.
    settings.configure(locations(large_home), "ollama", "fake-model", f"http://127.0.0.1:{port}", 12000, 2048)
    large = Analysis(Browser(locations=locations(large_home)))
    large.run(large_sid, "api")
    hits = timed(lambda: large.run(large_sid, "api"), max(3, times // 4))
    results["analyze cache hit (stdlib)"] = summarize(hits)

    # Eight processes ask for the same session at once: generation is serialized per session.
    same, _ = parallel(generate_worker, [(str(home), sid, True)] * 8)
    results["8 at once, same session"] = dict(Counter(outcome for _, outcome in same))

    # Eight sessions, one per process: no shared lock, so they should run side by side.
    sessions = [capture(home, repo) for _ in range(8)]
    spread, wall = parallel(generate_worker, [(str(home), s, True) for s in sessions])
    outcomes = Counter(outcome for _, outcome in spread)
    results["8 at once, 8 sessions"] = {
        **summarize(
            [seconds for seconds, _ in spread], wall, sum(n for k, n in outcomes.items() if k != "ok")
        ),
        "outcomes": dict(outcomes),
    }
    return results


# ---------------------------------------------------------------- report


def machine() -> dict[str, Any]:
    cpu = platform.processor()
    info = Path("/proc/cpuinfo")
    if info.exists():
        names = [
            line.split(":", 1)[1].strip()
            for line in info.read_text().splitlines()
            if line.startswith("model name")
        ]
        cpu = names[0] if names else cpu
    return {
        "cpu": cpu,
        "cores": os.cpu_count(),
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "platform": platform.platform(),
    }


def table(title: str, rows: dict[str, Any]) -> None:
    print(f"\n## {title}")
    print(f"{'':<26}{'n':>6}{'p50':>10}{'p95':>10}{'p99':>10}{'max':>10}{'ops/s':>9}{'errors':>8}")
    for name, row in rows.items():
        if not isinstance(row, dict) or "p50" not in row:
            print(f"{name:<26}{row}")
            continue
        throughput = f"{row['throughput']:.1f}" if "throughput" in row else ""
        print(
            f"{name:<26}{row['n']:>6}{row['p50']:>9.1f}m{row['p95']:>9.1f}m{row['p99']:>9.1f}m"
            f"{row['max']:>9.1f}m{throughput:>9}{row['errors']:>8}"
        )
        extras = {
            k: v
            for k, v in row.items()
            if k not in {"n", "mean", "p50", "p95", "p99", "max", "throughput", "errors", "error_rate"}
        }
        if extras:
            print(
                f"{'':<26}"
                + ", ".join(f"{k}={v:.1f}" if isinstance(v, float) else f"{k}={v}" for k, v in extras.items())
            )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--quick", action="store_true", help="about a fifth of the samples")
    parser.add_argument("--json", type=Path, help="write every number to this file")
    args = parser.parse_args()
    scale = 0.2 if args.quick else 1.0

    def n(full: int) -> int:
        return max(3, int(full * scale))

    report: dict[str, Any] = {"machine": machine(), "quick": args.quick}
    ports: Queue[int] = Queue()
    server = Process(target=serve, args=(ports, TOKENS, DELAY), daemon=True)
    server.start()
    try:
        with tempfile.TemporaryDirectory(prefix="codelens-load-") as name:
            tmp = Path(name)
            repos = {
                "codelens": copy_codelens(tmp / "repo-codelens"),
                "stdlib": copy_stdlib(tmp / "repo-stdlib"),
            }
            report["capture"] = scenario_capture(repos, tmp, n(5))
            small, large = tmp / "home-codelens", tmp / "home-stdlib"
            small_sid, large_sid = capture(small, repos["codelens"]), capture(large, repos["stdlib"])
            report["reads (stdlib, one warm client)"] = scenario_reads(large, large_sid, n(300))
            report["CLI, new process per command (stdlib)"] = scenario_cli(large, large_sid, n(25))
            report["concurrent searches (stdlib)"] = scenario_concurrent_reads(large, large_sid, n(150))
            report["searches during snapshot writes (stdlib)"] = scenario_reads_during_writes(
                large, large_sid, repos["codelens"], 12.0 * scale
            )
            report["evidence selection (stdlib)"] = scenario_evidence(large, large_sid, n(10))
            report["generation with fake model (codelens)"] = scenario_generation(
                small, small_sid, repos["codelens"], large, large_sid, ports.get(timeout=10), n(20)
            )
    finally:
        server.terminate()

    print(f"Machine: {report['machine']}")
    for title, rows in report.items():
        if isinstance(rows, dict) and title != "machine":
            nested = {k: v for k, v in rows.items() if isinstance(v, dict) and "p50" not in v}
            if nested and len(nested) == len(rows):
                for sub, subrows in nested.items():
                    table(f"{title}: {sub}", subrows)
            else:
                table(title, rows)
    if args.json:
        args.json.write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
