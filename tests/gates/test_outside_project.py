"""Milestone 31, group 7 review (ruling d1): every new guard runs where there is no gates.json, not 2 of them.

A folder with no gates.json is judged from its git top folder (else its own folder), with the defaults. Its switch and
its log come from the project the session started in, else Claude's folder stands in (ruling d2: the start project's
switch wins for every outside file). Its session notes stay out of the folder itself. All folders are fake (tmp_path).
"""

import io
import json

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


def test_reading_an_outside_file_from_a_project_session_lends_nothing(loose, tmp_path):
    """A Read names an outside file, but its session's folder is a project (here in a subfolder of a bigger repo):
    that project's event, not an outside one."""
    import gate_core
    project = loose / "sub"
    write(project, ".claude/gates.json", "{}")
    fire({"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": str(project), "tool_name": "Read",
          "tool_input": {"file_path": str(tmp_path / "elsewhere.md")}, "tool_response": {}})
    assert gate_core.lent == {}
