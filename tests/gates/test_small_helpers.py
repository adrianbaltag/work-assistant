"""The small helpers' hooks (M26): the door's third half, ticket-flow/scripts/small_helpers.py.

It runs in every folder: the /doctor reminder at session start, each skill run logged, the skill label check after a
SKILL.md edit, and the skill_runs gate at Stop. The gate is a new guard: it refuses unless the session's
project says "new_guards": "off" (31), there it logs WOULD-BLOCK. The other two halves are fakes here.
"""
import importlib.util
import io
import json
from pathlib import Path

import pytest

from gate_helpers import write

REPO = Path(__file__).resolve().parents[2]
PLUGIN = REPO / "ticket-flow"


def load_door():
    spec = importlib.util.spec_from_file_location("door_for_helpers", PLUGIN / "scripts" / "door.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


door = load_door()


def quiet_ticket(*_args):
    return 0


def quiet_gates(*_args):
    return []


@pytest.fixture
def claude(tmp_path):
    folder = tmp_path / "claude"
    folder.mkdir()
    return folder


def knock(claude, event, helpers=None):
    out, err = io.StringIO(), io.StringIO()
    code = door.main([], stdin=io.StringIO(json.dumps(event)), env={"CLAUDE_CONFIG_DIR": str(claude)},
                     halves=(quiet_ticket, quiet_gates, helpers or door.helpers_half), out=out, err=err)
    return code, out.getvalue(), err.getvalue()


def answer(out):
    return json.loads(out) if out else {}


def runs_log(claude):
    path = claude / "state" / "skill-runs.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.is_file() else []


def start(cwd):
    return {"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(cwd), "source": "startup"}


def skill_ran(cwd, skill="ticket-flow:retro", session="s1"):
    return {"hook_event_name": "PostToolUse", "tool_name": "Skill", "session_id": session, "cwd": str(cwd),
            "tool_input": {"skill": skill}, "tool_response": {}}


def stop(cwd, active=False):
    return {"hook_event_name": "Stop", "session_id": "s1", "cwd": str(cwd), "stop_hook_active": active}


def switch_on(repo):
    config = json.loads((repo / ".claude" / "gates.json").read_text(encoding="utf-8"))
    write(repo, ".claude/gates.json", json.dumps({**config, "new_guards": "on"}))


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


# ---------- the /doctor reminder ----------

def test_session_start_shows_the_doctor_line_once_a_day(tmp_path, claude):
    code, out, _ = knock(claude, start(tmp_path))
    assert code == 0 and answer(out)["systemMessage"].startswith("Setup checkup is due: run /doctor")
    assert "doctor_due.py" in answer(out)["hookSpecificOutput"]["additionalContext"]     # Claude gets the done step
    _, again, _ = knock(claude, start(tmp_path))
    assert "systemMessage" not in answer(again)


# ---------- each skill run logged ----------

def test_the_skill_tool_logs_a_run(tmp_path, claude):
    knock(claude, skill_ran(tmp_path))
    assert [(line["skill"], line["session"], line["kind"]) for line in runs_log(claude)] == [
        ("ticket-flow:retro", "s1", "log")]


def test_a_typed_skill_logs_a_run_and_a_built_in_command_does_not(tmp_path, claude):
    for prompt in ("/ticket-flow:retro please", "/clear"):
        knock(claude, {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(tmp_path),
                       "prompt": prompt})
    assert [line["skill"] for line in runs_log(claude)] == ["ticket-flow:retro"]


# ---------- the skill_runs gate at Stop ----------

def test_the_gate_blocks_a_stop_with_the_switch_on(repo, claude):
    switch_on(repo)
    knock(claude, skill_ran(repo))
    code, _, err = knock(claude, stop(repo))
    assert code == door.REFUSED
    assert "Skill ticket-flow:retro ran" in err and "skill_runs.py" in err


def test_the_gate_blocks_twice_then_lets_go_even_while_stop_hook_active(repo, claude):
    switch_on(repo)
    knock(claude, skill_ran(repo))
    assert knock(claude, stop(repo))[0] == door.REFUSED
    assert knock(claude, stop(repo, active=True))[0] == door.REFUSED
    assert knock(claude, stop(repo, active=True))[0] == 0


def test_the_gate_with_the_switch_off_only_logs_would_block(repo, claude):
    guards_off(repo)
    knock(claude, skill_ran(repo))
    code, _, err = knock(claude, stop(repo))
    assert (code, err) == (0, "")
    log = (repo / ".claude" / "state" / "gates.log").read_text(encoding="utf-8")
    assert "WOULD-BLOCK skill-runs" in log
    assert [line["kind"] for line in runs_log(claude)] == ["log"]          # no block was counted


def test_the_gate_outside_any_project_blocks_a_stop_too(tmp_path, claude):
    """Milestone 31, ruling d1: was "does nothing". With no project Claude's folder stands in, guards on."""
    knock(claude, skill_ran(tmp_path))
    code, _, err = knock(claude, stop(tmp_path))
    assert code == door.REFUSED
    assert "Skill ticket-flow:retro ran" in err


def test_a_recorded_clean_lets_the_stop_through(repo, claude):
    switch_on(repo)
    knock(claude, skill_ran(repo))
    import skill_runs
    skill_runs.clean(claude, "ticket-flow:retro")
    assert knock(claude, stop(repo))[0] == 0


def test_an_open_every_time_note_is_named_at_session_start(tmp_path, claude):
    knock(claude, start(tmp_path))                                          # today's doctor line is used up
    knock(claude, skill_ran(tmp_path))
    import skill_runs
    skill_runs.note(claude, "ticket-flow:retro", "the table had no stamp")
    skill_runs.answer(claude, "ticket-flow:retro", "every-time")
    _, out, _ = knock(claude, start(tmp_path))
    assert "Skill fixes still open: ticket-flow:retro" in answer(out)["hookSpecificOutput"]["additionalContext"]


# ---------- the skill label check after a SKILL.md edit ----------

def edited(path, tool="Write"):
    return {"hook_event_name": "PostToolUse", "tool_name": tool, "session_id": "s1", "cwd": str(path.parent),
            "tool_input": {"file_path": str(path)}, "tool_response": {}}


def test_a_skill_edit_hands_the_label_check(tmp_path, claude):
    bad = write(tmp_path, "skills/fruit-sorter/SKILL.md", "---\nname: fruit-sorter\ndescription:\n---\nSteps.\n")
    _, out, _ = knock(claude, edited(bad, "Edit"))
    text = answer(out)["hookSpecificOutput"]["additionalContext"]
    assert "PROBLEM fruit-sorter" in text and "empty" in text


def test_a_good_skill_edit_says_ok(tmp_path, claude):
    good = write(tmp_path, "skills/fruit-sorter/SKILL.md",
                 "---\nname: fruit-sorter\ndescription: Sorts made-up fruit. Use when asked to sort.\n---\nSteps.\n")
    _, out, _ = knock(claude, edited(good))
    assert "OK fruit-sorter" in answer(out)["hookSpecificOutput"]["additionalContext"]


def test_any_other_file_edit_gets_no_label_check(tmp_path, claude):
    other = write(tmp_path, "notes.md", "plain\n")
    assert knock(claude, edited(other))[1] == ""


# ---------- a crash refuses nothing ----------

def test_a_crash_in_the_helpers_half_refuses_nothing(repo, claude):
    def broken(*_args):
        raise RuntimeError("made-up crash")
    assert knock(claude, stop(repo), helpers=broken)[:3] == (0, "", "")


def test_the_doctor_done_step_hands_python_and_a_quoted_path(tmp_path, claude):
    """Final review 7: `python`, not `python3` (the Windows Store stub), and the path in quotes."""
    _, out, _ = knock(claude, start(tmp_path))
    context = answer(out)["hookSpecificOutput"]["additionalContext"]
    assert 'run: python "' in context and 'doctor_due.py" done' in context
    assert "python3" not in context
