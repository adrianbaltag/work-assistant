"""Milestone 23b and 23d: ui-standards' hook parts. All folders, pictures and pages are made up.

23b: when ui-standards loads, Claude gets the picture names in the brain's ui_references/, or a line to tell the
engineer there are none, and whether they changed since the last time.
23d: three guards, each refusing unless "new_guards": "off" (31) and only logging WOULD-BLOCK with it: the skill ran
before a page edit, new colours are hex inside :root, and no new page without an approved mock-up.
"""

import io
import json
import sys
from pathlib import Path

import pytest

import gate_edit
import gate_hand
import gate_ui
import gates

from gate_helpers import commit_all, write

SCRIPTS = Path(__file__).resolve().parents[2] / "ticket-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import his_yes  # noqa: E402

PAGE = "<!doctype html><html><head><style>:root { --bg: #101820; } body { background: var(--bg); }</style></head>" \
       "<body>Orders</body></html>"
NONE_LINE = "No pictures in ui_references/: add some, or say go on without"


def guards_on(root):
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event, capsys):
    """Run one event alone. Returns (exit code, the text handed or "", the refusal text or "")."""
    capsys.readouterr()
    code = gates.main(stdin=io.StringIO(json.dumps(event)))
    out, err = capsys.readouterr()
    context = json.loads(out)["hookSpecificOutput"].get("additionalContext", "") if out.strip() else ""
    return code, context, err


def write_event(root, name, content=PAGE, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(root), "tool_name": "Write",
            "tool_input": {"file_path": str(root / name), "content": content}}


def edit_event(root, name, old, new, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(root), "tool_name": "Edit",
            "tool_input": {"file_path": str(root / name), "old_string": old, "new_string": new}}


def skill_loaded(root, session="s1", skill="ticket-flow:ui-standards"):
    return {"hook_event_name": "PostToolUse", "session_id": session, "cwd": str(root), "tool_name": "Skill",
            "tool_input": {"skill": skill}, "tool_response": {}}


def typed(root, words, session="s1", prompt_id="p1", transcript=None):
    return {"hook_event_name": "UserPromptSubmit", "session_id": session, "cwd": str(root), "prompt": words,
            "prompt_id": prompt_id, "transcript_path": str(transcript or root / "none.jsonl")}


def ready(root, session="s1"):
    """ui-standards ran and the page-file rules were handed (M16), so only this milestone's guards are left."""
    gate_edit.note_skill(session, "ui-standards")
    gate_hand.mark(root, session, "page-file")


@pytest.fixture
def brain(tmp_path, monkeypatch):
    folder = tmp_path / "brain"
    (folder / "ui_references").mkdir(parents=True)
    monkeypatch.setattr(gate_edit, "brain_folder", lambda root: folder)
    return folder


# ---------- 23b: the pictures ----------

def test_the_picture_names_are_handed_when_the_skill_loads(repo, brain, capsys):
    guards_on(repo)
    for name in ("calm-dashboard.png", "table.JPG", "cards.webp", "notes.txt"):
        (brain / "ui_references" / name).write_bytes(b"x")
    _, context, _ = fire(skill_loaded(repo), capsys)
    assert "calm-dashboard.png" in context and "table.JPG" in context and "cards.webp" in context
    assert "notes.txt" not in context
    assert "Read tool" in context


def test_no_pictures_tells_the_engineer(repo, brain, capsys):
    guards_on(repo)
    _, context, _ = fire(skill_loaded(repo), capsys)
    assert NONE_LINE in context


def test_no_brain_folder_tells_the_engineer_too(repo, monkeypatch, capsys):
    guards_on(repo)
    monkeypatch.setattr(gate_edit, "brain_folder", lambda root: None)
    _, context, _ = fire(skill_loaded(repo), capsys)
    assert NONE_LINE in context


def test_a_typed_slash_command_hands_the_names_too(repo, brain, capsys):
    guards_on(repo)
    (brain / "ui_references" / "calm.png").write_bytes(b"x")
    _, context, _ = fire(typed(repo, "/ticket-flow:ui-standards"), capsys)
    assert "calm.png" in context


def test_another_skill_hands_nothing(repo, brain, capsys):
    guards_on(repo)
    (brain / "ui_references" / "calm.png").write_bytes(b"x")
    _, context, _ = fire(skill_loaded(repo, skill="ticket-flow:tdd"), capsys)
    assert "calm.png" not in context


