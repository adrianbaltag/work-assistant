"""Setup rethink M15 (GOAL L119, REV 10): "quick fix", typed by him, opens the ticket gate for that session.

The ticket gate (work_repos_hooks.gate) stops code in a ticket folder until the creator's yes and an approved plan.
His "quick fix" (the whole message, marked as typed by a person in the transcript) opens it for the rest of that
session, as it already opens the milestone checks (gate_milestones.quick_fix_open), and writes one gates.log line.
Not another session, not a word Claude typed. The shape guards on requirements.md still judge.
Made-up folders: the ticket folder is the `repo` fixture inside a made-up work_repos (tmp_path).
Fix round 1, ruling d1 (GOAL L119): no `gates.json` needed; the word is saved by session where the ticket gate
looks; with no `gates.json` the line goes to the no-project gates.log in Claude's state folder. A locked state
file keeps the gate shut (it never crashes the hook, which would let the write through).
"""
import json
import os
from pathlib import Path

import pytest

import gate_core
from gate_helpers import write

import work_repos_hooks as hooks
from test_gate_milestones import fire, log_of, prompt_event, transcript_file

WAITING = "# project — requirements\n\n**Status:** WAITING FOR CREATOR (since 2026-12-14)\n\n## What the ticket says\nA list.\n"
TICKET_LINE = "NOTED quick-fix the ticket gate is open for this session (your quick fix)"


def typed(repo, word, human=True, session="s1", prompt_id="p1", cwd=None):
    """He (or Claude, human=False) sends a message; the transcript marks who sent it. Both halves see the
    prompt, as door.py hands it to both. cwd = the folder the session runs in (default: the ticket folder)."""
    event = prompt_event(repo, word, prompt_id=prompt_id, session=session)
    event["cwd"] = str(cwd or repo)
    fire(event)
    hooks.prompt(event)
    row = {"type": "user", "promptId": prompt_id, **({"origin": {"kind": "human"}} if human else {})}
    with transcript_file(repo).open("a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")


def waiting_ticket(repo):
    write(repo, "requirements.md", WAITING)
    return {"work_repos_folder": str(repo.parent)}


def code_write(repo, settings, session="s1", name="app.py"):
    """The ticket gate's answer to a Write of a code file: "" = go ahead, else the refusal."""
    event = {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(repo), "tool_name": "Write",
             "transcript_path": str(transcript_file(repo)),
             "tool_input": {"file_path": str(repo / name), "content": "VALUE = 2\n"}}
    return hooks.gate(event, settings)


def test_without_a_quick_fix_the_ticket_gate_stops_code(repo):
    assert code_write(repo, waiting_ticket(repo)).startswith("Not written: app.py.")


def test_his_quick_fix_opens_the_ticket_gate_for_this_session_with_one_log_line(repo):
    settings = waiting_ticket(repo)
    typed(repo, "quick fix")
    assert code_write(repo, settings) == ""
    assert code_write(repo, settings, name="other.py") == ""          # the rest of the session
    assert log_of(repo).count(TICKET_LINE) == 1


def test_a_quick_fix_from_another_session_keeps_the_ticket_gate_shut(repo):
    settings = waiting_ticket(repo)
    typed(repo, "quick fix", session="s1")
    assert code_write(repo, settings, session="s2").startswith("Not written")
    assert TICKET_LINE not in log_of(repo)


def test_a_quick_fix_claude_typed_keeps_the_ticket_gate_shut(repo):
    settings = waiting_ticket(repo)
    typed(repo, "quick fix", human=False)
    assert code_write(repo, settings).startswith("Not written")
    assert TICKET_LINE not in log_of(repo)


def test_quick_fix_must_be_the_whole_message(repo):
    settings = waiting_ticket(repo)
    typed(repo, "do a quick fix please")
    assert code_write(repo, settings).startswith("Not written")


def test_one_quick_fix_opens_both_gates(repo):
    """The ticket gate lets the write through and the milestone check tags it, in the same session."""
    settings = waiting_ticket(repo)
    typed(repo, "quick fix")
    assert code_write(repo, settings) == ""
    fire({"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Edit",
          "transcript_path": str(transcript_file(repo)),
          "tool_input": {"file_path": str(repo / "app.py"), "old_string": "1", "new_string": "2"}})
    log = log_of(repo)
    assert TICKET_LINE in log and "NOTED quick-fix app.py: edit under quick fix" in log


