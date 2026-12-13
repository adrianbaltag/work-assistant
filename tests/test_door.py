"""The one door (ticket-flow/scripts/door.py): one Python start per hook event runs both halves.

The ticket half is work_repos_hooks.py, the gates half is ticket-flow/scripts/gates/. Most tests here pass fake
halves in, so they check only the door: the off switch, a crash in one half, and how two answers become one.
"""
import importlib.util
import io
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "ticket-flow"


def load_door():
    """Import door.py from its file (Claude Code runs it as a script, it is not on the import path)."""
    spec = importlib.util.spec_from_file_location("door", PLUGIN / "scripts" / "door.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


door = load_door()


class Half:
    """A fake half: prints what it is given, returns its answer, or raises."""
    def __init__(self, prints="", answer=None, error=None):
        self.prints, self.answer, self.error, self.events = prints, answer, error, []

    def __call__(self, *args):
        self.events.append(args[0] if args else None)       # the commit check gets no event
        if self.error:
            raise self.error
        if self.prints:
            sys.stdout.write(self.prints)
        return self.answer


def context(event_name, text):
    return json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": text}})


def deny(text):
    return json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                              "permissionDecisionReason": text}})


@pytest.fixture(autouse=True)
def gates_kept_in_tmp(tmp_path, monkeypatch):
    """The same care as tests/gates/conftest.py: the real gates half never writes the real shared logs, and its
    log set-up (setup_logging replaces the root logger's handlers) is undone after each test."""
    door.gates_on_path()
    import gate_core
    import gates
    monkeypatch.setattr(gate_core, "ERROR_LOG", tmp_path / "errors.log")
    monkeypatch.setattr(gate_core, "SKILL_FOLDER", tmp_path / "skills")
    monkeypatch.setattr(gates, "ERROR_LOG", tmp_path / "crashes.log")
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    for handler in root.handlers:
        if handler not in handlers:
            handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.fixture
def claude(tmp_path):
    folder = tmp_path / "claude"
    folder.mkdir()
    return folder


def knock(claude, event, ticket=None, gates=None, argv=(), commit=None):
    """Run the door once with fake halves. Returns (exit code, stdout, stderr) as Claude Code would see them."""
    out, err = io.StringIO(), io.StringIO()
    code = door.main(list(argv), stdin=io.StringIO(json.dumps(event)), env={"CLAUDE_CONFIG_DIR": str(claude)},
                     halves=(ticket or Half(answer=0), gates or Half(answer=[])), commit=commit,
                     out=out, err=err)
    return code, out.getvalue(), err.getvalue()


def crash_log(claude):
    file = claude / "state" / door.CRASH_LOG_NAME
    return file.read_text(encoding="utf-8") if file.is_file() else ""


EDIT = {"hook_event_name": "PreToolUse", "tool_name": "Write", "session_id": "s1",
        "tool_input": {"file_path": "/x/report.py"}}


# ---------- the off switch ----------

def test_the_off_file_stops_both_halves(claude):
    (claude / door.OFF_NAME).touch()
    ticket, gates = Half(prints=deny("no"), answer=0), Half(answer=[("rule", "detail")])

    assert knock(claude, EDIT, ticket, gates) == (0, "", "")
    assert ticket.events == [] and gates.events == []


def test_the_off_file_stops_the_commit_check_too(claude):
    (claude / door.OFF_NAME).touch()
    commit = Half(answer=[("commit-check", "no review")])

    assert knock(claude, {}, argv=["pre-commit"], commit=commit) == (0, "", "")
    assert commit.events == []


def test_the_off_file_follows_claude_config_dir(tmp_path):
    assert door.off_file({"CLAUDE_CONFIG_DIR": str(tmp_path)}) == tmp_path / "ticket-flow-OFF"


# ---------- two answers become one ----------

