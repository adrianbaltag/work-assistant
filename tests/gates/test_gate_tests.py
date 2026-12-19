"""Milestone 17b: the test guards. No deleted test file, and the test command. A commit runs no e2e tests (0.3.7).

Each one refuses unless gates.json says "new_guards": "off" (31), there logs WOULD-BLOCK. Claude running set_test_command.py
is refused everywhere. The e2e folder is a tiny made-up pytest folder in tmp_path: no network.
"""

import io
import json
import sys

import pytest

import gate_core
import gate_git
import gate_run
import gates
from gate_helpers import commit_all, git, write

PYTEST = f'"{sys.executable}" -m pytest -q -p no:cacheprovider'


def guards_on(repo, **more):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on", **more}), encoding="utf-8")


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def shell(folder, command, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(folder), "tool_name": "Bash",
            "tool_input": {"command": command}}


def e2e_test(repo, passes=True, sleep=0):
    body = f"import time\n\n\ndef test_main_path():\n    time.sleep({sleep})\n    assert {passes}\n"
    write(repo, "tests/e2e/test_main.py", body)


@pytest.fixture
def e2e_repo(repo):
    """The repo with a real pytest command and a committed e2e folder."""
    guards_on(repo, test_command=PYTEST)
    e2e_test(repo)
    commit_all(repo, "e2e")
    return repo


def stage_code(repo):
    write(repo, "app.py", "VALUE = 2\n")
    git(repo, "add", "app.py")


# ---------- e2e before a commit ----------

def test_a_red_e2e_folder_no_longer_stops_the_commit(e2e_repo):
    """e2e runs only before shipping, by hand: Claude's commit never runs it (ticket-flow 0.3.7)."""
    e2e_test(e2e_repo, passes=False)
    stage_code(e2e_repo)

    assert fire(shell(e2e_repo, 'git commit -m "save"')) == 0
    assert "e2e" not in log_of(e2e_repo)


def test_the_test_command_is_given_the_e2e_folder():
    assert gate_git.gate_proof.command_for("pytest -q", ["tests/e2e"], windows=False) == ["pytest", "-q", "tests/e2e"]


# ---------- a deleted test file ----------

@pytest.mark.parametrize("command", [
    "rm tests/test_app.py", "rm -f tests/test_app.py", "rm -r tests", "rm -rf tests/", "git rm tests/test_app.py",
    "git rm -r tests", "del tests\\test_app.py", "erase tests/test_app.py", "Remove-Item tests/test_app.py",
    "Remove-Item -Recurse tests", "ri tests/test_app.py", "cd sub && rm ../tests/test_app.py", "git -C sub rm ../tests/test_app.py",
])
def test_each_delete_form_of_a_test_file_is_refused(repo, command, capsys):
    guards_on(repo)
    write(repo, "tests/test_app.py", "def test_x():\n    assert True\n")
    (repo / "sub").mkdir()

    assert fire(shell(repo, command)) == 2
    assert "test-delete" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["rm notes.md", "rm -r build", "mv tests/test_app.py tests/test_old.py",
                                     "git mv tests/test_app.py tests/test_old.py", 'echo "rm tests/test_app.py"'])
def test_other_deletes_and_moves_are_allowed(repo, command):
    guards_on(repo)
    write(repo, "tests/test_app.py", "def test_x():\n    assert True\n")
    write(repo, "notes.md", "x\n")
    (repo / "build").mkdir()

    assert fire(shell(repo, command)) == 0
    assert "test-delete" not in log_of(repo)


def test_a_staged_test_deletion_refuses_claudes_commit(repo, capsys):
    guards_on(repo)
    write(repo, "tests/test_app.py", "def test_x():\n    assert True\n")
    commit_all(repo, "test")
    git(repo, "rm", "-q", "tests/test_app.py")

    assert fire(shell(repo, 'git commit -m "drop"')) == 2
    assert "test-delete" in capsys.readouterr().err


@pytest.mark.parametrize("command", [
    'git -C sub rm ../tests/test_app.py && git commit -m "drop"',
    'git add tests/test_app.py && git commit -m "drop"',
    'git commit tests/test_app.py -m "drop"',
])
def test_a_joined_test_deletion_and_commit_is_refused(repo, command, capsys):
    """`git -C` moves where git rm starts, and a deleted file named by `git add` or `git commit` is staged by it."""
    guards_on(repo)
    write(repo, "tests/test_app.py", "def test_x():\n    assert True\n")
    commit_all(repo, "test")
    (repo / "sub").mkdir()
    if "git rm" not in command:
        (repo / "tests" / "test_app.py").unlink()

    assert fire(shell(repo, command)) == 2
    assert "the commit deletes a test file" in capsys.readouterr().err


