"""Milestone 24b: before a Write or Edit of a chart in docs/diagrams/, the project checks run the flowchart skill's
7 checks (check_chart.py) on the text the edit would leave. A bad chart is refused where gates.json has
"new_guards": "on", and only logged WOULD-BLOCK elsewhere. Every other file is skipped.

The good chart is the flowchart skill's template. All folders are made up.
"""

import io
import json
from pathlib import Path

import gate_hand
import gates

from gate_helpers import write

TEMPLATE = (Path(__file__).resolve().parents[2] / "ticket-flow" / "skills" / "flowchart" / "template.html").read_text(
    encoding="utf-8")
BAD = TEMPLATE.replace("Alarm comes in", "When a new alarm comes in here")


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def guards_on(root):
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def rules_handed(root, session="s1"):
    """The page-file rules were handed this session (M16, once, and they send charts to the flowchart skill)."""
    gate_hand.mark(root, session, "page-file")


def fire(event, capsys):
    capsys.readouterr()
    code = gates.main(stdin=io.StringIO(json.dumps(event)))
    return code, capsys.readouterr().err


def write_event(root, name, content, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(root), "tool_name": "Write",
            "tool_input": {"file_path": str(root / name), "content": content}}


def edit_event(root, name, old, new, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(root), "tool_name": "Edit",
            "tool_input": {"file_path": str(root / name), "old_string": old, "new_string": new}}


def test_a_bad_chart_is_refused_with_the_switch_on(repo, capsys):
    guards_on(repo)
    code, err = fire(write_event(repo, "docs/diagrams/alarms.html", BAD), capsys)
    assert code == 2
    assert "chart: docs/diagrams/alarms.html: check 5 (words): box 'start' has 7 words" in err
    assert "Fix:" in err


def test_a_bad_chart_is_only_logged_with_the_switch_off(repo, capsys):
    guards_off(repo)
    code, err = fire(write_event(repo, "docs/diagrams/alarms.html", BAD), capsys)
    assert code == 0
    assert "WOULD-BLOCK chart docs/diagrams/alarms.html: check 5 (words)" in log_of(repo)


def test_a_good_chart_passes_with_the_switch_on(repo, capsys):
    guards_on(repo)
    rules_handed(repo)
    code, err = fire(write_event(repo, "docs/diagrams/alarms.html", TEMPLATE), capsys)
    assert code == 0, err
    assert "chart" not in log_of(repo)


def test_an_edit_that_breaks_a_chart_is_judged_on_the_text_it_leaves(repo, capsys):
    write(repo, "docs/diagrams/alarms.html", TEMPLATE)
    guards_on(repo)
    code, err = fire(edit_event(repo, "docs/diagrams/alarms.html", '<rect x="500" y="170"', '<rect x="400" y="170"'),
                     capsys)
    assert code == 2
    assert "check 2 (boxes overlap): box 'crit' and box 'log' overlap" in err


def test_an_edit_that_keeps_a_chart_good_passes(repo, capsys):
    write(repo, "docs/diagrams/alarms.html", TEMPLATE)
    guards_on(repo)
    rules_handed(repo)
    code, err = fire(edit_event(repo, "docs/diagrams/alarms.html", "What happens to a new alarm",
                                "What happens to each new alarm"), capsys)
    assert code == 0, err


def test_a_chart_in_a_subfolder_of_diagrams_is_checked_too(repo, capsys):
    guards_on(repo)
    code, err = fire(write_event(repo, "docs/diagrams/team/alarms.html", BAD), capsys)
    assert code == 2 and "chart: docs/diagrams/team/alarms.html" in err


def test_other_files_are_skipped(repo, capsys):
    guards_on(repo)
    for name in ("docs/explain.html", "docs/diagrams/notes.md", "templates/alarms.html"):
        fire(write_event(repo, name, BAD), capsys)
    assert "chart" not in log_of(repo)


def test_a_chart_needs_no_ui_standards_run(repo, capsys):
    """The flowchart skill says not to run ui-standards for a chart: its own look is the template's :root."""
    guards_on(repo)
    fire(write_event(repo, "docs/diagrams/alarms.html", TEMPLATE), capsys)
    assert "skipped-skill" not in log_of(repo)