def test_one_half_with_something_to_say_passes_through(claude):
    event = {"hook_event_name": "SessionStart"}
    code, out, err = knock(claude, event, ticket=Half(prints=context("SessionStart", "card synced"), answer=0))

    assert (code, err) == (0, "")
    assert json.loads(out)["hookSpecificOutput"] == {"hookEventName": "SessionStart",
                                                     "additionalContext": "card synced"}


def test_texts_for_claude_from_both_halves_are_joined(claude):
    event = {"hook_event_name": "SessionStart"}
    code, out, _ = knock(claude, event, ticket=Half(prints=context("SessionStart", "card synced"), answer=0),
                         gates=Half(prints=context("SessionStart", "Project checks are in watch-only mode."),
                                    answer=[]))

    said = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert code == 0
    assert said.index("card synced") < said.index("Project checks are in watch-only mode.")


def test_a_message_for_the_person_is_kept(claude):
    ticket = Half(prints=json.dumps({"systemMessage": "Run check_setup.py"}), answer=0)

    code, out, _ = knock(claude, {"hook_event_name": "SessionStart"}, ticket)

    assert (code, json.loads(out)["systemMessage"]) == (0, "Run check_setup.py")


def test_nothing_to_say_prints_nothing(claude):
    assert knock(claude, EDIT) == (0, "", "")


def test_a_gates_refusal_before_an_edit_is_a_deny_answer_not_exit_2(claude):
    code, out, err = knock(claude, EDIT, gates=Half(answer=[("test-first", "report.py")]))

    answer = json.loads(out)["hookSpecificOutput"]
    assert (code, err, answer["permissionDecision"]) == (0, "", "deny")
    assert "test-first: report.py" in answer["permissionDecisionReason"]


def test_two_refusals_become_one_deny_with_both_reasons(claude):
    code, out, _ = knock(claude, EDIT, ticket=Half(prints=deny("Not written: report.py"), answer=0),
                         gates=Half(answer=[("test-first", "report.py")]))

    answer = json.loads(out)["hookSpecificOutput"]
    assert (code, answer["permissionDecision"]) == (0, "deny")
    assert "Not written: report.py" in answer["permissionDecisionReason"]
    assert "test-first: report.py" in answer["permissionDecisionReason"]


def test_a_gates_refusal_at_stop_is_exit_2_and_keeps_the_tickets_reminder(claude):
    """Claude Code reads no JSON after exit 2, so the ticket's reminder goes on stderr with the refusal."""
    event = {"hook_event_name": "Stop", "session_id": "s1"}
    code, out, err = knock(claude, event, ticket=Half(prints=context("Stop", "Write the Blocker"), answer=0),
                           gates=Half(answer=[("unfinished-session", "no note")]))

    assert (code, out) == (2, "")
    assert "unfinished-session: no note" in err and "Write the Blocker" in err


def test_a_ticket_problem_with_nothing_else_to_say_stays_exit_1(claude):
    """Exit 1 = Claude Code shows the line and never blocks, as before the door."""
    assert knock(claude, EDIT, ticket=Half(answer=1))[0] == 1


def test_a_ticket_problem_does_not_hide_the_other_halfs_answer(claude):
    code, out, _ = knock(claude, EDIT, ticket=Half(answer=1), gates=Half(answer=[("test-first", "report.py")]))

    assert code == 0 and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_a_half_that_prints_something_odd_is_logged_and_left_out(claude):
    code, out, _ = knock(claude, {"hook_event_name": "SessionStart"}, ticket=Half(prints="not json", answer=0),
                         gates=Half(prints=context("SessionStart", "brief"), answer=[]))

    assert (code, json.loads(out)["hookSpecificOutput"]["additionalContext"]) == (0, "brief")
    assert "not json" in crash_log(claude)


# ---------- a crash refuses nothing ----------

