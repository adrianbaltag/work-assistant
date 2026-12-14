"""Shared test setup: fake projects in real throwaway Git repos."""

import json
import logging
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ticket-flow" / "scripts" / "gates"))

import gate_core  # noqa: E402
import gates  # noqa: E402

from gate_helpers import CONFIG, commit_all, git, write  # noqa: E402,F401


@pytest.fixture
def repo(tmp_path):
    """A Git repo on main, with one commit and a gates.json."""
    root = tmp_path / "project"
    root.mkdir()
    git(root, "init", "-q", "-b", "main")
    git(root, "config", "user.email", "test@example.com")
    git(root, "config", "user.name", "Test")
    write(root, ".claude/gates.json", json.dumps(CONFIG))
    write(root, ".gitignore", ".claude/state/\n")
    write(root, "app.py", "VALUE = 1\n")
    commit_all(root, "first")
    return root


@pytest.fixture(autouse=True)
def private_shared_files(tmp_path, monkeypatch):
    """Never touch the real shared files in ~/.claude/state."""
    monkeypatch.setattr(gate_core, "ERROR_LOG", tmp_path / "errors.log")
    monkeypatch.setattr(gate_core, "SKILL_FOLDER", tmp_path / "skills")
    monkeypatch.setattr(gates, "ERROR_LOG", tmp_path / "crashes.log")


@pytest.fixture(autouse=True)
def claude_home(tmp_path_factory, monkeypatch):
    """A made-up Claude folder: with no project, it stands in (milestone 31), and must never be the real ~/.claude.

    A folder of its own, because some tests check that nothing else is in tmp_path.
    """
    folder = tmp_path_factory.mktemp("claude-folder")
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


@pytest.fixture(autouse=True)
def private_git_settings(tmp_path_factory, monkeypatch):
    """Ignore this Mac's own Git settings, such as its global ignore list, so every machine sees the same repos.

    They get a folder of their own, because some tests check that nothing else is in tmp_path.
    """
    settings = tmp_path_factory.mktemp("git-settings")
    (settings / "gitconfig").write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings / "gitconfig"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(settings))
    return settings


@pytest.fixture(autouse=True)
def no_claude_session(monkeypatch):
    """Run as if outside Claude Code: the tests may be run from a Claude session, which sets these."""
    monkeypatch.delenv("CLAUDE_PROJECT_DIR", raising=False)
    monkeypatch.delenv("CLAUDECODE", raising=False)


@pytest.fixture(autouse=True)
def restore_root_logger():
    """Put the root logger back after each test, so tests can't affect each other."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    for handler in root.handlers:
        if handler not in handlers:
            handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)