def test_a_quick_fix_does_not_skip_the_requirements_guard(repo):
    """The shape guard on requirements.md (M27) is not the ticket gate: a bad Status line is still refused."""
    settings = waiting_ticket(repo)
    gates_file = repo / gate_core.GATES_FILE
    gates_file.write_text(json.dumps({**json.loads(gates_file.read_text()), "new_guards": "on"}), encoding="utf-8")
    typed(repo, "quick fix")
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Write",
             "transcript_path": str(transcript_file(repo)),
             "tool_input": {"file_path": str(repo / "requirements.md"),
                            "content": WAITING.replace("(since 2026-12-14)", "since monday")}}
    assert hooks.gate(event, settings).startswith("Not written: requirements.md.")


def no_project_log():
    """The gates.log for a folder with no gates.json: in Claude's own state folder (the stand-in)."""
    file = gate_core.project_log(gate_core.stand_in())
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def test_with_no_gates_file_his_quick_fix_still_opens_the_ticket_gate_and_is_logged(repo):
    """Ruling d1 (GOAL L119): a normal ticket folder has no gates.json (ticket_start.py makes none)."""
    settings = waiting_ticket(repo)
    (repo / gate_core.GATES_FILE).unlink()
    assert code_write(repo, settings).startswith("Not written")       # no quick fix yet: shut, no crash
    typed(repo, "quick fix")
    assert code_write(repo, settings) == ""
    assert code_write(repo, settings, name="other.py") == ""
    assert no_project_log().count(f"{TICKET_LINE} in {repo.resolve().as_posix()}") == 1


def test_with_no_gates_file_claude_typing_quick_fix_keeps_the_gate_shut(repo):
    settings = waiting_ticket(repo)
    (repo / gate_core.GATES_FILE).unlink()
    typed(repo, "quick fix", human=False)
    assert code_write(repo, settings).startswith("Not written")
    assert code_write(repo, settings, session="s2").startswith("Not written")
    assert TICKET_LINE not in no_project_log()


def test_quick_fix_typed_in_a_session_started_above_the_ticket_folder_opens_it(repo):
    """The session runs in work_repos (its own gates.json), the write is in the ticket folder (another one)."""
    settings = waiting_ticket(repo)
    write(repo.parent, ".claude/gates.json", (repo / gate_core.GATES_FILE).read_text(encoding="utf-8"))
    typed(repo, "quick fix", cwd=repo.parent)
    assert code_write(repo, settings) == ""
    assert log_of(repo).count(TICKET_LINE) == 1


def test_a_locked_state_file_keeps_the_ticket_gate_shut(repo, monkeypatch):
    """Windows: a state file open elsewhere makes os.replace raise. The gate must refuse, not crash (a crash lets
    the write through)."""
    settings = waiting_ticket(repo)
    typed(repo, "quick fix")

    def locked(*args, **kwargs):
        raise PermissionError("The process cannot access the file because it is being used by another process")

    monkeypatch.setattr(os, "replace", locked)
    assert code_write(repo, settings).startswith("Not written: app.py.")


@pytest.mark.parametrize("step", ["write_text", "mkdir"])
def test_a_locked_quick_fix_file_at_the_prompt_does_not_stop_the_prompt(repo, monkeypatch, caplog, step):
    """Saving his word can fail (a locked file, a folder that can't be made): the prompt hook says nothing of it,
    logs why, and the gate stays shut. Only the quick-fix save is locked, and only while he types: the fixtures'
    own settings (CLAUDE_CONFIG_DIR) stay, so the gate looks where the word would have been saved."""
    settings = waiting_ticket(repo)
    quick_fix = hooks.quick_fix_file("s1", os.environ)
    real = getattr(Path, step)

    def locked(self, *args, **kwargs):
        if self in (quick_fix, quick_fix.parent):
            raise PermissionError("The process cannot access the file because it is being used by another process")
        return real(self, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(Path, step, locked)
        typed(repo, "quick fix")
    assert "Quick fix not saved" in caplog.text
    assert not quick_fix.is_file()
    assert code_write(repo, settings).startswith("Not written")
