"""Shared test setup."""
import pytest


@pytest.fixture(autouse=True)
def claude_folder_in_tmp(tmp_path, monkeypatch):
    """Scripts that write to the Claude folder (~/.claude, or CLAUDE_CONFIG_DIR) write into tmp_path in tests,
    never the real one. A test that needs its own Claude folder sets CLAUDE_CONFIG_DIR again."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude-config-in-tests"))