def test_a_crash_in_the_ticket_half_still_runs_the_gates_half(claude):
    gates = Half(answer=[("test-first", "report.py")])
    code, out, _ = knock(claude, EDIT, ticket=Half(error=RuntimeError("ticket bug")), gates=gates)

    assert gates.events == [EDIT]
    assert code == 0 and json.loads(out)["hookSpecificOutput"]["permissionDecision"] == "deny"
    assert "ticket bug" in crash_log(claude)


def test_a_crash_in_the_gates_half_still_gives_the_tickets_answer(claude):
    code, out, _ = knock(claude, EDIT, ticket=Half(prints=deny("Not written: report.py"), answer=0),
                         gates=Half(error=RuntimeError("gates bug")))

    assert code == 0 and "Not written" in json.loads(out)["hookSpecificOutput"]["permissionDecisionReason"]
    assert "gates bug" in crash_log(claude)


def test_a_half_that_prints_then_crashes_refuses_nothing(claude):
    """A deny printed just before a crash must not count: a bug never blocks a session."""
    class PrintsThenCrashes(Half):
        def __call__(self, *args):
            sys.stdout.write(deny("half-way"))
            raise RuntimeError("crash after printing")

    assert knock(claude, EDIT, ticket=PrintsThenCrashes())[:2] == (0, "")


def test_both_halves_crashing_refuses_nothing(claude):
    assert knock(claude, EDIT, Half(error=RuntimeError("a")), Half(error=SystemExit(3))) == (0, "", "")


def test_bad_json_from_claude_code_does_nothing_and_is_logged(claude):
    ticket, gates = Half(answer=0), Half(answer=[])
    out, err = io.StringIO(), io.StringIO()

    code = door.main([], stdin=io.StringIO("{not json"), env={"CLAUDE_CONFIG_DIR": str(claude)},
                     halves=(ticket, gates), out=out, err=err)

    assert (code, out.getvalue(), err.getvalue()) == (0, "", "")
    assert ticket.events == [] and gates.events == []
    assert crash_log(claude) != ""


def test_a_crash_log_that_cannot_be_written_still_refuses_nothing(tmp_path):
    blocked = tmp_path / "a-file"
    blocked.touch()                                   # the claude folder is a file: no state folder can be made
    out, err = io.StringIO(), io.StringIO()

    code = door.main([], stdin=io.StringIO(json.dumps(EDIT)), env={"CLAUDE_CONFIG_DIR": str(blocked)},
                     halves=(Half(error=RuntimeError("a")), Half(answer=[])), out=out, err=err)

    assert (code, out.getvalue(), err.getvalue()) == (0, "", "")


# ---------- the commit check (Git's pre-commit) ----------

def test_pre_commit_runs_only_the_commit_check(claude):
    ticket, gates, commit = Half(answer=0), Half(answer=[]), Half(answer=[])

    assert knock(claude, {}, ticket, gates, argv=["pre-commit"], commit=commit) == (0, "", "")
    assert len(commit.events) == 1 and ticket.events == [] and gates.events == []


def test_a_refused_commit_is_exit_2_with_the_reason(claude):
    code, out, err = knock(claude, {}, argv=["pre-commit"], commit=Half(answer=[("commit-check", "no review")]))

    assert (code, out) == (2, "")
    assert "commit-check: no review" in err


def test_a_crash_in_the_commit_check_lets_the_commit_through(claude):
    assert knock(claude, {}, argv=["pre-commit"], commit=Half(error=RuntimeError("bug")))[0] == 0


# ---------- which ticket hook an event is ----------

@pytest.mark.parametrize("name, tool, word", [
    ("SessionStart", None, "session-start"),
    ("UserPromptSubmit", None, "prompt"),
    ("Stop", None, "stop"),
    ("PreToolUse", "Write", "gate"),
    ("PreToolUse", "Edit", "gate"),
    ("PreToolUse", "MultiEdit", "gate"),
    ("PreToolUse", "NotebookEdit", "gate"),
    ("PostToolUse", "Write", "after-edit"),
    ("PostToolUse", "Edit", "after-edit"),
    ("PostToolUse", "MultiEdit", "after-edit"),
    ("PostToolUse", "NotebookEdit", None),
    ("PostToolUse", "Skill", None),
    ("PreToolUse", "SubagentHandback", None),
    ("SessionEnd", None, None),
    ("SubagentStart", None, None),
    ("SubagentStop", None, None),
])
def test_each_event_goes_to_the_ticket_hook_it_had_before(name, tool, word):
    assert door.ticket_word({"hook_event_name": name, "tool_name": tool}) == word


