"""The ticket-flow plugin's hooks: hooks/hooks.json, the door (scripts/door.py) and its folder finder (run_hook.py).

The hook code itself stays in the Work Assistant folder (brain_projects.py marks it). The plugin may be read in
place (the door sits inside that folder) or copied to Claude Code's cache (it does not), so run_hook.py
has to find the folder both ways. Folders are fake (tmp_path); nothing is started for real here.
The door's own rules (the four hooks, the guards, a crash refuses nothing) are in tests/test_hooks.py.
"""
import importlib.util
from pathlib import Path

import pytest

import check_setup

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "ticket-flow"


def load_script(name):
    """Import a plugin script from its file (it is not on the import path: Claude Code runs it as a script)."""
    spec = importlib.util.spec_from_file_location(name, PLUGIN / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


starter = load_script("run_hook")


def fake_home(tmp_path):
    """A made-up Work Assistant folder: only the hook file."""
    home = tmp_path / "work-assistant"
    home.mkdir()
    (home / "brain_projects.py").write_text("# the hooks\n", encoding="utf-8")
    return home


def copied_plugin(tmp_path):
    """The plugin as Claude Code copies it to its cache: no Work Assistant folder around it."""
    root = tmp_path / "cache" / "work-assistant" / "ticket-flow" / "0.1.0"
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    return root


def pointer(tmp_path, text):
    claude = tmp_path / "claude"
    claude.mkdir(exist_ok=True)
    (claude / starter.POINTER).write_text(text, encoding="utf-8")
    return claude


# ---------- hooks.json and the README ----------

def test_the_readme_does_not_promise_a_hook_when_the_session_closes():
    readme = (REPO / "README.md").read_text(encoding="utf-8")
    (row,) = [line for line in readme.splitlines() if line.startswith("| You close the session |")]
    assert "A hook" not in row


def test_the_install_test_leftovers_are_gone():
    assert not (PLUGIN / "skills" / "hello").exists()
    assert not (PLUGIN / "scripts" / "hello_hook.py").exists()


# ---------- the starter: find the Work Assistant folder ----------

def test_read_in_place_the_folder_is_the_one_around_the_plugin(tmp_path):
    assert starter.find_home(PLUGIN, tmp_path / "no-claude-folder") == REPO


def test_copied_to_the_cache_the_folder_comes_from_the_pointer_file(tmp_path):
    home = fake_home(tmp_path)
    claude = pointer(tmp_path, f"{home}\n")
    assert starter.find_home(copied_plugin(tmp_path), claude) == home


@pytest.mark.parametrize("text", ["", "\n", "{nowhere}", "{no_hooks}"])
def test_no_pointer_or_one_that_leads_nowhere_means_not_found(tmp_path, text):
    (tmp_path / "empty").mkdir()
    text = text.format(nowhere=tmp_path / "gone", no_hooks=tmp_path / "empty")
    assert starter.find_home(copied_plugin(tmp_path), pointer(tmp_path, text)) is None
    assert starter.find_home(copied_plugin(tmp_path), tmp_path / "no-claude-folder") is None


def test_the_starter_and_check_setup_agree_on_the_pointer_file(tmp_path):
    """check_setup.py writes it, the starter reads it: same folder rule, same file name."""
    assert starter.POINTER == check_setup.POINTER
    for env in ({}, {"CLAUDE_CONFIG_DIR": str(tmp_path / "other")}, {"CLAUDE_CONFIG_DIR": "  "}):
        assert starter.claude_folder(env) == check_setup.claude_folder(env)
    assert starter.claude_folder({"CLAUDE_CONFIG_DIR": str(tmp_path / "other")}) == tmp_path / "other"
    assert starter.claude_folder({}) == Path.home() / ".claude"
