"""Evidence selection and the citation validation applied before any answer is accepted."""

import re
from pathlib import Path

import pytest

from codelens import context, persistence
from codelens.application import Browser
from codelens.context import (
    INSUFFICIENT_LIMIT,
    SIGNALS,
    TOPICS,
    WINDOW,
    encode,
    finish,
    importing,
    kind,
    question_terms,
    request,
    score,
    signature,
    stem,
    topic_signals,
    window,
    word,
)
from codelens.domain import Evidence, GenerationError, Locations

# Dense with the api section's keywords, so it would outrank real code without demotion.
KEYWORDS = "route router endpoint schema\n" * 3


def evidence_paths(
    tmp_path: Path, files: dict[str, str], section: str, question: str | None = None
) -> list[str]:
    """Capture `files` as a local repository and return the paths `section` would cite, in order."""
    repo = tmp_path / "repo"
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    locations = Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")
    sid = Browser(offline=True, locations=locations).open(str(repo))["session_id"]
    with persistence.connect(locations) as db:
        snapshot = persistence.session(db, sid)["snapshot_id"]
        _, evidence = request(db, snapshot, section, question, [], 12000)
    return [item["path"] for item in evidence]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("frontend/package-lock.json", "generated"),
        ("Cargo.lock", "generated"),
        ("static/app.min.js", "generated"),
        ("tests/unit/test_api.py", "test"),
        ("pkg/handler_test.go", "test"),
        ("web/src/api.spec.ts", "test"),
        ("backend/conftest.py", "test"),
        ("docs/PLAN.md", "doc"),
        ("notes.txt", "doc"),
        ("README.md", "code"),
        ("backend/requirements.txt", "code"),
        ("src/app/routes.py", "code"),
        ("go.sum", "generated"),
        ("Gemfile.lock", "generated"),
        ("gradle.lockfile", "generated"),
        ("src/test/java/shop/CartTest.java", "test"),
        ("app/src/main/kotlin/CartTests.kt", "test"),
        ("Shop.Tests/CartService.cs", "test"),
        ("spec/models/user_spec.rb", "test"),
        ("src/main/java/shop/Latest.java", "code"),
    ],
)
def test_kind_classifies_paths(path: str, expected: str) -> None:
    assert kind(path) == expected


FILES = {
    "routes.py": '@router.get("/items")\ndef items(): ...\n',
    "tests/test_routes.py": KEYWORDS,
    "docs/NOTES.md": KEYWORDS,
    "package-lock.json": KEYWORDS * 5,
    "unrelated.py": "x = 1\n",
}


def test_code_outranks_denser_docs_and_tests_and_lock_files_are_skipped(tmp_path: Path) -> None:
    # Docs follow code; files matching nothing come last; tests and lock files never appear.
    assert evidence_paths(tmp_path, FILES, "api") == ["routes.py", "docs/NOTES.md", "unrelated.py"]


def test_chat_keeps_tests_after_code_in_score_order(tmp_path: Path) -> None:
    question = "route router endpoint schema"
    assert evidence_paths(tmp_path, FILES, "chat", question) == [
        "routes.py",
        "tests/test_routes.py",
        "docs/NOTES.md",
        "unrelated.py",
    ]


@pytest.mark.parametrize(("section", "kept"), [("api", False), ("database", False), ("folders", True)])
def test_tests_are_kept_only_where_they_are_the_point(tmp_path: Path, section: str, kept: bool) -> None:
    assert ("tests/test_routes.py" in evidence_paths(tmp_path, FILES, section)) is kept


def test_suggestions_rank_tests_as_code(tmp_path: Path) -> None:
    files = {
        "app.py": "def run(): raise ValueError('error')\n",
        "tests/test_app.py": "def test_error(): ...  # retry timeout validation exception error\n",
    }
    assert evidence_paths(tmp_path, files, "suggestions") == ["tests/test_app.py", "app.py"]


@pytest.mark.parametrize(
    ("term", "text", "found"),
    [
        ("main", "src/main.py", True),
        ("main", "app_main.py", True),
        ("main", "src/codelens/domain.py", False),
        ("route", "backend/app/api/routes.py", True),
        ("app.get", "@app.get('/a')", True),
        ("app.get", "myapp.get('/a')", False),
    ],
)
def test_keywords_match_only_at_the_start_of_a_word(term: str, text: str, found: bool) -> None:
    assert bool(word(term).pattern.search(text)) is found


