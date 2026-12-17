"""Milestone 31, group 7 review (ruling d1): every new guard runs where there is no gates.json, not 2 of them.

A folder with no gates.json is judged from its git top folder (else its own folder), with the defaults. Its switch and
its log come from the project the session started in, else Claude's folder stands in (ruling d2: the start project's
switch wins for every outside file). Its session notes stay out of the folder itself. All folders are fake (tmp_path).
"""

import io
import json
from pathlib import Path

import pytest
from gate_helpers import git, write

import gate_bring_in
import gate_edit
import gates


@pytest.fixture
def loose(tmp_path):
    """A git repo with no gates.json, like work-assistant today."""
    folder = tmp_path / "loose"
    folder.mkdir()
    git(folder, "init", "-q", "-b", "main")
    git(folder, "config", "user.email", "test@example.com")
    git(folder, "config", "user.name", "Test")
    write(folder, "app.py", "VALUE = 1\n")
    git(folder, "add", "app.py")
    git(folder, "commit", "-q", "-m", "first")
    return folder


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def shell(cwd, command, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(cwd), "tool_name": "Bash",
            "tool_input": {"command": command}}


def write_event(cwd, file, content="x", session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(cwd), "tool_name": "Write",
            "tool_input": {"file_path": str(file), "content": content}}


def typed(cwd, prompt, session="s1"):
    return {"hook_event_name": "UserPromptSubmit", "session_id": session, "cwd": str(cwd), "prompt": prompt}


def stand_in_log(claude_home):
    file = claude_home / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def set_switch(root, value):
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": value}), encoding="utf-8")


# ---------- the git guards ----------

@pytest.mark.parametrize("command, rule", [("git push --force origin main", "force-push"),
                                           ("git add .", "add-all"),
                                           ("git commit -am 'save'", "add-all")])
def test_a_git_guard_refuses_in_a_repo_with_no_gates_json(loose, claude_home, capsys, command, rule):
    assert fire(shell(loose, command)) == 2
    assert f"{rule}:" in capsys.readouterr().err
    assert f"BLOCKED {rule}" in stand_in_log(claude_home)


def test_a_git_line_edit_with_no_typed_pick_is_refused_in_a_repo_with_no_gates_json(loose, capsys):
    assert fire(write_event(loose, loose / "CLAUDE.md", "Git: main, no push\n")) == 2
    assert "git-line:" in capsys.readouterr().err


# ---------- the handoff guards ----------

def test_a_file_in_handoffs_is_refused_in_a_repo_with_no_gates_json(loose, capsys):
    assert fire(write_event(loose, loose / "handoffs" / "notes.md")) == 2
    assert "handoff-place:" in capsys.readouterr().err
    assert not (loose / "handoffs").exists()


def test_a_shell_command_naming_the_handoff_is_refused_in_a_repo_with_no_gates_json(loose, capsys):
    assert fire(shell(loose, "rm handoffs/HANDOFF.md")) == 2
    assert "handoff-shell:" in capsys.readouterr().err


# ---------- the bring-in guards ----------

def test_a_shell_move_into_work_repos_is_refused_in_a_session_started_outside_any_project(
        tmp_path, loose, claude_home, monkeypatch, capsys):
    work_repos = tmp_path / "work_repos"
    work_repos.mkdir()
    old = tmp_path / "OLD_REPORT"
    old.mkdir()
    monkeypatch.setattr(gate_bring_in, "work_repos_folder", lambda root: work_repos)

    assert fire(shell(loose, f'mv "{old}" "{work_repos}/"')) == 2
    assert "bring-in-shell:" in capsys.readouterr().err
    assert "BLOCKED bring-in-shell" in stand_in_log(claude_home)


# ---------- the rule-text hands ----------

def test_the_first_test_file_write_hands_its_rules_once_in_a_repo_with_no_gates_json(loose, capsys):
    assert fire(write_event(loose, loose / "tests" / "test_app.py")) == 2
    assert "rules-test-file:" in capsys.readouterr().err

    assert fire(write_event(loose, loose / "tests" / "test_app.py")) == 0


def test_a_typed_ticket_done_hands_its_text_in_a_repo_with_no_gates_json(loose, capsys):
    assert fire(typed(loose, "this ticket is done")) == 0
    answer = json.loads(capsys.readouterr().out)
    assert answer["hookSpecificOutput"]["additionalContext"].strip()


# ---------- the page guards and the gates.json guard ----------

