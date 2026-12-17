"""Tests for the shared parts: finding the project, config, log, session notes, Git helpers."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from gate_helpers import commit_all, git, write

import gate_core

EMPTY_NOTES = {"seen": {}, "reported": {}, "reviewing": {}, "reviewed": [], "blocked": []}


def read_log(root):
    return (root / ".claude" / "state" / "gates.log").read_text(encoding="utf-8")


# ---------- finding the project ----------

def test_finds_project_from_a_deep_folder(repo):
    deep = repo / "a" / "b"
    deep.mkdir(parents=True)

    assert gate_core.find_project(deep) == repo


def test_finds_project_from_a_file_that_does_not_exist_yet(repo):
    assert gate_core.find_project(repo / "new" / "file.py") == repo


def test_no_gates_file_means_no_project(tmp_path):
    assert gate_core.find_project(tmp_path) is None


def test_claude_setup_folder_is_exempt_even_with_a_gates_file(tmp_path):
    setup = tmp_path / ".claude"
    write(setup, ".claude/gates.json", "{}")

    assert gate_core.find_project(setup / "hooks", home=tmp_path) is None


def test_stops_walking_at_home(tmp_path):
    write(tmp_path, ".claude/gates.json", "{}")
    folder = tmp_path / "other"
    folder.mkdir()

    assert gate_core.find_project(folder, home=tmp_path) is None


# ---------- config ----------

def test_config_fills_in_defaults(tmp_path):
    write(tmp_path, ".claude/gates.json", json.dumps({"test_command": "make test"}))

    config = gate_core.load_config(tmp_path)

    assert config["test_command"] == "make test"
    assert config["source_globs"] == ["*.py"]
    assert config["tokens_file"] == ""


def test_new_guards_are_on_unless_the_project_says_off(tmp_path):
    """Milestone 31: the new guards run everywhere. Was: off unless "on" (GOAL L22, L129)."""
    write(tmp_path, ".claude/gates.json", "{}")

    assert gate_core.load_config(tmp_path)["new_guards"] == ""
    assert gate_core.new_guards_on(tmp_path) is True


def test_with_no_project_the_claude_folder_stands_in_with_the_defaults_and_its_own_log(claude_home):
    stand_in = gate_core.stand_in()

    assert stand_in == claude_home
    assert gate_core.load_config(stand_in) == gate_core.DEFAULTS
    assert gate_core.new_guards_on(stand_in) is True
    assert gate_core.project_log(stand_in) == claude_home / "state" / "gates.log"


@pytest.mark.parametrize("value, on", [("on", True), ("off", False)])
def test_new_guards_follow_the_project_switch(tmp_path, value, on):
    write(tmp_path, ".claude/gates.json", json.dumps({"new_guards": value}))

    assert gate_core.new_guards_on(tmp_path) is on


@pytest.mark.parametrize("value", ["yes", True, 1])
def test_a_new_guards_value_that_is_not_on_or_off_raises_a_clear_error(tmp_path, value):
    write(tmp_path, ".claude/gates.json", json.dumps({"new_guards": value}))

    with pytest.raises(gate_core.ConfigError, match="new_guards"):
        gate_core.load_config(tmp_path)


def test_new_guards_are_on_in_a_folder_with_no_gates_json(tmp_path):
    """Final review must-fix 1: no gates.json = the defaults, the new guards on (every work ticket has none)."""
    assert gate_core.new_guards_on(tmp_path) is True


def test_a_folder_with_no_gates_json_inside_a_project_follows_the_project_switch(tmp_path):
    write(tmp_path, ".claude/gates.json", json.dumps({"new_guards": "off"}))
    (tmp_path / "DEMO-1").mkdir()

    assert gate_core.new_guards_on(tmp_path / "DEMO-1") is False


@pytest.mark.parametrize("text", ["{not json", '{"new_guards": "yes"}'])
def test_new_guards_stay_off_when_the_config_cannot_be_used(tmp_path, text):
    """A broken gates.json must never turn a refusing guard on."""
    write(tmp_path, ".claude/gates.json", text)

    assert gate_core.new_guards_on(tmp_path) is False


def test_broken_config_raises_a_clear_error(tmp_path):
    write(tmp_path, ".claude/gates.json", "{not json")

    with pytest.raises(gate_core.ConfigError, match="gates.json"):
        gate_core.load_config(tmp_path)


def test_config_that_is_not_an_object_raises_a_clear_error(tmp_path):
    write(tmp_path, ".claude/gates.json", "[1, 2]")

    with pytest.raises(gate_core.ConfigError, match="gates.json"):
        gate_core.load_config(tmp_path)


@pytest.mark.parametrize("field, value", [
    ("exempt", "scripts/*"),
    ("test_globs", "tests/*"),
    ("source_globs", "*.py"),
    ("exempt", [1]),
    ("test_command", ["pytest"]),
    ("tokens_file", 5),
    ("base_branch", None),
])
def test_a_value_of_the_wrong_kind_raises_a_clear_error(tmp_path, field, value):
    write(tmp_path, ".claude/gates.json", json.dumps({field: value}))

    with pytest.raises(gate_core.ConfigError, match=field):
        gate_core.load_config(tmp_path)


@pytest.mark.parametrize("path, globs, expected", [
    ("app.py", ["*.py"], True),
    ("src/deep/app.py", ["*.py"], True),
    ("tests/deep/test_a.py", ["tests/*"], True),
    ("app.js", ["*.py"], False),
])
def test_matches(path, globs, expected):
    assert gate_core.matches(path, globs) is expected


def test_relative_path(repo):
    assert gate_core.relative(repo, repo / "src" / "a.py") == "src/a.py"


def test_relative_path_outside_the_project_is_none(repo, tmp_path):
    assert gate_core.relative(repo, tmp_path / "other.py") is None


# ---------- the log ----------

def test_finding_writes_one_line(repo):
    gate_core.finding(repo, "s1", "WOULD-BLOCK", "test-first", "app.py: no test file")

    assert "WOULD-BLOCK test-first app.py: no test file" in read_log(repo)


def test_repeat_in_one_session_adds_no_line_but_counts(repo):
    for _ in range(3):
        gate_core.finding(repo, "s1", "WOULD-BLOCK", "test-first", "app.py: no test file")

    assert read_log(repo).count("test-first") == 1
    assert list(gate_core.read_notes(repo, "s1")["seen"].values()) == [3]


def test_same_finding_in_a_new_session_logs_again(repo):
    gate_core.finding(repo, "s1", "FLAG", "ruff", "app.py:1")
    gate_core.finding(repo, "s2", "FLAG", "ruff", "app.py:1")

    assert read_log(repo).count("ruff") == 2


def test_log_handlers_do_not_write_to_the_terminal(repo, capsys):
    gate_core.finding(repo, "s1", "FLAG", "ruff", "app.py:1")

    assert capsys.readouterr().err == ""


def test_failure_goes_to_the_error_log_with_the_reason():
    try:
        raise ValueError("boom")
    except ValueError:
        gate_core.record_failure(None, "PreToolUse")

    text = gate_core.ERROR_LOG.read_text(encoding="utf-8")
    assert "PreToolUse" in text
    assert "boom" in text


def test_failure_in_a_project_goes_to_that_project_log(repo):
    try:
        raise ValueError("boom")
    except ValueError:
        gate_core.record_failure(repo, "PreToolUse")

    assert "boom" in read_log(repo)


# ---------- session notes ----------

def test_notes_start_empty(repo):
    assert gate_core.read_notes(repo, "s1") == EMPTY_NOTES


def test_notes_survive_a_save(repo):
    notes = gate_core.read_notes(repo, "s1")
    notes["seen"]["a"] = 2
    gate_core.save_notes(repo, "s1", notes)

    assert gate_core.read_notes(repo, "s1")["seen"] == {"a": 2}


def test_damaged_notes_start_again_and_log_why(repo):
    file = repo / ".claude" / "state" / "session-s1.json"
    file.parent.mkdir(parents=True)
    file.write_text("{broken", encoding="utf-8")

    assert gate_core.read_notes(repo, "s1") == EMPTY_NOTES
    assert "session-s1.json" in read_log(repo)


def test_notes_that_are_not_an_object_start_again_and_log_why(repo):
    file = repo / ".claude" / "state" / "session-s1.json"
    file.parent.mkdir(parents=True)
    file.write_text("[1, 2]", encoding="utf-8")

    assert gate_core.read_notes(repo, "s1") == EMPTY_NOTES
    assert "session-s1.json" in read_log(repo)


@pytest.mark.parametrize("bad", ["../evil", "a/b", "", None])
def test_odd_session_ids_cannot_leave_the_state_folder(repo, bad):
    gate_core.save_notes(repo, bad, {"seen": {}})

    assert sorted(p.name for p in (repo / ".claude" / "state").iterdir() if p.suffix == ".json") == [
        "session-unknown.json"]


# ---------- Git helpers ----------

def test_branch_name(repo):
    assert gate_core.branch(repo) == "main"


def test_base_branch_comes_from_config_first(repo):
    assert gate_core.base_branch(repo, {"base_branch": "trunk"}) == "trunk"


def test_base_branch_is_found(repo):
    assert gate_core.base_branch(repo, {"base_branch": ""}) == "main"


def test_base_branch_finds_master(tmp_path):
    git(tmp_path, "init", "-q", "-b", "master")
    git(tmp_path, "config", "user.email", "t@example.com")
    git(tmp_path, "config", "user.name", "T")
    write(tmp_path, "a.txt", "a")
    commit_all(tmp_path)

    assert gate_core.base_branch(tmp_path, {"base_branch": ""}) == "master"


def test_branch_files_include_commits_changes_and_new_files(repo):
    git(repo, "switch", "-q", "-c", "feat/x")
    write(repo, "committed.py", "A = 1\n")
    commit_all(repo)
    write(repo, "app.py", "VALUE = 2\n")
    write(repo, "brand_new.py", "B = 1\n")

    assert gate_core.branch_files(repo, {"base_branch": ""}) == {"committed.py", "app.py", "brand_new.py"}


def test_branch_files_skip_ignored_files(repo):
    write(repo, ".claude/state/gates.log", "x")

    assert gate_core.branch_files(repo, {"base_branch": ""}) == set()


def test_branch_files_outside_git_says_why(tmp_path):
    with pytest.raises(gate_core.GitError, match="not a git repository"):
        gate_core.branch_files(tmp_path, {"base_branch": ""})


def test_branch_files_leave_out_deleted_files(repo):
    write(repo, "tests/test_old.py", "def test_a():\n    assert True\n")
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/x")
    git(repo, "rm", "-q", "tests/test_old.py")
    commit_all(repo)

    assert gate_core.branch_files(repo, {"base_branch": ""}) == set()


def test_branch_files_are_relative_to_a_project_in_a_subfolder(repo):
    write(repo, "sub/.claude/gates.json", "{}")
    commit_all(repo)
    git(repo, "switch", "-q", "-c", "feat/x")
    write(repo, "sub/tests/test_a.py", "def test_a():\n    assert True\n")
    write(repo, "outside.py", "A = 1\n")
    commit_all(repo)

    assert gate_core.branch_files(repo / "sub", {"base_branch": ""}) == {"tests/test_a.py"}


def test_changed_lines_of_a_tracked_file(repo):
    write(repo, "app.py", "VALUE = 1\nNEW = 2\nOTHER = 3\n")

    assert gate_core.changed_lines(repo, "app.py") == {2, 3}


def test_changed_lines_of_a_replaced_line(repo):
    write(repo, "app.py", "VALUE = 9\n")

    assert gate_core.changed_lines(repo, "app.py") == {1}


def test_changed_lines_count_staged_changes(repo):
    write(repo, "app.py", "VALUE = 1\nNEW = 2\n")
    git(repo, "add", "app.py")

    assert gate_core.changed_lines(repo, "app.py") == {2}


def test_changed_lines_of_a_new_file_are_all_lines(repo):
    write(repo, "new.py", "A = 1\nB = 2\n")

    assert gate_core.changed_lines(repo, "new.py") == {1, 2}


def test_changed_lines_of_an_unchanged_file_is_empty(repo):
    assert gate_core.changed_lines(repo, "app.py") == set()


def test_git_failure_is_logged_with_the_reason(repo):
    assert gate_core.git_output(repo, "not-a-command") is None

    assert "not-a-command" in read_log(repo)


def test_git_yes_is_true_when_git_agrees(repo):
    assert gate_core.git_yes(repo, "ls-files", "--error-unmatch", "--", "app.py") is True


def test_git_no_is_a_plain_answer_and_logs_nothing(repo):
    assert gate_core.git_yes(repo, "ls-files", "--error-unmatch", "--", "missing.py") is False
    assert not (repo / ".claude" / "state" / "gates.log").exists()


def test_a_real_git_failure_is_not_a_plain_no(tmp_path):
    with pytest.raises(gate_core.GitError, match="not a git repository"):
        gate_core.git_yes(tmp_path, "ls-files", "--error-unmatch", "--", "app.py")


@pytest.mark.parametrize("problem", [OSError("no git"), subprocess.TimeoutExpired("git", 10)])
def test_git_that_cannot_run_or_hangs_is_not_a_plain_no(repo, monkeypatch, problem):
    def explode(*args, **kwargs):
        raise problem
    monkeypatch.setattr(gate_core.subprocess, "run", explode)

    with pytest.raises(gate_core.GitError):
        gate_core.git_yes(repo, "status")


def test_changed_lines_says_nothing_is_new_when_git_fails(repo, monkeypatch):
    def fail(*args):
        raise gate_core.GitError("git ls-files failed: broken", 128)
    monkeypatch.setattr(gate_core, "git_strict", fail)

    assert gate_core.changed_lines(repo, "app.py") == set()
    assert "git ls-files failed: broken" in read_log(repo)


def test_base_branch_passes_on_a_real_git_failure(repo, monkeypatch):
    def fail(*args):
        raise gate_core.GitError("git rev-parse failed: broken", 128)
    monkeypatch.setattr(gate_core, "git_strict", fail)

    with pytest.raises(gate_core.GitError, match="broken"):
        gate_core.base_branch(repo, {"base_branch": ""})


def test_branch_outside_git_is_logged(tmp_path):
    assert gate_core.branch(tmp_path) is None
    assert "not a git repository" in read_log(tmp_path)


@pytest.mark.parametrize("problem", [OSError("no git"), subprocess.TimeoutExpired("git", 10)])
def test_git_that_cannot_run_or_hangs_is_logged_and_returns_none(repo, monkeypatch, problem):
    def explode(*args, **kwargs):
        raise problem
    monkeypatch.setattr(gate_core.subprocess, "run", explode)

    assert gate_core.git_output(repo, "status") is None
    assert "git status failed" in read_log(repo)


@pytest.mark.parametrize("module, name", [("gate_core", "SKILL_FOLDER"), ("gate_core", "ERROR_LOG"),
                                          ("gates", "ERROR_LOG")])
def test_shared_files_follow_claude_config_dir(tmp_path, module, name):
    """The off switch follows CLAUDE_CONFIG_DIR, so the skill marks and error logs must too."""
    gates_folder = Path(gate_core.__file__).parent
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(tmp_path / "other")}
    code = f"import {module}; print({module}.{name})"
    done = subprocess.run([sys.executable, "-c", code], cwd=gates_folder, env=env,
                          capture_output=True, text=True, check=True)

    assert Path(done.stdout.strip()).parent.parent == tmp_path / "other"