def test_a_delete_only_logs_where_the_project_turns_them_off(repo):
    guards_off(repo)
    write(repo, "tests/test_app.py", "def test_x():\n    assert True\n")

    assert fire(shell(repo, "rm tests/test_app.py")) == 0
    assert "WOULD-BLOCK test-delete" in log_of(repo)


def test_his_own_commit_of_a_test_deletion_only_logs(repo, monkeypatch):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "mode": "block", "new_guards": "on"}),
                    encoding="utf-8")
    write(repo, "tests/test_app.py", "def test_x():\n    assert True\n")
    commit_all(repo, "test")
    git(repo, "rm", "-q", "tests/test_app.py")
    monkeypatch.chdir(repo)
    monkeypatch.setenv("CLAUDECODE", "1")

    refused = gate_run.run_commit()

    assert not any(rule == "test-delete" for rule, _ in refused)
    assert "WOULD-BLOCK test-delete" in log_of(repo)


# ---------- the test command ----------

@pytest.mark.parametrize("command", [
    'python ticket-flow/scripts/set_test_command.py "pytest -q"',
    'python3 /x/scripts/set_test_command.py "pytest"', 'py C:/x/set_test_command.py "pytest"',
    'cd /x && python set_test_command.py "pytest"',
])
def test_claude_running_set_test_command_is_refused_in_a_project_without_the_switch(repo, command, capsys):
    assert fire(shell(repo, command)) == 2
    assert "test-command" in capsys.readouterr().err


def test_claude_running_set_test_command_is_refused_outside_a_project(tmp_path, capsys):
    folder = tmp_path / "loose"
    folder.mkdir()

    assert fire(shell(folder, 'python set_test_command.py "pytest"')) == 2
    assert "test-command" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["cat ticket-flow/scripts/set_test_command.py", "grep -n x set_test_command.py",
                                     "python -m pytest tests/test_set_test_command.py"])
def test_reading_or_testing_the_script_is_allowed(repo, command):
    assert fire(shell(repo, command)) == 0


@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit"])
def test_a_gates_json_edit_is_refused(repo, tool, capsys):
    guards_on(repo)
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": tool,
             "tool_input": {"file_path": str(repo / ".claude" / "gates.json"), "content": "{}",
                            "old_string": "a", "new_string": "b", "edits": []}}

    assert fire(event) == 2
    assert "gates-file" in capsys.readouterr().err


def test_a_gates_json_edit_only_logs_where_the_project_turns_them_off(repo):
    guards_off(repo)
    event = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Write",
             "tool_input": {"file_path": str(repo / ".claude" / "gates.json"), "content": "{}"}}

    assert fire(event) == 0
    assert "WOULD-BLOCK gates-file" in log_of(repo)


def start(folder, capsys):
    fire({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(folder), "source": "startup"})
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out else ""


def test_an_empty_test_command_gets_the_one_command_text_at_session_start(repo, capsys):
    guards_on(repo, test_command="")

    text = start(repo, capsys)

    assert "This project has no test command." in text
    assert "give the user ONE command to type" in text
    assert f'python "{gate_git.SET_SCRIPT}" "<command>"' in text


def test_a_set_test_command_means_no_text(repo, capsys):
    guards_on(repo)

    assert "no test command" not in start(repo, capsys)


def test_where_the_project_turns_them_off_the_text_is_only_logged(repo, capsys):
    guards_off(repo)
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "test_command": ""}), encoding="utf-8")

    assert "no test command" not in start(repo, capsys)
    assert "would hand" in log_of(repo) and "test-command" in log_of(repo)


def plain_git_repo(tmp_path):
    folder = tmp_path / "plain"
    folder.mkdir()
    git(folder, "init", "-q")
    return folder


def test_a_git_repo_with_no_gates_json_gets_the_text(tmp_path, capsys):
    """Milestone 31 turned this on for good; final review 13 removed the switch that never changed."""
    assert "This project has no test command." in start(plain_git_repo(tmp_path), capsys)


def test_the_guards_everywhere_switch_is_gone():
    """Final review 13: GUARDS_EVERYWHERE was always True, so its branch in gate_git could never be false."""
    assert not hasattr(gate_core, "GUARDS_EVERYWHERE")


def test_a_folder_outside_git_gets_nothing(tmp_path, capsys):
    folder = tmp_path / "loose"
    folder.mkdir()

    assert start(folder, capsys) == ""


def test_every_new_rule_has_its_fix_line():
    for rule in ("test-delete", "test-command", "gates-file"):
        assert rule in gate_run.FIXES


def test_the_no_test_command_text_quotes_the_script_path():
    """Final review 8: an unquoted path breaks with a space in the user name (C:\\Users\\Jane Doe\\...)."""
    assert f'`python "{gate_git.SET_SCRIPT}" "<command>"`' in gate_git.NO_TEST_COMMAND_TEXT
