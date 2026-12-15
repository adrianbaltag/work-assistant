"""Shared test setup.

The second brain (plugin 0.2.4) adds its index to every session start (in every folder since 0.2.16). The tests written before
it check the ticket's own words ("says nothing", "the message comes after the next step"), so for them the brain
stays out. Tests marked `real_brain` get the real one (tests/test_ticket_flow.py, section 0.2.4).
"""
import pytest

import work_repos_hooks as hooks


def pytest_configure(config):
    config.addinivalue_line("markers", "real_brain: session start adds the second brain (plugin 0.2.4)")
    config.addinivalue_line("markers", "startup_note: session start hands the start-up note first (setup rethink M15)")


@pytest.fixture(autouse=True)
def startup_note_off_unless_marked(request, monkeypatch):
    """The start-up note (M15) leads every start text. The tests written before it check the rest of that text word
    for word, so for them the note stays out. Tests marked `startup_note` get the real one (tests/test_startup_note.py)."""
    if request.node.get_closest_marker("startup_note") is None:
        monkeypatch.setattr(hooks, "start_note", lambda: "")


@pytest.fixture(autouse=True)
def brain_off_unless_marked(request, monkeypatch):
    if request.node.get_closest_marker("real_brain") is None:
        monkeypatch.setattr(hooks, "brain_context", lambda *_args, **_kwargs: "")
        monkeypatch.setattr(hooks, "me_context", lambda *_args, **_kwargs: "")


@pytest.fixture(autouse=True)
def claude_folder_in_tmp(tmp_path, monkeypatch):
    """Scripts that write to the Claude folder (~/.claude, or CLAUDE_CONFIG_DIR) write into tmp_path in tests,
    never the real one. A test that needs its own Claude folder sets CLAUDE_CONFIG_DIR again."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config-in-tests"))
