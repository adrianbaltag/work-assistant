"""End to end: the plugin's door (scripts/door.py), started for real, runs the real hook file in its own Python.

The plugin is copied to a made-up cache folder (as on the Mac), a pointer file leads to a made-up Work
Assistant folder with copies of the hook files (HOOK_FILES), and a made-up ticket waits for its creator.
Nothing here touches your real folders or the network.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

import dashboard_inbox

REPO = Path(__file__).resolve().parent.parent.parent
# The app files the hooks need, copied into the made-up Work Assistant folder. A module the hooks import that is
# missing here breaks every test below with "no module" (retro 2026-12-06): the first test guards this list.
HOOK_FILES = ("work_repos_hooks.py", "project_note.py", "notes.py", "dashboard_inbox.py", "second_brain.py",
              "handoff.py")
WAITING = "# DEMO-42 — requirements\n\n**Status:** WAITING FOR CREATOR (since 2026-11-14)\n"

EVENT_NAMES = {"gate": "PreToolUse", "after-edit": "PostToolUse", "prompt": "UserPromptSubmit", "stop": "Stop",
               "session-start": "SessionStart"}



def repo_imports(file):
    """The modules this file imports that are files in the repo folder, as file names."""
    names = re.findall(r"^(?:import|from) +(\w+)", (REPO / file).read_text(encoding="utf-8"), flags=re.M)
    return {f"{name}.py" for name in names if (REPO / f"{name}.py").is_file()}


def test_every_repo_module_the_hooks_import_is_copied():
    """Followed through every copied file: a module imported by project_note.py counts too."""
    needed, todo = set(), ["work_repos_hooks.py"]
    while todo:
        file = todo.pop()
        if file not in needed:
            needed.add(file)
            todo += repo_imports(file)
    assert needed <= set(HOOK_FILES), f"add to HOOK_FILES: {sorted(needed - set(HOOK_FILES))}"

@pytest.fixture
def box(tmp_path):
    """(the door in the copied plugin, environment for it, the made-up ticket folder)."""
    plugin = tmp_path / "cache" / "ticket-flow"
    shutil.copytree(REPO / "ticket-flow", plugin)
    home = tmp_path / "work-assistant"
    home.mkdir()
    for name in HOOK_FILES:
        shutil.copy(REPO / name, home / name)
    ticket = tmp_path / "work_repos" / "DEMO-42"
    ticket.mkdir(parents=True)
    (ticket / "requirements.md").write_text(WAITING, encoding="utf-8")
    (tmp_path / "projects").mkdir()
    (home / "settings.ini").write_text(f"projects_folder={tmp_path / 'projects'}\n"
                                       f"work_repos_folder={tmp_path / 'work_repos'}\n", encoding="utf-8")
    claude = tmp_path / "claude"
    claude.mkdir()
    (claude / "ticket-flow-home.txt").write_text(str(home), encoding="utf-8")
    return plugin / "scripts" / "door.py", {**os.environ, "CLAUDE_CONFIG_DIR": str(claude)}, ticket


def hook(box, word, event):
    """Fire one event at the door. word = the ticket hook it is meant for (the door finds it from the event)."""
    script, env, _ = box
    event = {"hook_event_name": EVENT_NAMES[word], **event}
    return subprocess.run([sys.executable, str(script)], input=json.dumps(event), env=env,
                          capture_output=True, text=True, timeout=30)


def test_the_gate_stops_code_and_lets_a_note_through(box):
    ticket = box[2]
    code = hook(box, "gate", {"session_id": "e2e", "tool_name": "Write", "tool_input": {"file_path": str(ticket / "report.py")}})
    answer = json.loads(code.stdout)["hookSpecificOutput"]      # a "deny" answer, not exit 2: no red "hook error" label
    assert (code.returncode, code.stderr, answer["permissionDecision"]) == (0, "", "deny")
    assert "Not written: report.py" in answer["permissionDecisionReason"]
    assert "ticket-flow:clear-ticket" in answer["permissionDecisionReason"]
    note = hook(box, "gate", {"session_id": "e2e", "tool_name": "Write", "tool_input": {"file_path": str(ticket / "tracking_log.md")}})
    assert (note.returncode, note.stdout, note.stderr) == (0, "", "")


def test_the_requirements_guard_runs_from_a_cache_copy_of_the_plugin(box):
    """M27: the ticket half loads the gates half next to the running door, not from the Work Assistant folder."""
    ticket = box[2]
    (ticket / ".claude").mkdir()
    (ticket / ".claude" / "gates.json").write_text('{"new_guards": "on"}', encoding="utf-8")
    bad = WAITING.replace("(since 2026-11-14)", "(2026-11-14)")
    code = hook(box, "gate", {"session_id": "e2e", "tool_name": "Write",
                              "tool_input": {"file_path": str(ticket / "requirements.md"), "content": bad}})
    answer = json.loads(code.stdout)["hookSpecificOutput"]
    assert (code.returncode, code.stderr, answer["permissionDecision"]) == (0, "", "deny")
    assert "Not written: requirements.md" in answer["permissionDecisionReason"]


def test_every_prompt_gets_its_reminder_through_the_starter(box):
    done = hook(box, "prompt", {"session_id": "e2e", "cwd": str(box[2])})
    assert done.returncode == 0
    assert "ONE step" in json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]


def test_a_dashboard_note_reaches_claude_at_the_next_prompt_and_is_reminded_once(box):
    """The whole round trip with the real files: the app leaves a note, the prompt hook hands it over, Stop reminds."""
    ticket = box[2]
    (ticket / "tracking_log.md").write_text("## Now working on\nM1\n\n## Next up\nM2\n\n## Last update\n", encoding="utf-8")
    dashboard_inbox.add(ticket, "note", "Dana wants the csv by Friday", datetime(2026, 11, 18, 9, 30))

    told = hook(box, "prompt", {"session_id": "e2e", "cwd": str(ticket / "tests")})
    context = json.loads(told.stdout)["hookSpecificOutput"]["additionalContext"]
    assert (told.returncode, told.stderr) == (0, "")
    assert '"Dana wants the csv by Friday"' in context and "Got your dashboard note" in context
    assert dashboard_inbox.read_all(ticket)[0]["seen"]                       # the page now shows "seen by Claude"

    again = hook(box, "prompt", {"session_id": "e2e", "cwd": str(ticket)})
    assert "Dana" not in json.loads(again.stdout)["hookSpecificOutput"]["additionalContext"]

    stop = hook(box, "stop", {"session_id": "e2e", "cwd": str(ticket), "stop_hook_active": False})
    reminder = json.loads(stop.stdout)["hookSpecificOutput"]
    assert stop.returncode == 0 and reminder["hookEventName"] == "Stop"
    assert "Not in tracking_log.md yet" in reminder["additionalContext"]
    assert "Dana wants the csv by Friday" in reminder["additionalContext"]


def test_without_the_pointer_file_the_user_is_told_and_nothing_is_stopped(box):
    script, env, ticket = box
    (Path(env["CLAUDE_CONFIG_DIR"]) / "ticket-flow-home.txt").unlink()
    start = hook(box, "session-start", {"session_id": "e2e", "cwd": str(ticket), "source": "startup"})
    assert start.returncode == 0 and "check_setup.py" in json.loads(start.stdout)["systemMessage"]
    code = hook(box, "gate", {"session_id": "e2e", "tool_name": "Write", "tool_input": {"file_path": str(ticket / "report.py")}})
    assert (code.returncode, code.stdout, code.stderr) == (0, "", "")