def test_a_change_since_the_last_hand_is_said(repo, brain, capsys):
    guards_on(repo)
    (brain / "ui_references" / "calm.png").write_bytes(b"x")
    _, first, _ = fire(skill_loaded(repo), capsys)
    _, same, _ = fire(skill_loaded(repo, session="s2"), capsys)
    (brain / "ui_references" / "bold.png").write_bytes(b"x")
    _, changed, _ = fire(skill_loaded(repo, session="s3"), capsys)
    assert gate_ui.FIRST in first
    assert gate_ui.SAME in same
    assert gate_ui.CHANGED in changed


def test_switch_off_logs_would_hand(repo, brain, capsys):
    guards_off(repo)
    (brain / "ui_references" / "calm.png").write_bytes(b"x")
    _, context, _ = fire(skill_loaded(repo), capsys)
    assert "calm.png" not in context
    assert "WOULD-HAND ui-pictures" in log_of(repo)


# ---------- 23d guard 1: the skill ran before a page edit ----------

def test_a_page_edit_without_the_skill_is_refused_with_the_switch_on(repo, capsys):
    guards_on(repo)
    gate_hand.mark(repo, "s1", "page-file")
    code, _, err = fire(write_event(repo, "static/app.css", ":root { --bg: #101820; }\n"), capsys)
    assert code == 2
    assert "skipped-skill" in err


def test_a_page_edit_without_the_skill_is_only_logged_with_the_switch_off(repo, capsys):
    guards_off(repo)
    code, _, _ = fire(write_event(repo, "static/app.css", ":root { --bg: #101820; }\n"), capsys)
    assert code == 0
    assert "WOULD-BLOCK skipped-skill static/app.css" in log_of(repo)


# ---------- 23d guard 2: new colours are hex inside :root ----------

def test_a_raw_colour_outside_root_is_refused_with_the_switch_on(repo, capsys):
    guards_on(repo)
    ready(repo)
    code, _, err = fire(write_event(repo, "static/app.css", ":root { --bg: #101820; }\n.card { color: #ff0000; }\n"),
                        capsys)
    assert code == 2
    assert "hex-root: static/app.css:2 #ff0000 outside :root" in err


def test_a_non_hex_colour_is_refused_with_the_switch_on(repo, capsys):
    guards_on(repo)
    ready(repo)
    code, _, err = fire(write_event(repo, "static/app.css", ":root { --bg: rgb(1, 2, 3); }\n"), capsys)
    assert code == 2
    assert "not hex: rgb(" in err


def test_a_raw_colour_is_only_logged_with_the_switch_off(repo, capsys):
    guards_off(repo)
    ready(repo)
    code, _, _ = fire(write_event(repo, "static/app.css", ".card { color: #ff0000; }\n"), capsys)
    assert code == 0
    assert "WOULD-BLOCK hex-root static/app.css:1 #ff0000 outside :root" in log_of(repo)


def test_hex_inside_root_passes(repo, capsys):
    guards_on(repo)
    ready(repo)
    code, _, _ = fire(write_event(repo, "static/app.css", ":root { --bg: #101820; }\n.card { color: var(--bg); }\n"),
                      capsys)
    assert code == 0


def test_an_edit_is_judged_on_the_lines_it_adds_only(repo, capsys):
    write(repo, "static/app.css", ".old { color: #123456; }\n.card { color: var(--bg); }\n")
    commit_all(repo)
    guards_on(repo)
    ready(repo)
    code, _, _ = fire(edit_event(repo, "static/app.css", "var(--bg)", "var(--text)"), capsys)
    assert code == 0
    code, _, err = fire(edit_event(repo, "static/app.css", "var(--bg)", "#00ff00"), capsys)   # the file is unchanged
    assert code == 2
    assert "#00ff00 outside :root" in err


def test_chart_code_in_a_script_block_is_left_to_dataviz(repo, capsys):
    guards_on(repo)
    ready(repo)
    page = "<html><body><script>const colours = ['#ff0000'];</script></body></html>"
    code, _, err = fire(write_event(repo, "templates/chart.html", page), capsys)
    assert "hex-root" not in err


def test_a_flowchart_page_skips_the_colour_guard(repo, capsys):
    guards_on(repo)
    ready(repo)
    code, _, err = fire(write_event(repo, "docs/diagrams/flow.html", "<p style=\"color: #ff0000\">x</p>"), capsys)
    assert "hex-root" not in err


