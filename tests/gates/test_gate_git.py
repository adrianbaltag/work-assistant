"""Milestone 17a: the git guards. No force-push, no `git add .`, and the `Git:` line in the project's CLAUDE.md.

Each one refuses unless gates.json says "new_guards": "off" (31), there logs WOULD-BLOCK. All repos are fake (tmp_path).
"""

import io
import json

import pytest

import gate_core
import gate_edit
import gate_git
import gates
from gate_helpers import commit_all, git, write


@pytest.fixture(autouse=True)
def wrote_for_agents():
    """CLAUDE.md is text Claude reads: its own guard wants writing-for-agents first. Here it ran, in both sessions."""
    for session in ("s1", "s2"):
        gate_edit.note_skill(session, "writing-for-agents")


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


def shell(repo, command):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Bash",
            "tool_input": {"command": command}}


def git_line(repo, line):
    write(repo, "CLAUDE.md", f"# Project\n\n{line}\n")


def transcript_file(repo):
    return repo.parent / "transcript.jsonl"


def typed(repo, prompt, prompt_id="p1", origin=None):
    """The user types a message, and its transcript row says who sent it."""
    row = {"type": "user", "promptId": prompt_id}
    if origin:
        row["origin"] = {"kind": origin}
    with transcript_file(repo).open("a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")
    fire({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(repo), "prompt": prompt,
          "prompt_id": prompt_id, "transcript_path": str(transcript_file(repo))})


def claude_md_write(repo, content, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(repo), "tool_name": "Write",
            "tool_input": {"file_path": str(repo / "CLAUDE.md"), "content": content}}


# ---------- no force-push ----------

@pytest.mark.parametrize("command", [
    "git push --force", "git push -f", "git push origin main --force-with-lease",
    "git push --force-with-lease=main:abc origin", "git push --force-if-includes", "git push origin +main",
    "git push -uf origin main", "git -C sub push -f",
])
def test_each_force_push_is_refused_even_under_push(repo, command, capsys):
    guards_on(repo)
    git_line(repo, "Git: branch, push")

    assert fire(shell(repo, command)) == 2
    err = capsys.readouterr().err
    assert "force-push" in err
    assert "BLOCKED force-push" in log_of(repo)


def test_a_force_push_in_a_chain_is_refused(repo, capsys):
    guards_on(repo)
    git_line(repo, "Git: branch, push")

    assert fire(shell(repo, "git add x.py && git push -f")) == 2
    assert "force-push" in capsys.readouterr().err


def test_git_words_inside_quotes_are_not_a_command(repo):
    guards_on(repo)

    assert fire(shell(repo, 'git commit -m "no git push -f here"')) == 0
    assert "force-push" not in log_of(repo)


def test_git_words_inside_a_heredoc_are_not_a_command(repo):
    guards_on(repo)
    command = "git commit -F - <<'EOF'\ngit push --force\ngit add .\nEOF"

    assert fire(shell(repo, command)) == 0
    assert "force-push" not in log_of(repo) and "add-all" not in log_of(repo)


def test_a_commit_message_heredoc_in_a_subshell_is_not_a_command(repo):
    guards_on(repo)
    command = 'git commit -m "$(cat <<\'EOF\'\nFix\n\ngit push -f was never run\nEOF\n)"'

    assert fire(shell(repo, command)) == 0


def test_a_command_that_is_not_git_is_left_alone(repo):
    guards_on(repo)

    assert fire(shell(repo, "echo git push -f")) == 0
    assert fire(shell(repo, "ls -f")) == 0
    assert "force-push" not in log_of(repo)


def test_a_force_push_only_logs_where_the_project_turns_them_off(repo):
    guards_off(repo)
    assert fire(shell(repo, "git push --force")) == 0
    assert "WOULD-BLOCK force-push" in log_of(repo)


# ---------- no git add . ----------

@pytest.mark.parametrize("command", [
    "git add .", "git add ./", "git add -A", "git add --all", "git add *", "git add -A .", "git add -Av",
    "git commit -a -m x", "git commit --all -m x", "git commit -am x",
])
def test_each_add_everything_form_is_refused(repo, command, capsys):
    guards_on(repo)

    assert fire(shell(repo, command)) == 2
    assert "add-all" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["git add a.py b.py", 'git commit -m "add all of it"', "git commit -m a",
                                     "git commit --amend -m x", "git add tests/test_a.py"])
def test_files_named_one_by_one_are_allowed(repo, command):
    guards_on(repo)

    assert fire(shell(repo, command)) == 0
    assert "add-all" not in log_of(repo)


# ---------- the Git: line ----------

@pytest.mark.parametrize("line, expected", [
    ("Git: main, no push", ("main", False)),
    ("Git: branch, push", ("branch", True)),
    ("git:   MAIN ,  NO   PUSH", ("main", False)),
    ("GIT: Branch,Push", ("branch", True)),
])
def test_the_git_line_is_read_in_any_case_with_free_spaces(repo, line, expected):
    git_line(repo, line)

    assert gate_git.read_git_line(repo) == expected


