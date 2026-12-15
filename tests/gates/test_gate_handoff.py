"""Milestone 10: the handoff guard. Claude writes the handoff only in the agreed shape and in handoffs/.

Refused unless gates.json says "new_guards": "off" (31), there logged as WOULD-BLOCK. Made-up repo (tmp_path).
"""
import io
import json
import sys
from pathlib import Path

import pytest

import gates

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_handoff import GOOD  # noqa: E402


def guards_on(repo):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def write(repo, name, content=GOOD):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Write",
            "tool_input": {"file_path": str(repo / name), "content": content}}


def edit(repo, name, old, new):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Edit",
            "tool_input": {"file_path": str(repo / name), "old_string": old, "new_string": new}}


def shell(repo, command):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Bash",
            "tool_input": {"command": command}}


# ---------- the shape ----------

@pytest.mark.parametrize("name", ["handoffs/HANDOFF.md", "handoffs/HANDOFF-new.md"])
def test_a_handoff_in_the_agreed_shape_goes_through(repo, name):
    guards_on(repo)
    assert fire(write(repo, name)) == 0
    assert "handoff" not in log_of(repo)


@pytest.mark.parametrize("cut", ["## Now working on\n", "## Next up\n", "## Last update\n", "## Watch out\n",
                                 "## Files that matter\n", "## Open, Claude's ideas\n"])
def test_a_handoff_without_a_heading_is_refused(repo, cut, capsys):
    guards_on(repo)
    assert fire(write(repo, "handoffs/HANDOFF.md", GOOD.replace(cut, ""))) == 2
    err = capsys.readouterr().err
    assert "handoff-shape" in err and cut.strip() in err
    assert "BLOCKED handoff-shape" in log_of(repo)


def test_a_handoff_without_boxes_is_refused(repo, capsys):
    guards_on(repo)
    no_boxes = GOOD.replace("- [x] ", "- ").replace("- [ ] ", "- ")
    assert fire(write(repo, "handoffs/HANDOFF.md", no_boxes)) == 2
    assert "tick box" in capsys.readouterr().err


def test_a_bad_last_update_date_is_refused(repo, capsys):
    guards_on(repo)
    bad = GOOD.replace("- 2026-12-14 — watering", "- 12/14/2026 — watering")
    assert fire(write(repo, "handoffs/HANDOFF.md", bad)) == 2
    assert "YYYY-MM-DD" in capsys.readouterr().err


def test_a_secret_is_refused_and_not_logged(repo, capsys):
    guards_on(repo)
    token = "xoxb-" + "1234567890-1234567890-abcdefabcdef"
    assert fire(write(repo, "handoffs/HANDOFF.md", GOOD.replace("A week view.", token))) == 2
    assert "token" in capsys.readouterr().err
    assert token not in log_of(repo)


def test_an_edit_is_judged_on_the_text_after_it(repo, capsys):
    guards_on(repo)
    (repo / "handoffs").mkdir()
    (repo / "handoffs" / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
    assert fire(edit(repo, "handoffs/HANDOFF.md", "- [ ] Add a sort button", "- [x] Add a sort button")) == 0
    assert fire(edit(repo, "handoffs/HANDOFF.md", "## Watch out\n", "")) == 2
    assert "## Watch out" in capsys.readouterr().err


def test_where_the_project_turns_them_off_it_only_logs(repo):
    guards_off(repo)
    assert fire(write(repo, "handoffs/HANDOFF.md", GOOD.replace("## Next up\n", ""))) == 0
    assert "WOULD-BLOCK handoff-shape" in log_of(repo)


# ---------- the place ----------

@pytest.mark.parametrize("name", ["HANDOFF.md", "docs/HANDOFF.md", "handoff-notes.md", "docs/Handoff-old.md"])
def test_a_handoff_outside_handoffs_is_refused(repo, name, capsys):
    guards_on(repo)
    assert fire(write(repo, name)) == 2
    assert "handoff-place" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["handoffs/notes.md", "handoffs/handoff.md", "handoffs/old/HANDOFF.md"])
def test_any_other_file_in_handoffs_is_refused(repo, name, capsys):
    guards_on(repo)
    assert fire(write(repo, name)) == 2
    assert "handoff-place" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["COMPLETED_HANDOFFS/handoff-20261214-0912.md", "completed_handoffs/x.md"])
def test_a_write_in_completed_handoffs_is_refused(repo, name, capsys):
    guards_on(repo)
    assert fire(write(repo, name)) == 2
    assert "handoff-done" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["app.py", "docs/notes.md", "README.md", "tests/test_app.py"])
def test_files_it_skips_are_not_judged(repo, name):
    guards_on(repo)
    fire(write(repo, name, "anything"))
    assert "handoff" not in log_of(repo)


# ---------- OPEN_ITEMS.md lives in the brain only (milestone 13) ----------

@pytest.mark.parametrize("name", ["OPEN_ITEMS.md", "docs/open_items.md"])
def test_open_items_in_a_repo_is_refused(repo, name, capsys):
    guards_on(repo)
    assert fire(write(repo, name, "- a topic -> O.I._HANDOFFS/a-topic.md\n")) == 2
    assert "open-items-place" in capsys.readouterr().err


def test_open_items_in_a_repo_only_logs_where_the_project_turns_them_off(repo):
    guards_off(repo)
    assert fire(write(repo, "OPEN_ITEMS.md", "- a topic -> O.I._HANDOFFS/a-topic.md\n")) == 0
    assert "WOULD-BLOCK open-items-place" in log_of(repo)


# ---------- shell commands ----------

@pytest.mark.parametrize("command", [
    "mv handoffs/HANDOFF.md COMPLETED_HANDOFFS/x.md",
    "rm -rf COMPLETED_HANDOFFS",
    "cat handoffs/HANDOFF-new.md > handoffs/HANDOFF.md",
    r"move handoffs\HANDOFF.md completed_handoffs\x.md",
    "python3 swap_handoff.py swap && rm handoffs/HANDOFF.md",
])
def test_a_shell_command_on_the_handoff_files_is_refused(repo, command, capsys):
    guards_on(repo)
    assert fire(shell(repo, command)) == 2
    assert "handoff-shell" in capsys.readouterr().err


@pytest.mark.parametrize("command", [
    "python3 ticket-flow/scripts/swap_handoff.py swap",
    "python3 /x/ticket-flow/scripts/swap_handoff.py ask swap",
    "git status",
    "ls handoffs",
])
def test_the_swap_script_and_other_commands_go_through(repo, command):
    guards_on(repo)
    assert fire(shell(repo, command)) == 0
    assert "handoff-shell" not in log_of(repo)


def test_a_shell_command_only_logs_where_the_project_turns_them_off(repo):
    guards_off(repo)
    assert fire(shell(repo, "rm handoffs/HANDOFF.md")) == 0
    assert "WOULD-BLOCK handoff-shell" in log_of(repo)