# ---------- 23d guard 3: no new page without an approved mock-up ----------

def approve(root, mockup, tmp_path, session="s1"):
    """The mock-up asked about (mockup_yes.py ask), and the engineer typed yes (his_yes.py)."""
    transcript = tmp_path / "talk.jsonl"
    transcript.write_text(json.dumps({"type": "user", "promptId": "p9", "origin": {"kind": "human"}}) + "\n",
                          encoding="utf-8")
    gate_ui.ask_yes(root, root / mockup)
    his_yes.note(typed(root, "yes", session=session, prompt_id="p9", transcript=transcript))


def test_a_new_page_without_a_mockup_is_refused_with_the_switch_on(repo, capsys):
    guards_on(repo)
    ready(repo)
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 2
    assert "mockup: templates/orders.html" in err
    assert "design-system/mockup-orders.html" in err


def test_a_new_page_without_a_mockup_is_only_logged_with_the_switch_off(repo, capsys):
    guards_off(repo)
    ready(repo)
    code, _, _ = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 0
    assert "WOULD-BLOCK mockup templates/orders.html" in log_of(repo)


def test_a_mockup_without_the_yes_is_refused(repo, capsys):
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 2
    assert "not approved" in err


def test_an_approved_mockup_lets_the_new_page_through(repo, tmp_path, capsys):
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    approve(repo, "design-system/mockup-orders.html", tmp_path)
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 0, err
    ready(repo, session="s2")
    code, _, err = fire(write_event(repo, "static/orders.html", session="s2"), capsys)   # kept: a later session too
    assert code == 0, err


def test_a_mockup_changed_after_the_yes_is_refused(repo, tmp_path, capsys):
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    approve(repo, "design-system/mockup-orders.html", tmp_path)
    assert fire(write_event(repo, "templates/orders.html"), capsys)[0] == 0
    write(repo, "design-system/mockup-orders.html", PAGE.replace("Orders", "Late orders"))
    code, _, err = fire(write_event(repo, "static/orders.html"), capsys)
    assert code == 2
    assert "changed since" in err


def test_a_mockup_changed_between_the_ask_and_the_page_is_not_approved(repo, tmp_path, capsys):
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    approve(repo, "design-system/mockup-orders.html", tmp_path)
    write(repo, "design-system/mockup-orders.html", PAGE.replace("Orders", "Late orders"))
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 2
    assert "not approved" in err


def test_a_second_mockup_ask_before_the_page_keeps_the_first_yes(repo, tmp_path, capsys):
    """Review fix: the yes to mock-up A is kept when mock-up B is asked before page A is written."""
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    write(repo, "design-system/mockup-stock.html", PAGE.replace("Orders", "Stock"))
    approve(repo, "design-system/mockup-orders.html", tmp_path)
    gate_ui.ask_yes(repo, repo / "design-system/mockup-stock.html")
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 0, err


def test_another_scripts_ask_before_the_page_keeps_the_mockup_yes(repo, tmp_path, capsys):
    """Review fix: Claude runs a script that asks his yes (swap_handoff.py): the hook before that command keeps
    the mock-up's yes, so the new ask does not wipe it."""
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    approve(repo, "design-system/mockup-orders.html", tmp_path)
    run_swap = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Bash",
                "tool_input": {"command": "python3 swap_handoff.py"}}
    assert fire(run_swap, capsys)[0] == 0
    his_yes.ask(repo, "swap the handoff")
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 0, err


def test_a_yes_to_another_question_does_not_approve_the_mockup(repo, tmp_path, capsys):
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    his_yes.ask(repo, "swap the handoff")
    transcript = tmp_path / "talk.jsonl"
    transcript.write_text(json.dumps({"type": "user", "promptId": "p9", "origin": {"kind": "human"}}) + "\n",
                          encoding="utf-8")
    his_yes.note(typed(repo, "yes", prompt_id="p9", transcript=transcript))
    code, _, _ = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 2


def test_no_mockup_for_this_one_lets_the_new_page_through_this_session(repo, capsys):
    guards_on(repo)
    ready(repo)
    ready(repo, session="s2")
    fire(typed(repo, "No mock-up for this one, it is a tiny page."), capsys)
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 0, err
    code, _, _ = fire(write_event(repo, "templates/orders.html", session="s2"), capsys)
    assert code == 2