@pytest.mark.parametrize(
    ("section", "sample"),
    [
        ("overview", "[project]\nname = 'demo'\n"),
        ("architecture", 'if __name__ == "__main__":\n    main()\n'),
        ("architecture", "[project.scripts]\ndemo = 'demo.cli:main'\n"),
        ("architecture", "services:\n  db:\n    image: postgres\n"),
        ("architecture", "app = typer.Typer()\n"),
        ("architecture", 'CMD ["python", "main.py"]\n'),
        ("api", '@router.get("/items")\n'),
        ("api", "@app.command()\ndef open(): ...\n"),
        ("api", "urlpatterns = [path('a/', view)]\n"),
        ("api", "app.post('/login', handler)\n"),
        ("database", "CREATE TABLE users(id INTEGER PRIMARY KEY)\n"),
        ("database", "CREATE VIRTUAL TABLE search USING fts5(body)\n"),
        ("database", "id: Mapped[int] = mapped_column(primary_key=True)\n"),
        ("database", "op.create_table('users')\n"),
        ("database", "class User(models.Model):\n"),
        ("diagram", "app.include_router(router)\n"),
        ("readme", "Run pip install codelens first.\n"),
        ("suggestions", "# TODO: handle retries\n"),
        ("suggestions", "except Exception as exc:\n"),
        # Java and Spring
        ("architecture", "    public static void main(String[] args) {\n"),
        ("architecture", "@SpringBootApplication\n"),
        ("api", '    @GetMapping("/{id}")\n'),
        ("api", '@RequestMapping("/items")\n'),
        ("api", "    @GET\n"),
        ("database", "@Entity\n"),
        ("database", "    @ManyToOne\n"),
        ("suggestions", "        } catch (Exception e) {\n"),
        ("suggestions", "            e.printStackTrace();\n"),
        # Go
        ("architecture", "func main() {\n"),
        ("api", '\tr.GET("/items", listItems(db))\n'),
        ("api", '\thttp.HandleFunc("/health", health)\n'),
        ("database", '\tName string `gorm:"size:200"`\n'),
        ("database", "\t_ = db.AutoMigrate(&Item{})\n"),
        ("suggestions", "\t\tpanic(err)\n"),
        ("suggestions", "\t_ = c.ShouldBindJSON(&order)\n"),
        ("suggestions", "\t// TODO: paginate\n"),
        # Rust
        ("architecture", "#[tokio::main]\nasync fn main() {\n"),
        ("api", '        .route("/items", get(list_items))\n'),
        ("api", '#[get("/items")]\n'),
        ("database", "#[derive(Serialize, sqlx::FromRow)]\n"),
        ("database", "diesel::table! {\n"),
        ("suggestions", "    let pool = connect(url).await.unwrap();\n"),
        ("suggestions", '    todo!("orders")\n'),
    ],
)
def test_signals_recognize_definitions(section: str, sample: str) -> None:
    assert any(re.search(s, sample, re.IGNORECASE | re.MULTILINE) for s in SIGNALS[section])


@pytest.mark.parametrize(
    "sample",
    [
        "from fastapi import APIRouter\n",
        "import argparse\n",
        "from sqlalchemy.orm import mapped_column\n",
        "model migration create table primary foreign sqlalchemy schema.sql\n",
        "import org.springframework.web.bind.annotation.GetMapping;\n",
        "import jakarta.persistence.Entity;\n",
        '\t"github.com/gin-gonic/gin"\n',
        "use axum::routing::{get, post};\n",
        "use sqlx::FromRow;\n",
    ],
)
def test_imports_and_keyword_lists_are_not_definitions(sample: str) -> None:
    assert not any(re.search(s, sample, re.IGNORECASE | re.MULTILINE) for ps in SIGNALS.values() for s in ps)


def test_signals_never_match_their_own_source() -> None:
    """context.py lists keywords and patterns; it must not look like the code it describes."""
    source = Path(context.__file__).read_text()
    hits = [s for ps in SIGNALS.values() for s in ps if re.search(s, source, re.IGNORECASE | re.MULTILINE)]
    assert hits == []


def test_a_file_defining_routes_outranks_a_file_listing_route_keywords(tmp_path: Path) -> None:
    files = {
        "keywords.py": 'TERMS = "route router endpoint schema serializer"\n' * 3,
        "handlers.py": '@router.get("/a")\ndef a(): ...\n@router.post("/b")\ndef b(): ...\n'
        '@router.delete("/c")\ndef c(): ...\n',
    }
    assert evidence_paths(tmp_path, files, "api") == ["handlers.py", "keywords.py"]


EVIDENCE: list[Evidence] = [
    {"label": "E1", "path": "app.py", "start": 3, "end": 9, "chunk_id": 1, "text": "..."},
    {"label": "E2", "path": "db.py", "start": 1, "end": 4, "chunk_id": 2, "text": "..."},
]


def test_cited_answer_gets_reference_lines_for_cited_labels_only() -> None:
    result = finish("Routes live in app.py [E1].", "overview", EVIDENCE)
    assert result == "Routes live in app.py [E1].\n\n[E1] app.py:L3-L9"


