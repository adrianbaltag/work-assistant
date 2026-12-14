"""set_test_command.py: the user's one command that writes test_command into .claude/gates.json (milestone 17b).

All folders are fake (tmp_path). Git's global settings are kept out, so every machine sees the same repos.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "ticket-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "gates"))

import gate_core  # noqa: E402
import set_test_command  # noqa: E402


@pytest.fixture(autouse=True)
def private_files(tmp_path, monkeypatch):
    monkeypatch.setattr(gate_core, "ERROR_LOG", tmp_path / "errors.log")
    (tmp_path / "gitconfig").write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "gitconfig"))


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "project"
    folder.mkdir()
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    return folder


def gates_of(folder):
    return json.loads((folder / ".claude" / "gates.json").read_text(encoding="utf-8"))


def test_a_new_file_gets_the_defaults_and_the_command(repo, capsys):
    assert set_test_command.main(["python -m pytest -q"], folder=repo) == 0

    assert gates_of(repo) == {**gate_core.DEFAULTS, "test_command": "python -m pytest -q"}
    assert "python -m pytest -q" in capsys.readouterr().out


def test_a_missing_claude_folder_is_made(repo):
    assert not (repo / ".claude").exists()

    set_test_command.main(["pytest"], folder=repo)

    assert (repo / ".claude" / "gates.json").is_file()


def test_the_other_keys_are_kept(repo):
    (repo / ".claude").mkdir()
    (repo / ".claude" / "gates.json").write_text(json.dumps({"mode": "block", "new_guards": "on",
                                                             "test_command": "old"}), encoding="utf-8")

    assert set_test_command.main(["pytest -x"], folder=repo) == 0

    assert gates_of(repo) == {"mode": "block", "new_guards": "on", "test_command": "pytest -x"}


def test_the_set_is_logged_in_gates_log(repo):
    set_test_command.main(["pytest"], folder=repo)

    assert "test-command" in (repo / ".claude" / "state" / "gates.log").read_text(encoding="utf-8")


def test_a_folder_outside_git_is_a_plain_error(tmp_path, capsys):
    folder = tmp_path / "loose"
    folder.mkdir()

    assert set_test_command.main(["pytest"], folder=folder) == 1

    err = capsys.readouterr().err
    assert "not in a Git repo" in err and "run this again" in err
    assert not (folder / ".claude").exists()


def test_a_gates_json_that_cannot_be_read_is_a_plain_error_and_is_left_alone(repo, capsys):
    (repo / ".claude").mkdir()
    (repo / ".claude" / "gates.json").write_text("{not json", encoding="utf-8")

    assert set_test_command.main(["pytest"], folder=repo) == 1

    assert "can't be read" in capsys.readouterr().err
    assert (repo / ".claude" / "gates.json").read_text(encoding="utf-8") == "{not json"


def test_a_gates_json_that_is_not_an_object_is_a_plain_error(repo, capsys):
    (repo / ".claude").mkdir()
    (repo / ".claude" / "gates.json").write_text("[1, 2]", encoding="utf-8")

    assert set_test_command.main(["pytest"], folder=repo) == 1
    assert "one JSON object" in capsys.readouterr().err


@pytest.mark.skipif(os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="read-only files work differently here")
def test_a_locked_file_is_a_plain_error(repo, capsys):
    (repo / ".claude").mkdir()
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({"mode": "watch"}), encoding="utf-8")
    file.chmod(0o444)
    try:
        assert set_test_command.main(["pytest"], folder=repo) == 1
    finally:
        file.chmod(0o644)

    err = capsys.readouterr().err
    assert "locked or read-only" in err and "run this again" in err
    assert json.loads(file.read_text(encoding="utf-8")) == {"mode": "watch"}


@pytest.mark.parametrize("args", [[], ["  "], ["a", "b"]])
def test_no_command_or_two_is_a_plain_error(repo, args, capsys):
    assert set_test_command.main(args, folder=repo) == 1

    assert "set_test_command.py \"" in capsys.readouterr().err
    assert not (repo / ".claude").exists()