def test_a_change_to_an_existing_page_passes(repo, capsys):
    write(repo, "templates/orders.html", PAGE)
    commit_all(repo)
    guards_on(repo)
    ready(repo)
    code, _, err = fire(write_event(repo, "templates/orders.html", PAGE.replace("Orders", "All orders")), capsys)
    assert code == 0, err


def test_a_page_on_disk_but_not_committed_passes(repo, capsys):
    write(repo, "templates/orders.html", PAGE)
    guards_on(repo)
    ready(repo)
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 0, err


@pytest.mark.parametrize("name", ["design-system/mockup-orders.html", "docs/diagrams/flow.html",
                                  "docs/explain-orders.html", "static/orders.css", "static/orders.js",
                                  "templates/orders.jinja"])
def test_each_skip_passes(repo, capsys, name):
    guards_on(repo)
    ready(repo)
    code, _, err = fire(write_event(repo, name, ":root { --bg: #101820; }\n" if name.endswith(".css") else PAGE),
                        capsys)
    assert "mockup:" not in err


def test_a_page_outside_the_project_passes(repo, tmp_path, capsys):
    guards_on(repo)
    ready(repo)
    outside = tmp_path / "explain.html"
    event = write_event(repo, "x.html")
    event["tool_input"]["file_path"] = str(outside)
    code, _, err = fire(event, capsys)
    assert "mockup:" not in err


def test_the_skips_are_listed_before_the_code():
    doc = gate_ui.__doc__
    for skip in ("design-system/", "docs/diagrams/", "docs/", "outside the project", "non-.html"):
        assert skip in doc


# ---------- mockup_yes.py: the ask the engineer's yes answers ----------

def mockup_yes_script():
    """The script as Claude runs it, from the skill's folder."""
    import importlib.util
    path = SCRIPTS.parent / "skills" / "ui-standards" / "scripts" / "mockup_yes.py"
    spec = importlib.util.spec_from_file_location("mockup_yes", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_mockup_yes_ask_waits_for_the_yes(repo, capsys):
    write(repo, "design-system/mockup-orders.html", PAGE)
    script = mockup_yes_script()
    assert script.main(["ask", str(repo / "design-system" / "mockup-orders.html")]) == 0
    assert "type yes" in capsys.readouterr().out
    asked = json.loads((repo / ".claude" / "state" / "yes.json").read_text(encoding="utf-8"))
    assert asked["what"].startswith("mock-up design-system/mockup-orders.html ")


def test_mockup_yes_names_a_missing_mockup(repo, capsys):
    script = mockup_yes_script()
    assert script.main(["ask", str(repo / "design-system" / "mockup-nope.html")]) == 1
    assert "mockup-nope.html" in capsys.readouterr().out


# ---------- the refusal says where the yes stands (live try 2026-12-14) ----------

def test_no_ask_yet_names_the_real_script_path(repo, capsys):
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    _, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert str(SCRIPTS.parent / "skills" / "ui-standards" / "scripts" / "mockup_yes.py") in err
    assert "${CLAUDE_SKILL_DIR}" not in err


def test_an_ask_waiting_says_so(repo, capsys):
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    gate_ui.ask_yes(repo, repo / "design-system" / "mockup-orders.html")
    _, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert "waiting for the engineer's yes" in err


def test_a_yes_not_typed_by_a_person_says_so(repo, tmp_path, capsys):
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    gate_ui.ask_yes(repo, repo / "design-system" / "mockup-orders.html")
    transcript = tmp_path / "talk.jsonl"
    transcript.write_text(json.dumps({"type": "user", "promptId": "p9"}) + "\n", encoding="utf-8")   # no human mark
    his_yes.note(typed(repo, "yes", prompt_id="p9", transcript=transcript))
    code, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    assert code == 2
    assert "not marked as typed by the engineer" in err


def test_no_ask_yet_hands_python_and_a_quoted_path(repo, capsys):
    """Final review 7: on Windows `python3` is often the Store stub; hooks.json uses `python`. A space in the
    user name breaks an unquoted path."""
    guards_on(repo)
    ready(repo)
    write(repo, "design-system/mockup-orders.html", PAGE)
    _, _, err = fire(write_event(repo, "templates/orders.html"), capsys)
    script = SCRIPTS.parent / "skills" / "ui-standards" / "scripts" / "mockup_yes.py"
    assert f'run python "{script}" ask' in err
    assert "python3" not in err