@pytest.mark.parametrize(
    "text",
    ["", "   ", "No citations at all.", "Cites a passage that was never supplied [E7]."],
)
def test_rejects_missing_or_unknown_citations(text: str) -> None:
    with pytest.raises(GenerationError):
        finish(text, "overview", EVIDENCE)


def test_readme_cites_in_html_comments_and_gets_comment_references() -> None:
    reply = "# Demo\n\nInstall with pip.\n<!-- [E1] -->\n\nConfigure the database.\n<!-- [E2] -->"
    result = finish(reply, "readme", EVIDENCE)
    assert result == reply + "\n\n<!-- [E1] app.py:L3-L9 -->\n<!-- [E2] db.py:L1-L4 -->"
    visible = re.sub(r"<!--.*?-->", "", result, flags=re.DOTALL)
    assert "[E" not in visible  # Rendered, the README shows no labels or references.


def test_readme_without_any_citation_is_still_rejected() -> None:
    with pytest.raises(GenerationError, match="citations"):
        finish("# Demo\n\nInstall with pip, then run it.", "readme", EVIDENCE)


def test_long_uncited_answer_cannot_pass_by_mentioning_insufficient_evidence() -> None:
    answer = (
        "The database stores users, orders and invoices in three tables. " * 8
        + "Insufficient evidence for indexes."
    )
    with pytest.raises(GenerationError, match="briefly"):
        finish(answer, "database", EVIDENCE)


def test_brief_insufficient_evidence_reply_up_to_the_limit_is_accepted() -> None:
    reply = "Insufficient evidence: " + "x" * (INSUFFICIENT_LIMIT - len("Insufficient evidence: "))
    assert finish(reply, "database", EVIDENCE) == reply
    with pytest.raises(GenerationError):
        finish(reply + "x", "database", EVIDENCE)


def test_explicit_insufficient_evidence_is_accepted_without_citations() -> None:
    text = "There is Insufficient Evidence to describe the database."
    assert finish(text, "database", EVIDENCE) == text


def test_diagram_references_are_mermaid_comments() -> None:
    text = "flowchart TD\n  A --> B\n%% [E2]"
    assert finish(text, "diagram", EVIDENCE).endswith("\n\n%% [E2] db.py:L1-L4")


@pytest.mark.parametrize(
    "text",
    ["```mermaid\nflowchart TD\n  A --> B\n```\n%% [E1]", "sequenceDiagram\n  A->>B: hi\n%% [E1]"],
)
def test_diagram_must_be_a_raw_flowchart(text: str) -> None:
    with pytest.raises(GenerationError):
        finish(text, "diagram", EVIDENCE)


def test_signature_ignores_key_order() -> None:
    assert encode({"b": 1, "a": "é"}) == '{"a":"é","b":1}'
    assert signature({"a": 1, "b": 2}) == signature({"b": 2, "a": 1})


def test_code_shapes_inside_tests_earn_no_signal_points(tmp_path: Path) -> None:
    # Even where tests rank as code, a fixture full of broad excepts is not the code to improve.
    handler = "try:\n    run()\nexcept Exception as exc:\n    log(exc)\n"
    files = {"app.py": handler * 2, "tests/test_app.py": handler * 3}
    assert evidence_paths(tmp_path, files, "suggestions") == ["app.py", "tests/test_app.py"]


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ("from a import b\nimport os\nx = 1\n", [True, True, False]),
        ("from a import (\n    b,\n)\nx = 1\n", [True, True, True, False]),
        (
            'import { Router } from "express";\nconst db = require("db");\nrouter.get("/a")\n',
            [True, True, False],
        ),
        ("package shop;\nimport java.util.List;\npublic class Cart {}\n", [True, True, False]),
        ('package main\n\nimport (\n\t"fmt"\n)\nfunc main() {}\n', [True, False, True, True, True, False]),
        (
            "use std::io;\nuse axum::{\n    Router,\n};\nmod db;\nfn main() {}\n",
            [True, True, True, True, True, False],
        ),
        ('#include <stdio.h>\nusing System.Text;\nrequire "json"\nint x;\n', [True, True, True, False]),
        ("important = 1\nimporter.run()\n", [False, False]),
    ],
)
def test_import_lines_are_recognized_across_languages(source: str, expected: list[bool]) -> None:
    assert importing(source.splitlines(keepends=True)) == expected


def test_import_lines_earn_no_keyword_points() -> None:
    terms = [word("fastapi"), word("router")]
    assert score("pkg/__init__.py", "from fastapi import APIRouter\nimport router\n", terms, []) == 0
    assert score("app.py", "router = fastapi.APIRouter()\n", terms, []) == 2