def test_an_event_the_ticket_half_does_not_know_still_reaches_the_gates_half(claude):
    event = {"hook_event_name": "SessionEnd", "session_id": "s1"}
    ticket, gates = Half(answer=0), Half(answer=[])

    knock(claude, event, ticket, gates)

    assert gates.events == [event]


# ---------- one Python start per event ----------

def test_the_real_halves_start_no_second_python(tmp_path, monkeypatch, claude):
    """Before the door an edit started Python 3 times. Now: this one, and any other program (git, ruff) only."""
    started = []
    real_popen = subprocess.Popen

    def watch(command, *args, **kwargs):
        started.append(command)
        return real_popen(command, *args, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", watch)
    project = tmp_path / "project"
    (project / ".claude").mkdir(parents=True)
    (project / ".claude" / "gates.json").write_text('{"mode": "watch"}', encoding="utf-8")
    event = {"hook_event_name": "PostToolUse", "tool_name": "Write", "session_id": "s1", "cwd": str(project),
             "tool_input": {"file_path": str(project / "app.py")}}
    out, err = io.StringIO(), io.StringIO()

    code = door.main([], stdin=io.StringIO(json.dumps(event)), env={"CLAUDE_CONFIG_DIR": str(claude)},
                     out=out, err=err)

    assert code == 0
    pythons = [command for command in started if "python" in Path(str(command[0])).name.lower()]
    assert pythons == []


def test_the_real_halves_never_reach_the_real_shared_logs(tmp_path):
    """The real gates half in these tests writes its shared logs under tmp_path, never in ~/.claude/state."""
    door.gates_on_path()
    import gate_core
    import gates

    for log in (gate_core.ERROR_LOG, gate_core.SKILL_FOLDER, gates.ERROR_LOG):
        assert tmp_path in log.parents


def test_the_real_halves_test_left_the_root_logger_as_it_was():
    """Runs after the real-halves test: its gates log set-up must not stay for the rest of the run."""
    files = [handler.baseFilename for handler in logging.getLogger().handlers if hasattr(handler, "baseFilename")]
    assert not [name for name in files if name.endswith("gates.log")]


def test_no_venv_call_is_left_in_the_starters():
    for name in ("door.py", "run_hook.py"):
        assert ".venv" not in (PLUGIN / "scripts" / name).read_text(encoding="utf-8")


# ---------- as a real process ----------

def test_as_a_real_process_nothing_to_say_is_exit_0_and_silent(tmp_path, claude):
    event = {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(tmp_path), "prompt": "hi"}
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(claude), "HOME": str(tmp_path), "USERPROFILE": str(tmp_path)}

    done = subprocess.run([sys.executable, str(PLUGIN / "scripts" / "door.py")], input=json.dumps(event),
                          capture_output=True, text=True, env=env, timeout=60)

    assert done.returncode == 0 and done.stderr == ""
    assert done.stdout == "" or "hookSpecificOutput" in json.loads(done.stdout)


def test_as_a_real_process_the_off_file_means_no_output(tmp_path, claude):
    (claude / door.OFF_NAME).touch()
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(claude), "HOME": str(tmp_path), "USERPROFILE": str(tmp_path)}

    done = subprocess.run([sys.executable, str(PLUGIN / "scripts" / "door.py")], input=json.dumps(EDIT),
                          capture_output=True, text=True, env=env, timeout=60)

    assert (done.returncode, done.stdout, done.stderr) == (0, "", "")
