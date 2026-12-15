"""Setup rethink M15 (GOAL L119, REV 10): "quick fix", typed by him, opens the ticket gate for that session.

The ticket gate (work_repos_hooks.gate) stops code in a ticket folder until the creator's yes and an approved plan.
His "quick fix" (the whole message, marked as typed by a person in the transcript) opens it for the rest of that
session, as it already opens the milestone checks (gate_milestones.quick_fix_open), and writes one gates.log line.
Not another session, not a word Claude typed. The shape guards on requirements.md still judge.
Made-up folders: the ticket folder is the `repo` fixture inside a made-up work_repos (tmp_path).
"""
import json

import gate_core
from gate_helpers import write

import work_repos_hooks as hooks
from test_gate_milestones import fire, log_of, prompt_event, transcript_file

WAITING = "# project — requirements\n\n**Status:** WAITING FOR CREATOR (since 2026-12-14)\n\n## What the ticket says\nA list.\n"
TICKET_LINE = "NOTED quick-fix the ticket gate is open for this session (your quick fix)"


def typed(repo, word, human=True, session="s1", prompt_id="p1"):
    """He (or Claude, human=False) sends a message; the transcript marks who sent it."""
    fire(prompt_event(repo, word, prompt_id=prompt_id, session=session))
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


def test_no_gates_file_means_no_quick_fix_and_no_crash(repo):
    settings = waiting_ticket(repo)
    (repo / gate_core.GATES_FILE).unlink()
    assert code_write(repo, settings).startswith("Not written")