def test_window_settles_on_definitions_not_the_imports_above_them() -> None:
    shapes = [re.compile(s, re.IGNORECASE | re.MULTILINE) for s in SIGNALS["api"]]
    imports = ["from fastapi.routing import router\n"] * 30  # Two keywords each: worth 2 if not skipped.
    body = ["x = 1\n"] * 10 + ['@router.get("/items")\n', "def items(): ...\n"] * 3
    first, last = window(imports + body, [word("router"), word("fastapi")], shapes)
    assert (first, last) == (len(imports + body) - WINDOW, len(imports + body))
    assert window(["a\n"] * 5, [], shapes) == (0, 5)  # Short chunks are taken whole.


def test_route_passage_shows_routes_even_below_a_long_import_block(tmp_path: Path) -> None:
    imports = "".join(f"from app.module{i} import thing{i}\n" for i in range(40))
    files = {"routes.py": imports + '@router.get("/items")\ndef items(): ...\n'}
    repo_paths = evidence_paths(tmp_path, files, "api")
    assert repo_paths == ["routes.py"]
    locations = Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")
    with persistence.connect(locations) as db:
        sid = persistence.sessions(db, 1, 0)[0]["session_id"]
        _, evidence = request(db, persistence.session(db, sid)["snapshot_id"], "api", None, [], 12000)
    assert '@router.get("/items")' in evidence[0]["text"]


@pytest.mark.parametrize(
    "text",
    [
        "router = APIRouter()\nrouter.get('/a')\n",
        "from fastapi import APIRouter\nimport router\n",
        "ROUTER ENDPOINT Route\n",
        "myrouter.endpoint = schema\n",
        "x = 1\n",
        "",
    ],
)
def test_substring_shortcut_never_changes_a_score(text: str) -> None:
    """score() skips the regex for keywords whose plain text is absent; the result must match
    counting every keyword's regex over the non-import lines, as before the shortcut."""
    terms = [word(t) for t in ("route", "router", "endpoint", "schema", "missing")]
    rows = text.lower().split("\n")
    body = "\n".join(row for row, skip in zip(rows, importing(rows), strict=True) if not skip)
    expected = sum(
        4 * bool(t.pattern.search("api/routes.py")) + min(3, len(t.pattern.findall(body))) for t in terms
    )
    assert score("api/routes.py", text, terms, []) == expected


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("registered", "register"),
        ("routes", "route"),
        ("migrations", "migration"),
        ("handling", "handl"),
        ("dependencies", "dependenc"),
        ("started", "start"),
        ("status", "status"),
        ("class", "class"),
        ("string", "string"),
        ("used", "used"),
        ("http", "http"),
    ],
)
def test_stem_trims_one_common_ending(word: str, expected: str) -> None:
    assert stem(word) == expected


def test_question_terms_drop_stop_words_and_repeats() -> None:
    question = "Which HTTP routes does this service expose, and where are routes registered?"
    assert question_terms(question) == ["http", "route", "service", "expose", "register"]


@pytest.mark.parametrize(
    ("question", "sections"),
    [
        ("Which HTTP routes does this service expose?", {"api"}),
        ("How are database schema migrations applied?", {"database"}),
        ("Where is the application started?", {"architecture"}),
        ("Why does the import retry on errors?", {"suggestions"}),
        ("What is the status of this class?", set()),
    ],
)
def test_questions_borrow_the_signals_of_the_topics_they_mention(question: str, sections: set[str]) -> None:
    picked = set(topic_signals(question_terms(question)))
    assert {s for s in TOPICS if set(SIGNALS[s]) <= picked} == sections


def test_chat_about_routes_gets_the_route_table_not_the_busiest_handlers(tmp_path: Path) -> None:
    """The recorded demo's bug: handlers mention http far more often than the route table."""
    imports = 'package api\n\nimport (\n\t"net/http"\n\t"github.com/gin-gonic/gin"\n)\n\n'
    table = 'func Register(r *gin.Engine) {\n\tr.GET("/items", list)\n\tr.POST("/items", create)\n}\n\n'
    handlers = "".join(
        f"func h{i}(c *gin.Context) {{\n\tc.JSON(http.StatusOK, nil)\n\tc.Status(http.StatusCreated)\n}}\n"
        for i in range(12)
    )
    evidence_paths(tmp_path, {"routes.go": imports + table + handlers}, "chat", "unused")
    locations = Locations(tmp_path / "data", tmp_path / "config", tmp_path / "cache")
    question = "Which HTTP routes does this service expose, and where are they registered?"
    with persistence.connect(locations) as db:
        sid = persistence.sessions(db, 1, 0)[0]["session_id"]
        _, evidence = request(db, persistence.session(db, sid)["snapshot_id"], "chat", question, [], 12000)
    assert 'r.GET("/items", list)' in evidence[0]["text"]