def test_a_new_page_needs_a_mockup_in_a_repo_with_no_gates_json(loose, capsys):
    assert fire(write_event(loose, loose / "page.html", "<p>x</p>\n")) == 2
    assert "mockup:" in capsys.readouterr().err


def test_an_explain_page_outside_any_git_repo_meets_no_page_guard(tmp_path, capsys):
    """gate_ui's skip list: explain pages outside the project pass. No git repo = no project at all."""
    scratch = tmp_path / "scratch"
    scratch.mkdir()

    assert fire(write_event(scratch, scratch / "explain.html", "<p>x</p>\n")) == 0
    err = capsys.readouterr().err
    assert "mockup" not in err and "skipped-skill" not in err and "rules-page-file" not in err


def test_claude_writing_a_gates_json_is_refused_in_a_repo_with_no_gates_json(loose, capsys):
    assert fire(write_event(loose, loose / ".claude" / "gates.json", "{}")) == 2
    assert "gates-file:" in capsys.readouterr().err


# ---------- where the notes and the log go ----------

def test_the_folder_gets_no_state_of_its_own_and_the_log_line_names_it(loose, claude_home):
    fire(write_event(loose, loose / "handoffs" / "notes.md"))

    assert not (loose / ".claude").exists()
    assert f"BLOCKED handoff-place handoffs/notes.md: handoffs/ holds only HANDOFF.md and HANDOFF-new.md " \
           f"(in {loose.resolve().as_posix()})" in stand_in_log(claude_home)


def test_a_brain_file_meets_only_the_brain_guards(tmp_path, loose, monkeypatch, capsys):
    brain = tmp_path / "_2nd_brain"
    brain.mkdir()
    monkeypatch.setattr(gate_edit, "brain_folder", lambda root: brain)

    assert fire(write_event(loose, brain / "OPEN_ITEMS.md")) == 2
    err = capsys.readouterr().err
    assert "brain-write:" in err and "open-items-place" not in err


# ---------- ruling d2: the start project's switch wins for every outside file ----------

def test_from_a_project_that_turns_them_off_an_outside_text_is_only_logged_there(repo, claude_home):
    set_switch(repo, "off")

    assert fire(write_event(repo, claude_home / "rules" / "x.md")) == 0
    assert "WOULD-BLOCK writing-for-agents" in log_of(repo)
    assert stand_in_log(claude_home) == ""


def test_from_a_project_that_turns_them_off_a_force_push_elsewhere_is_only_logged_there(repo, loose, monkeypatch):
    set_switch(repo, "off")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo))

    assert fire(shell(loose, "git push --force origin main")) == 0
    assert "WOULD-BLOCK force-push" in log_of(repo)


def test_from_a_project_with_the_guards_on_a_force_push_elsewhere_is_refused_and_logged_there(
        repo, loose, claude_home, monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo))

    assert fire(shell(loose, "git push --force origin main")) == 2
    assert "BLOCKED force-push" in log_of(repo)
    assert stand_in_log(claude_home) == ""


# ---------- final review must-fix 5: the review, chart, words and laptop guards run here too ----------

REVIEW_BLOCK = ("## M1 (2026-12-14)\nRepair checks so far: {count}\n\n"
                "No answer yet (the engineer has not said what to do):\n- none\n\n"
                "Open (picked for repair, not past a repair check yet):\n- {open_}\n")
REQUIREMENTS = "# Requirements\n\n- [ ] M1 — the report · Done when: user check — the page\n"
CHART = (Path(__file__).resolve().parents[2] / "ticket-flow" / "skills" / "flowchart" / "template.html").read_text(
    encoding="utf-8")
WAIT_WHAT_STEPS = "Your last message did not land"
WORK_ASSISTANT = Path(__file__).resolve().parents[2]


def review_setup(folder, count=0, open_="none"):
    write(folder, "requirements.md", REQUIREMENTS)
    write(folder, "review-notes.md", "# Review notes\n\n" + REVIEW_BLOCK.format(count=count, open_=open_))


def edit_event(cwd, file, old, new, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(cwd), "tool_name": "Edit",
            "tool_input": {"file_path": str(file), "old_string": old, "new_string": new}}