@pytest.mark.parametrize("text", ["# Project\n", "Git: main\n", "Git: trunk, push\n", "Git: branch, push, now\n"])
def test_a_missing_or_odd_git_line_counts_as_missing(repo, text):
    write(repo, "CLAUDE.md", text)

    assert gate_git.read_git_line(repo) is None


def test_no_claude_md_counts_as_missing(repo):
    assert gate_git.read_git_line(repo) is None


def test_push_is_refused_under_no_push(repo, capsys):
    guards_on(repo)
    git_line(repo, "Git: main, no push")

    assert fire(shell(repo, "git push origin main")) == 2
    err = capsys.readouterr().err
    assert "git-push" in err and "no push" in err


def test_push_is_allowed_under_push(repo):
    guards_on(repo)
    git_line(repo, "Git: branch, push")

    assert fire(shell(repo, "git push -u origin feat/x")) == 0
    assert "git-push" not in log_of(repo)


def test_no_git_line_refuses_push_and_shows_the_two_lines(repo, capsys):
    guards_on(repo)

    assert fire(shell(repo, "git push")) == 2
    err = capsys.readouterr().err
    assert "Git: main, no push" in err and "Git: branch, push" in err


def test_no_git_line_still_allows_a_commit(repo):
    guards_on(repo)

    assert fire(shell(repo, "git commit -m save")) == 0


def milestone_on_main(repo):
    """An open milestone and the files it needs, so a code edit on main is a git finding."""
    write(repo, "requirements.md", "# Ticket\n\n## Milestones\n- [ ] M1 — build it. Proof: tests\n")
    write(repo, "handoffs/HANDOFF.md", "# Handoff\n\n## Now working on\nM1\n")
    commit_all(repo, "plan")


def code_edit(repo):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Edit",
            "tool_input": {"file_path": str(repo / "app.py"), "old_string": "1", "new_string": "2"}}


def test_the_code_edit_on_main_finding_is_gone_under_main(repo):
    milestone_on_main(repo)
    git_line(repo, "Git: main, no push")

    fire(code_edit(repo))

    assert "WOULD-BLOCK git " not in log_of(repo)


def test_the_code_edit_on_main_finding_stays_under_branch(repo):
    milestone_on_main(repo)
    git_line(repo, "Git: branch, push")

    fire(code_edit(repo))

    assert "WOULD-BLOCK git app.py: edit on main while M1 is open" in log_of(repo)


def test_the_code_edit_on_main_finding_stays_with_no_line(repo):
    milestone_on_main(repo)

    fire(code_edit(repo))

    assert "WOULD-BLOCK git app.py: edit on main while M1 is open" in log_of(repo)


# ---------- the session-start text ----------

def start(repo, capsys):
    fire({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(repo), "source": "startup"})
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def test_no_git_line_tells_claude_to_ask_at_session_start(repo, capsys):
    guards_on(repo)

    text = start(repo, capsys)

    assert "no Git: line" in text
    assert "`Git: main, no push` or `Git: branch, push`" in text
    assert "Add only the line they pick" in text


def test_a_git_line_means_no_ask_at_session_start(repo, capsys):
    guards_on(repo)
    git_line(repo, "Git: main, no push")

    assert "no Git: line" not in start(repo, capsys)


def test_where_the_project_turns_them_off_the_ask_is_only_logged(repo, capsys):
    guards_off(repo)
    text = start(repo, capsys)

    assert "no Git: line" not in text
    assert "would hand" in log_of(repo) and "git-line" in log_of(repo)


# ---------- Claude never writes the Git: line on its own ----------

def test_adding_a_git_line_with_no_typed_pick_is_refused(repo, capsys):
    guards_on(repo)
    write(repo, "CLAUDE.md", "# Project\n")

    assert fire(claude_md_write(repo, "# Project\n\nGit: main, no push\n")) == 2
    assert "git-line" in capsys.readouterr().err


def test_a_git_line_that_matches_the_typed_pick_is_allowed(repo):
    guards_on(repo)
    write(repo, "CLAUDE.md", "# Project\n")
    typed(repo, "main, no push", origin="human")

    assert fire(claude_md_write(repo, "# Project\n\nGit: main, no push\n")) == 0


def test_the_pick_is_read_in_any_case_with_free_spaces(repo):
    guards_on(repo)
    write(repo, "CLAUDE.md", "# Project\n")
    typed(repo, "  Branch ,  push ", origin="human")

    assert fire(claude_md_write(repo, "# Project\n\nGit: branch, push\n")) == 0


def test_a_git_line_that_differs_from_the_pick_is_refused(repo, capsys):
    guards_on(repo)
    write(repo, "CLAUDE.md", "# Project\n")
    typed(repo, "main, no push", origin="human")

    assert fire(claude_md_write(repo, "# Project\n\nGit: branch, push\n")) == 2
    assert "git-line" in capsys.readouterr().err


def test_the_newest_pick_wins(repo, capsys):
    guards_on(repo)
    write(repo, "CLAUDE.md", "# Project\n")
    typed(repo, "main, no push", prompt_id="p1", origin="human")
    typed(repo, "branch, push", prompt_id="p2", origin="human")

    assert fire(claude_md_write(repo, "# Project\n\nGit: main, no push\n")) == 2
    assert fire(claude_md_write(repo, "# Project\n\nGit: branch, push\n")) == 0


