"""The ticket-flow plugin's hooks: hooks/hooks.json, the door (scripts/door.py) and its folder finder (run_hook.py).

The ticket hook code itself stays in work_repos_hooks.py, in the Work Assistant folder. The plugin may be read in
place (the door sits inside that folder) or copied to Claude Code's cache (it does not), so run_hook.py
has to find the folder both ways. Folders are fake (tmp_path); nothing is started for real here.
The door's own rules (off switch, crashes, one answer) are in tests/test_door.py.
"""
import importlib.util
import io
import json
from pathlib import Path

import pytest

import check_setup
import work_repos_hooks as hooks

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "ticket-flow"
WORDS = {"Stop": "stop", "SessionStart": "session-start", "UserPromptSubmit": "prompt",
         "PostToolUse": "after-edit", "PreToolUse": "gate"}


def load_script(name):
    """Import a plugin script from its file (it is not on the import path: Claude Code runs it as a script)."""
    spec = importlib.util.spec_from_file_location(name, PLUGIN / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


starter = load_script("run_hook")
door = load_script("door")


def fake_home(tmp_path):
    """A made-up Work Assistant folder: only the hook file."""
    home = tmp_path / "work-assistant"
    home.mkdir()
    (home / "work_repos_hooks.py").write_text("# the hooks\n", encoding="utf-8")
    return home


def copied_plugin(tmp_path):
    """The plugin as Claude Code copies it to its cache: no Work Assistant folder around it."""
    root = tmp_path / "cache" / "work-assistant" / "ticket-flow" / "0.1.0"
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    return root


def pointer(tmp_path, text):
    claude = tmp_path / "claude"
    claude.mkdir(exist_ok=True)
    (claude / starter.POINTER).write_text(text, encoding="utf-8")
    return claude


# ---------- hooks.json ----------

def hook_entries():
    events = json.loads((PLUGIN / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    return {event: groups for event, groups in events.items()}


EVENTS = {"SessionStart", "UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "SessionEnd",
          "SubagentStart", "SubagentStop"}


def test_every_event_goes_through_the_one_door():
    entries = hook_entries()
    assert set(entries) == EVENTS
    for event in EVENTS:
        (group,) = entries[event]                                                 # one line per event
        (hook,) = group["hooks"]
        assert hook["type"] == "command" and hook["command"] == "python"         # no shell: a real program + args
        assert hook["args"] == ["${CLAUDE_PLUGIN_ROOT}/scripts/door.py"]        # the door reads the event's name


def test_every_word_the_door_passes_is_one_the_hook_file_knows(tmp_path, capsys):
    ini = tmp_path / "settings.ini"
    ini.write_text("projects_folder=\nwork_repos_folder=\n", encoding="utf-8")
    for word in {*door.WORDS.values(), "gate", "after-edit"}:
        hooks.main([word], io.StringIO("{}"), ini)
        assert "needs one word" not in capsys.readouterr().err


def test_the_gate_runs_before_every_tool_that_writes_a_file():
    """Bash since 7b: the brain guard refuses a shell command that names the brain folder. Agent|Task since M16
    (both names: the tool's name differs by version): a reviewer's text rides on the event after it.
    Since 18a no third repair round refuses a reviewer start."""
    (group,) = hook_entries()["PreToolUse"]
    assert set(group["matcher"].split("|")) == {"Write", "Edit", "MultiEdit", "NotebookEdit", "SubagentHandback",
                                                "Bash", "Agent", "Task"}
    (after,) = hook_entries()["PostToolUse"]
    assert {"Write", "Edit", "MultiEdit", "Skill", "SubagentHandback", "Agent", "Task"} <= set(after["matcher"].split("|"))


def test_the_reviewer_events_are_only_for_the_code_reviewer():
    """SubagentStop also goes to the door for the two summary helpers (M24c: brain_save.py story checks they ran)."""
    (group,) = hook_entries()["SubagentStart"]
    assert set(group["matcher"].split("|")) == {"code-reviewer", "ticket-flow:code-reviewer"}
    (group,) = hook_entries()["SubagentStop"]
    assert set(group["matcher"].split("|")) == {"code-reviewer", "ticket-flow:code-reviewer", "summary-checker",
                                                "ticket-flow:summary-checker", "summary-reader",
                                                "ticket-flow:summary-reader"}


@pytest.mark.parametrize("event", ["Stop", "PreToolUse", "PostToolUse"])
def test_events_that_can_run_the_tests_wait_longer_than_the_test_limit(event):
    """The gates run the test command for up to 300 s (at Stop, and for a ticked milestone around an edit)."""
    (group,) = hook_entries()[event]
    assert group["hooks"][0]["timeout"] > 300


def test_the_readme_does_not_promise_a_hook_when_the_session_closes():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    (row,) = [line for line in readme.splitlines() if line.startswith("| You close the session |")]
    assert "A hook" not in row


def test_the_install_test_leftovers_are_gone():
    assert not (PLUGIN / "skills" / "hello").exists()
    assert not (PLUGIN / "scripts" / "hello_hook.py").exists()


# ---------- the starter: find the Work Assistant folder ----------

def test_read_in_place_the_folder_is_the_one_around_the_plugin(tmp_path):
    assert starter.find_home(PLUGIN, tmp_path / "no-claude-folder") == REPO


def test_copied_to_the_cache_the_folder_comes_from_the_pointer_file(tmp_path):
    home = fake_home(tmp_path)
    claude = pointer(tmp_path, f"{home}\n")
    assert starter.find_home(copied_plugin(tmp_path), claude) == home


@pytest.mark.parametrize("text", ["", "\n", "{nowhere}", "{no_hooks}"])
def test_no_pointer_or_one_that_leads_nowhere_means_not_found(tmp_path, text):
    (tmp_path / "empty").mkdir()
    text = text.format(nowhere=tmp_path / "gone", no_hooks=tmp_path / "empty")
    assert starter.find_home(copied_plugin(tmp_path), pointer(tmp_path, text)) is None
    assert starter.find_home(copied_plugin(tmp_path), tmp_path / "no-claude-folder") is None


def test_the_starter_and_check_setup_agree_on_the_pointer_file(tmp_path):
    """check_setup.py writes it, the starter reads it: same folder rule, same file name."""
    assert starter.POINTER == check_setup.POINTER
    for env in ({}, {"CLAUDE_CONFIG_DIR": str(tmp_path / "other")}, {"CLAUDE_CONFIG_DIR": "  "}):
        assert starter.claude_folder(env) == check_setup.claude_folder(env)
    assert starter.claude_folder({"CLAUDE_CONFIG_DIR": str(tmp_path / "other")}) == tmp_path / "other"
    assert starter.claude_folder({}) == Path.home() / ".claude"


# ---------- the door's ticket half: folder not found ----------

def test_folder_not_found_says_so_once_at_session_start_and_never_stops_claude(tmp_path, capsys):
    nowhere = tmp_path / "no-claude-folder"
    assert door.ticket_half({"hook_event_name": "SessionStart"}, copied_plugin(tmp_path), nowhere) == 0
    said = json.loads(capsys.readouterr().out)["systemMessage"]
    assert "ticket-flow cannot find the Work Assistant folder" in said and "check_setup.py" in said
    for event in ({"hook_event_name": "Stop"}, {"hook_event_name": "UserPromptSubmit"},
                  {"hook_event_name": "PreToolUse", "tool_name": "Write"},
                  {"hook_event_name": "PostToolUse", "tool_name": "Edit"}):
        assert door.ticket_half(event, copied_plugin(tmp_path), nowhere) == 0
        out = capsys.readouterr()
        assert (out.out, out.err) == ("", "")                                     # quiet, and the write goes ahead


def test_folder_not_found_says_only_the_ticket_hooks_are_off():
    """Final review 11: the gates and helpers halves still run without the Work Assistant folder."""
    assert "the ticket-flow hooks do nothing" not in starter.NOT_FOUND
    assert "project checks" in starter.NOT_FOUND and "still run" in starter.NOT_FOUND


def test_the_door_hands_the_event_to_the_hook_file_it_found(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(hooks, "main", lambda argv, event=None: seen.append((argv, event)) or 0)
    event = {"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "s1"}

    assert door.ticket_half(event, PLUGIN, tmp_path / "no-claude-folder") == 0
    assert seen == [(["gate"], event)]
# ---------- the door hands the event over ----------

class NoReading:
    """A stdin that fails the test if anyone reads it: the door has read Claude Code's JSON already."""
    def read(self):
        raise AssertionError("main read stdin, but the door gave it the event")

    buffer = property(lambda self: self)


def test_main_takes_the_event_the_door_gives_it(tmp_path, capsys):
    ini = tmp_path / "settings.ini"
    ini.write_text("projects_folder=\nwork_repos_folder=\n", encoding="utf-8")
    event = {"hook_event_name": "Stop", "session_id": "s1", "cwd": str(tmp_path)}

    assert hooks.main(["stop"], NoReading(), ini, event=event) == 0
