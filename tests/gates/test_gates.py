"""Tests for the entry script: what each event does, and that it can never block or leak."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from gate_helpers import write

import gate_core
import gate_edit
import gate_run
import gates

SCRIPT = Path(gates.__file__)


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def edit_event(name, repo, path, tool="Edit", session="s1"):
    return {"hook_event_name": name, "session_id": session, "cwd": str(repo), "tool_name": tool,
            "tool_input": {"file_path": str(repo / path), "old_string": "a", "new_string": "b"}}


# ---------- what each event does ----------

@pytest.mark.parametrize("tool", ["Edit", "Write", "MultiEdit"])
def test_edit_before_runs_the_before_checks(repo, tool):
    fire(edit_event("PreToolUse", repo, "app.py", tool))

    assert "WOULD-BLOCK test-first app.py" in log_of(repo)


def test_edit_before_runs_the_skill_check(repo):
    new_guards(repo, "off")  # milestone 31: on by default; off, the skill check only logs
    fire(edit_event("PreToolUse", repo, "static/app.css"))

    assert "WOULD-BLOCK skipped-skill static/app.css" in log_of(repo)


def test_edit_after_runs_the_colour_check(repo):
    write(repo, "static/app.css", ":root { --bg: #101010; }\n")
    write(repo, "style.css", "p { color: rgb(1, 2, 3); }\n")

    fire(edit_event("PostToolUse", repo, "style.css"))

    assert "FLAG raw-colour style.css:1 not hex" in log_of(repo)


def test_edit_after_runs_the_ruff_check(repo, monkeypatch):
    seen = []
    monkeypatch.setattr(gate_run.gate_edit, "check_ruff", lambda *args: seen.append(args[-1]))

    fire(edit_event("PostToolUse", repo, "app.py"))

    assert seen == ["app.py"]


def test_other_tools_are_ignored(repo):
    fire(edit_event("PreToolUse", repo, "app.py", tool="Read"))

    assert log_of(repo) == ""


def test_skill_tool_is_noted_for_the_session(repo):
    fire({"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Skill",
          "tool_input": {"skill": "ui-standards"}})

    assert gate_edit.skill_mark("s1").exists()


def test_skill_typed_as_a_command_is_noted_for_the_session(repo):
    fire({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(repo), "prompt": "/ui-standards"})

    assert gate_edit.skill_mark("s1").exists()


def test_skill_typed_behind_the_apps_reminder_block_is_noted(repo):
    fire({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(repo),
          "prompt": "<system-reminder>\nLinked sessions now\n</system-reminder>\n/ui-standards"})

    assert gate_edit.skill_mark("s1").exists()


def test_the_word_alone_in_a_message_is_not_a_command(repo):
    fire({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(repo),
          "prompt": "did /ui-standards run?"})

    assert not gate_edit.skill_mark("s1").exists()


def test_session_start_gives_claude_the_brief(repo, capsys):
    fire({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(repo), "source": "startup"})

    output = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert output["hookEventName"] == "SessionStart"
    assert "Branch: main." in output["additionalContext"]
    assert "python -m pytest -q" in output["additionalContext"]
    assert "watch-only" in output["additionalContext"]


def test_session_brief_says_unknown_when_git_fails(tmp_path, capsys):
    write(tmp_path, ".claude/gates.json", "{}")

    fire({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(tmp_path), "source": "startup"})

    assert "Branch: unknown." in capsys.readouterr().out
    assert "not a git repository" in log_of(tmp_path)


def test_session_start_outside_a_project_says_nothing(tmp_path, capsys):
    fire({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(tmp_path), "source": "startup"})

    assert capsys.readouterr().out == ""


# ---------- which project ----------

def test_file_in_another_project_uses_that_project(repo, tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    event = edit_event("PreToolUse", repo, "app.py")
    event["cwd"] = str(elsewhere)

    fire(event)

    assert "test-first app.py" in log_of(repo)


def test_file_outside_any_project_is_ignored_even_from_inside_one(repo, tmp_path):
    event = edit_event("PreToolUse", repo, "app.py")
    event["tool_input"]["file_path"] = str(tmp_path / "outside.py")

    fire(event)

    assert log_of(repo) == ""


def test_folder_with_no_gates_file_gets_no_state(tmp_path):
    fire(edit_event("PreToolUse", tmp_path, "app.py"))

    assert not (tmp_path / ".claude").exists()


def test_skill_run_from_a_folder_with_no_project_still_counts(repo, tmp_path):
    fire({"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": str(tmp_path), "tool_name": "Skill",
          "tool_input": {"skill": "ui-standards"}})

    fire(edit_event("PreToolUse", repo, "static/app.css"))

    assert "skipped-skill" not in log_of(repo)


def test_skill_run_from_one_project_counts_in_another(repo, tmp_path):
    other = tmp_path / "other"
    write(other, ".claude/gates.json", "{}")
    fire({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(other), "prompt": "/ui-standards"})

    fire(edit_event("PreToolUse", repo, "static/app.css"))

    assert "skipped-skill" not in log_of(repo)


# ---------- it can never block or crash a session ----------

def test_bad_json_returns_zero_and_logs():
    assert gates.main(stdin=io.StringIO("{not json")) == 0
    assert "failed" in gate_core.ERROR_LOG.read_text(encoding="utf-8")


def test_broken_gates_file_returns_zero_and_logs_why(repo):
    write(repo, ".claude/gates.json", "{broken")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 0
    assert "gates.json can't be read" in log_of(repo)


def test_a_bug_in_a_check_returns_zero_and_logs(repo, monkeypatch):
    def explode(*args):
        raise RuntimeError("bug in a check")
    monkeypatch.setattr(gate_run.gate_edit, "check_test_first", explode)

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 0
    assert "bug in a check" in log_of(repo)


def test_a_failure_writing_the_error_log_falls_back_to_the_crash_log(monkeypatch):
    def explode(*args):
        raise OSError("disk full")
    monkeypatch.setattr(gate_core, "record_failure", explode)

    assert gates.main(stdin=io.StringIO("{not json")) == 0
    assert "disk full" in gates.ERROR_LOG.read_text(encoding="utf-8")


def test_crash_log_lines_carry_the_time(monkeypatch):
    def explode(*args):
        raise OSError("disk full")
    monkeypatch.setattr(gate_core, "record_failure", explode)

    gates.main(stdin=io.StringIO("{not json"))

    assert re.match(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}", gates.ERROR_LOG.read_text(encoding="utf-8"))


def test_crash_log_stays_small_while_a_check_keeps_crashing(monkeypatch):
    def explode(*args):
        raise OSError("disk full")
    monkeypatch.setattr(gate_core, "record_failure", explode)
    monkeypatch.setattr(gates, "CRASH_LOG_BYTES", 2000)

    for _ in range(50):
        gates.main(stdin=io.StringIO("{not json"))

    assert gates.ERROR_LOG.stat().st_size <= 2000


def test_a_failure_writing_the_crash_log_still_returns_zero(monkeypatch, tmp_path):
    def explode(*args):
        raise OSError("disk full")
    monkeypatch.setattr(gate_core, "record_failure", explode)
    blocked = tmp_path / "a-file"
    blocked.touch()
    monkeypatch.setattr(gates, "ERROR_LOG", blocked / "crashes.log")

    assert gates.main(stdin=io.StringIO("{not json")) == 0


@pytest.fixture
def broken_copy(tmp_path):
    """A copy of the entry script next to a check file with a syntax error, and a fake home folder."""
    folder = tmp_path / "hooks"
    folder.mkdir()
    shutil.copy(SCRIPT, folder)
    shutil.copy(SCRIPT.with_name("gate_run.py"), folder)
    write(folder, "gate_core.py", "def broken(:\n")
    return folder


def run_copy(folder, tmp_path):
    return subprocess.run([sys.executable, str(folder / "gates.py")], input="{}", capture_output=True, text=True,
                          env={**os.environ, "HOME": str(tmp_path), "USERPROFILE": str(tmp_path),
                               "CLAUDE_CONFIG_DIR": str(tmp_path / ".claude")})


def test_a_broken_check_file_exits_zero_and_logs(broken_copy, tmp_path):
    done = run_copy(broken_copy, tmp_path)

    assert done.returncode == 0
    assert done.stderr == ""
    assert "SyntaxError" in (tmp_path / ".claude" / "state" / "gates-errors.log").read_text(encoding="utf-8")


@pytest.mark.parametrize("event_name", ["PreToolUse", "PostToolUse", "UserPromptSubmit", "Stop", "SessionEnd", "Unknown"])
def test_as_a_real_process_it_exits_zero_and_prints_nothing(repo, event_name):
    # Milestone 31: the new guards are on unless "off"; on, a first .py write is handed the logging text (M18).
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")
    event = edit_event(event_name, repo, "app.py", tool="Write")

    done = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True, text=True)

    assert done.returncode == 0
    assert done.stdout == ""
    assert done.stderr == ""


# ---------- block mode ----------

def mode(repo, value):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "mode": value}), encoding="utf-8")


def test_block_mode_refuses_with_the_reason_and_the_fix_on_stderr_only(repo, capsys):
    mode(repo, "block")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 2
    out = capsys.readouterr()
    assert out.out == ""
    assert "no-milestones: app.py: requirements.md holds no milestone yet" in out.err
    assert "Add a milestone to requirements.md" in out.err
    assert "tell the user" in out.err
    assert "BLOCKED no-milestones app.py" in log_of(repo)


def test_refusal_texts_name_no_person():
    """Colleagues read these texts too, and the repo is public."""
    text = gate_run.refusal_message([(rule, "x") for rule in [*gate_run.FIXES, "unknown-rule"]])

    assert "Adrian" not in text
    assert "Ask the user." in text


def test_watch_mode_never_refuses(repo, capsys):
    mode(repo, "watch")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 0
    assert capsys.readouterr().err == ""
    assert "WOULD-BLOCK no-milestones app.py" in log_of(repo)


def test_a_project_with_no_mode_is_in_watch_mode(repo):
    assert gate_core.load_config(repo)["mode"] == "watch"
    assert fire(edit_event("PreToolUse", repo, "app.py")) == 0


def test_an_unknown_mode_blocks_nothing_and_says_why(repo):
    mode(repo, "strict")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 0
    assert "mode must be watch or block" in log_of(repo)


def test_block_mode_refuses_a_repeat_too(repo):
    mode(repo, "block")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 2
    assert fire(edit_event("PreToolUse", repo, "app.py")) == 2
    assert log_of(repo).count("BLOCKED no-milestones app.py") == 1


def test_block_mode_never_refuses_after_an_edit(repo):
    mode(repo, "block")

    assert fire(edit_event("PostToolUse", repo, "app.py")) == 0


def test_block_mode_refuses_a_front_end_edit_before_the_skill(repo, capsys):
    mode(repo, "block")
    write(repo, "requirements.md", "- [ ] M1 — page · Done when: user check\n")
    write(repo, "tracking_log.md", "## Now working on\n")

    assert fire(edit_event("PreToolUse", repo, "static/page.css")) == 2
    assert "Run the ui-standards skill first" in capsys.readouterr().err


def test_a_crash_in_block_mode_lets_the_edit_through(repo, monkeypatch, capsys):
    mode(repo, "block")
    monkeypatch.setattr(gate_edit, "check_test_first", lambda *args: 1 / 0)

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 0
    assert capsys.readouterr().err == ""
    assert "PreToolUse failed" in log_of(repo)


def test_the_brief_says_which_mode_is_on(repo, capsys):
    mode(repo, "block")

    fire({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(repo)})

    assert "Project checks are in blocking mode." in capsys.readouterr().out


def test_as_a_real_process_block_mode_exits_two_with_the_reason(repo):
    mode(repo, "block")
    event = edit_event("PreToolUse", repo, "app.py", tool="Write")

    done = subprocess.run([sys.executable, str(SCRIPT)], input=json.dumps(event), capture_output=True, text=True)

    assert done.returncode == 2
    assert done.stdout == ""
    assert "no-milestones" in done.stderr


def test_a_finding_first_logged_while_watching_gets_its_blocked_line(repo):
    fire(edit_event("PreToolUse", repo, "app.py"))
    mode(repo, "block")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 2
    assert "BLOCKED no-milestones app.py" in log_of(repo)


# ---------- new guards: their own switch (plugin 0.2.12) ----------

def new_guards(repo, value):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": value}), encoding="utf-8")


@pytest.fixture
def a_new_guard(monkeypatch):
    """A made-up new guard on every edit, standing in for the first real one (milestone 3)."""
    monkeypatch.setattr(gate_edit, "check_skill",
                        lambda root, config, session, path: gate_core.guard(root, session, "new-guard", path))


def test_a_new_guard_refuses_in_watch_mode_when_the_project_says_on(repo, a_new_guard, capsys):
    new_guards(repo, "on")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 2
    assert "new-guard: app.py" in capsys.readouterr().err
    assert "BLOCKED new-guard app.py" in log_of(repo)


def test_in_watch_mode_the_old_checks_still_only_log_next_to_a_refusing_new_guard(repo, a_new_guard, capsys):
    new_guards(repo, "on")

    fire(edit_event("PreToolUse", repo, "app.py"))

    err = capsys.readouterr().err
    assert "no-milestones" not in err and "test-first" not in err
    assert "WOULD-BLOCK no-milestones app.py" in log_of(repo)


def test_a_new_guard_only_logs_where_the_project_turns_them_off(repo, a_new_guard):
    """Milestone 31: was [no key, "off"]; no key now refuses (the next test)."""
    new_guards(repo, "off")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 0
    assert "WOULD-BLOCK new-guard app.py" in log_of(repo)


def test_a_new_guard_refuses_in_a_gates_json_with_no_switch(repo, a_new_guard, capsys):
    """Milestone 31: the new guards run everywhere; no "new_guards" key = on (GOAL L129)."""
    assert fire(edit_event("PreToolUse", repo, "app.py")) == 2
    assert "new-guard: app.py" in capsys.readouterr().err


def test_block_mode_alone_does_not_turn_the_new_guards_on(repo, a_new_guard, capsys):
    """Milestone 31: was "no key"; the guards are now on by default, so "off" shows block mode does not reach them."""
    new_guards(repo, "off")
    mode(repo, "block")

    assert fire(edit_event("PreToolUse", repo, "app.py")) == 2
    err = capsys.readouterr().err
    assert "no-milestones" in err and "new-guard" not in err


def test_a_new_guard_never_refuses_after_an_edit(repo, a_new_guard, monkeypatch):
    new_guards(repo, "on")
    monkeypatch.setattr(gate_edit, "check_colours",
                        lambda root, config, session, path: gate_core.guard(root, session, "new-guard", path))

    assert fire(edit_event("PostToolUse", repo, "app.py")) == 0


def test_a_new_guards_refusal_in_watch_mode_does_not_say_block_mode(repo, a_new_guard, capsys):
    """Claude reads this text to decide what to do: naming a mode the project is not in sends it the wrong way."""
    new_guards(repo, "on")

    fire(edit_event("PreToolUse", repo, "app.py"))

    err = capsys.readouterr().err
    assert "new-guard: app.py" in err and "block mode" not in err


# ---------- the writing-for-agents guard, whole run (milestone 3) ----------

def test_editing_a_skill_before_the_writing_skill_is_refused_where_new_guards_are_on(repo, capsys):
    new_guards(repo, "on")

    assert fire(edit_event("PreToolUse", repo, "skills/report/SKILL.md", tool="Write")) == 2
    err = capsys.readouterr().err
    assert "writing-for-agents: skills/report/SKILL.md" in err
    assert "Run the writing-for-agents skill" in err


def test_editing_a_skill_after_the_plugins_writing_skill_goes_through(repo, capsys):
    new_guards(repo, "on")
    fire({"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Skill",
          "tool_input": {"skill": "ticket-flow:writing-for-agents"}})

    assert fire(edit_event("PreToolUse", repo, "skills/report/SKILL.md", tool="Write")) == 0
    assert "writing-for-agents" not in capsys.readouterr().err


def test_the_writing_skill_typed_as_a_command_counts(repo):
    new_guards(repo, "on")
    fire({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(repo),
          "prompt": "/writing-for-agents"})

    assert fire(edit_event("PreToolUse", repo, "CLAUDE.md")) == 0


def test_where_the_project_turns_them_off_the_writing_guard_only_logs(repo):
    """Milestone 31: was "without the switch" (no key); no key now refuses (the next test)."""
    new_guards(repo, "off")

    assert fire(edit_event("PreToolUse", repo, "CLAUDE.md")) == 0
    assert "WOULD-BLOCK writing-for-agents CLAUDE.md" in log_of(repo)


def test_in_a_gates_json_with_no_switch_a_skill_write_is_refused(repo, capsys):
    assert fire(edit_event("PreToolUse", repo, "skills/demo/SKILL.md", tool="Write")) == 2
    assert "writing-for-agents: skills/demo/SKILL.md" in capsys.readouterr().err
    assert "BLOCKED writing-for-agents skills/demo/SKILL.md" in log_of(repo)


def test_a_broken_gates_json_never_starts_a_refusal(repo):
    (repo / ".claude" / "gates.json").write_text("{not json", encoding="utf-8")

    assert fire(edit_event("PreToolUse", repo, "skills/demo/SKILL.md", tool="Write")) == 0


# ---------- no project at all: the Claude folder stands in (milestone 31) ----------

def loose_edit(folder, file, tool="Write"):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(folder), "tool_name": tool,
            "tool_input": {"file_path": str(file), "content": "x"}}


def test_with_no_project_a_rules_file_in_the_claude_folder_is_refused_before_the_writing_skill(claude_home,
                                                                                                 capsys):
    assert fire(loose_edit(claude_home, claude_home / "rules" / "x.md")) == 2
    assert "writing-for-agents" in capsys.readouterr().err
    assert "BLOCKED writing-for-agents" in (claude_home / "state" / "gates.log").read_text(encoding="utf-8")


def test_with_no_project_a_rules_file_goes_through_after_the_writing_skill(claude_home, capsys):
    fire({"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": str(claude_home), "tool_name": "Skill",
          "tool_input": {"skill": "ticket-flow:writing-for-agents"}})

    assert fire(loose_edit(claude_home, claude_home / "rules" / "x.md")) == 0
    assert "writing-for-agents" not in capsys.readouterr().err


def test_with_no_project_a_skill_in_any_folder_is_refused(tmp_path, capsys):
    loose = tmp_path / "loose"
    loose.mkdir()

    assert fire(loose_edit(loose, loose / "skills" / "demo" / "SKILL.md")) == 2
    assert "writing-for-agents" in capsys.readouterr().err


def test_a_session_in_a_project_editing_the_claude_folder_meets_the_guard_too(repo, claude_home):
    """F5 of the Ground review: ~/.claude texts (global CLAUDE.md, rules, skills, agents) are guarded."""
    assert fire(loose_edit(repo, claude_home / "CLAUDE.md")) == 2


def test_with_no_project_the_old_checks_stay_off(tmp_path, claude_home):
    """The old checks (test first, proof, mode) need a gates.json's test command: a .py file is not touched."""
    loose = tmp_path / "loose"
    loose.mkdir()

    assert fire(loose_edit(loose, loose / "report.py")) == 0
    assert not (claude_home / "state" / "gates.log").exists()
    assert not (loose / ".claude").exists()