def test_a_pick_from_a_row_not_typed_by_a_person_does_not_count(repo, capsys):
    guards_on(repo)
    write(repo, "CLAUDE.md", "# Project\n")
    typed(repo, "main, no push")

    assert fire(claude_md_write(repo, "# Project\n\nGit: main, no push\n")) == 2


def test_a_pick_from_another_session_does_not_count(repo):
    guards_on(repo)
    write(repo, "CLAUDE.md", "# Project\n")
    typed(repo, "main, no push", origin="human")

    assert fire(claude_md_write(repo, "# Project\n\nGit: main, no push\n", session="s2")) == 2


def test_changing_the_line_with_an_edit_is_refused_too(repo, capsys):
    guards_on(repo)
    git_line(repo, "Git: main, no push")
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Edit",
             "tool_input": {"file_path": str(repo / "CLAUDE.md"), "old_string": "main, no push",
                            "new_string": "branch, push"}}

    assert fire(event) == 2
    assert "git-line" in capsys.readouterr().err


def test_an_edit_that_keeps_the_git_line_is_allowed(repo):
    guards_on(repo)
    git_line(repo, "Git: main, no push")

    assert fire(claude_md_write(repo, "# Project, renamed\n\nGit: main, no push\n")) == 0
    assert "git-line" not in log_of(repo)


def test_a_claude_md_in_a_subfolder_is_not_the_top_one(repo):
    guards_on(repo)
    event = claude_md_write(repo, "Git: branch, push\n")
    event["tool_input"]["file_path"] = str(repo / "docs" / "CLAUDE.md")

    fire(event)

    assert "git-line" not in log_of(repo)


def test_a_git_line_edit_only_logs_where_the_project_turns_them_off(repo):
    guards_off(repo)
    write(repo, "CLAUDE.md", "# Project\n")

    assert fire(claude_md_write(repo, "# Project\n\nGit: branch, push\n")) == 0
    assert "WOULD-BLOCK git-line" in log_of(repo)


# ---------- the plain parts ----------

def test_every_new_rule_has_its_fix_line():
    import gate_run

    for rule in ("force-push", "add-all", "git-push", "git-line"):
        assert rule in gate_run.FIXES


def test_outside_a_project_a_force_push_is_refused_and_leaves_no_state(tmp_path):
    """Milestone 31, group 7 ruling d1: was "nothing is checked". Every new guard runs with no gates.json."""
    folder = tmp_path / "loose"
    folder.mkdir()
    git(folder, "init", "-q")

    assert fire(shell(folder, "git push --force")) == 2
    assert not (folder / ".claude").exists()
    assert gate_core.find_project(folder) is None


# ---------- one shell command meets both shell guards (17a beside group 3's handoff guard) ----------

def test_a_shell_command_meets_the_git_guard_and_the_handoff_guard(repo, capsys):
    guards_on(repo)
    git_line(repo, "Git: branch, push")
    fire(shell(repo, "git push -f && rm handoffs/HANDOFF.md"))
    err = capsys.readouterr().err
    assert "force-push" in err
    assert "handoff-shell" in err


def loose_repo(tmp_path):
    """A git repo with no gates.json at or above it (like work-assistant)."""
    folder = tmp_path / "loose"
    folder.mkdir()
    git(folder, "init", "-q")
    return folder


def test_outside_a_project_no_git_line_tells_claude_to_ask_at_session_start(tmp_path, capsys):
    """Group 7 fix round: the push guard runs with no gates.json, so the ask must be handed there too."""
    folder = loose_repo(tmp_path)

    text = start(folder, capsys)

    assert "no Git: line" in text
    assert "`Git: main, no push` or `Git: branch, push`" in text
    assert "no test command" in text


def test_outside_a_project_a_git_line_means_no_ask_at_session_start(tmp_path, capsys):
    folder = loose_repo(tmp_path)
    git_line(folder, "Git: branch, push")

    text = start(folder, capsys)

    assert "no Git: line" not in text
    assert "no test command" in text


def test_outside_a_project_a_push_with_no_git_line_is_refused_and_says_to_ask(tmp_path, capsys):
    folder = loose_repo(tmp_path)

    assert fire(shell(folder, "git push")) == 2
    err = capsys.readouterr().err
    assert "no Git: line" in err
    assert "Ask the user to type the pick" in err
    assert "the user pushes" not in err


def test_in_a_project_a_push_with_no_git_line_says_to_ask(repo, capsys):
    guards_on(repo)

    assert fire(shell(repo, "git push")) == 2
    err = capsys.readouterr().err
    assert "Ask the user to type the pick" in err
    assert "the user pushes" not in err


def test_under_no_push_the_refusal_still_says_the_user_pushes(repo, capsys):
    guards_on(repo)
    git_line(repo, "Git: main, no push")

    assert fire(shell(repo, "git push")) == 2
    assert "the user pushes" in capsys.readouterr().err
