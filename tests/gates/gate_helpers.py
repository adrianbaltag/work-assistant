"""Helpers the gates tests share: fake projects in real throwaway Git repos."""

import subprocess
from pathlib import Path

CONFIG = {
    "test_command": "python -m pytest -q",
    "source_globs": ["*.py"],
    "test_globs": ["tests/*"],
    "exempt": ["scripts/*"],
    "tokens_file": "static/app.css",
}


def git(repo, *args):
    """Run git in repo, stop the test if it fails."""
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout


def write(repo, name, text):
    path = Path(repo) / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def commit_all(repo, message="save"):
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
