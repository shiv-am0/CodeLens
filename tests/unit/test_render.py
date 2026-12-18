"""`--render` output cannot be steered by text that reached an answer."""

import pytest

from codelens.cli import render_markdown
from codelens.records import transcript


def test_control_characters_are_escaped_and_markup_stays_literal(capsys: pytest.CaptureFixture[str]) -> None:
    render_markdown("Plain \x1b[31mred and [bold red]styled[/bold red] text.")
    out = capsys.readouterr().out
    assert "\x1b" not in out  # No real escape character reaches the terminal...
    assert "\\x1b[31m" in out  # ...it is shown as visible text instead.
    assert "[bold red]styled[/bold red]" in out  # rich markup is not interpreted.


def test_transcript_marks_speakers_and_unfinished_answers() -> None:
    messages = [
        {"role": "user", "content": "Where is X?", "status": "complete"},
        {"role": "assistant", "content": "In y.py [E1].", "status": "complete"},
        {"role": "user", "content": "And Z?", "status": "complete"},
        {"role": "assistant", "content": "Partial", "status": "cancelled"},
    ]
    text = transcript(messages)
    assert text.startswith("### You\n\nWhere is X?")
    assert "### CodeLens *(cancelled)*\n\nPartial" in text
    assert transcript([]) == "No messages yet."