def handed(capsys):
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A fake Work Assistant folder: settings.ini says which laptop; second_brain.py (the secret shapes) is found."""
    folder = tmp_path / "work-assistant"
    folder.mkdir()
    (folder / "second_brain.py").write_text((WORK_ASSISTANT / "second_brain.py").read_text(encoding="utf-8"),
                                            encoding="utf-8")
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: folder)
    return folder


def set_machine(home, value):
    (home / "settings.ini").write_text(f"machine={value}\n", encoding="utf-8")


def test_a_tick_with_an_open_finding_is_refused_in_a_repo_with_no_gates_json(loose, claude_home, capsys):
    review_setup(loose, open_="MUST FIX: the total is off by one")

    assert fire(edit_event(loose, loose / "requirements.md", "- [ ] M1", "- [x] M1")) == 2
    assert "open-finding:" in capsys.readouterr().err
    assert "BLOCKED open-finding" in stand_in_log(claude_home)


def test_a_third_repair_check_is_refused_in_a_repo_with_no_gates_json(loose, capsys):
    review_setup(loose, count=2, open_="MUST FIX: the total is off by one")
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(loose), "tool_name": "Agent",
             "tool_input": {"subagent_type": "ticket-flow:code-reviewer", "description": "repair check",
                            "prompt": "check the fixes"}}

    assert fire(event) == 2
    assert "third-round:" in capsys.readouterr().err


def test_lowering_the_repair_count_is_refused_in_a_repo_with_no_gates_json(loose, capsys):
    review_setup(loose, count=2)

    assert fire(edit_event(loose, loose / "review-notes.md", "Repair checks so far: 2",
                           "Repair checks so far: 0")) == 2
    assert "repair-count:" in capsys.readouterr().err


def test_a_bad_chart_is_refused_in_a_repo_with_no_gates_json(loose, capsys):
    bad = CHART.replace("Alarm comes in", "When a new alarm comes in here")

    assert fire(write_event(loose, loose / "docs" / "diagrams" / "alarms.html", bad)) == 2
    assert "chart: docs/diagrams/alarms.html" in capsys.readouterr().err


def test_a_question_mark_hands_the_wait_what_steps_in_a_repo_with_no_gates_json(loose, capsys):
    fire(typed(loose, "?"))

    assert WAIT_WHAT_STEPS in handed(capsys)


def test_an_address_in_a_glossary_is_refused_in_a_repo_with_no_gates_json(loose, home, capsys):
    assert fire(write_event(loose, loose / "GLOSSARY.md", "# Glossary\n\n- **Lab**: https://wiki.example.test\n")) == 2
    assert "glossary:" in capsys.readouterr().err


def test_a_new_decision_record_hands_its_text_in_a_repo_with_no_gates_json(loose, capsys):
    record = loose / "docs" / "decisions" / "0001-one-file.md"
    assert fire(write_event(loose, record, "# One file\n")) == 0
    capsys.readouterr()
    write(loose, "docs/decisions/0001-one-file.md", "# One file\n")
    fire({**write_event(loose, record, "# One file\n"), "hook_event_name": "PostToolUse"})

    said = handed(capsys)
    assert "decision record" in said and "second-brain" in said


def test_another_logging_package_is_refused_on_personal_in_a_repo_with_no_gates_json(loose, home, capsys):
    set_machine(home, "personal")

    assert fire(write_event(loose, loose / "app.py", "import loguru\n")) == 2
    assert "other-logging:" in capsys.readouterr().err


def test_the_logging_text_is_handed_in_a_repo_with_no_gates_json(loose, home, capsys):
    set_machine(home, "work")
    write(loose, "app.py", "VALUE = 2\n")
    fire({**write_event(loose, loose / "app.py", "VALUE = 2\n"), "hook_event_name": "PostToolUse"})

    assert "The team's logging wins" in handed(capsys)


def test_a_plugin_edit_at_work_is_refused_in_a_session_started_outside_any_project(
        tmp_path, loose, home, claude_home, capsys):
    plugin = tmp_path / "cache" / "ticket-flow"
    write(plugin, ".claude-plugin/plugin.json", json.dumps({"name": "ticket-flow"}))
    set_machine(home, "work")

    assert fire(write_event(loose, plugin / "skills" / "build-milestone" / "SKILL.md")) == 2
    assert "plugin-at-work:" in capsys.readouterr().err
    assert "BLOCKED plugin-at-work" in stand_in_log(claude_home)


def test_reading_an_outside_file_from_a_project_session_lends_nothing(loose, tmp_path):
    """A Read names an outside file, but its session's folder is a project (here in a subfolder of a bigger repo):
    that project's event, not an outside one."""
    import gate_core
    project = loose / "sub"
    write(project, ".claude/gates.json", "{}")
    fire({"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": str(project), "tool_name": "Read",
          "tool_input": {"file_path": str(tmp_path / "elsewhere.md")}, "tool_response": {}})
    assert gate_core.lent == {}
