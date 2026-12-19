"""End to end: the plugin's door (scripts/door.py), started for real in its own Python, as Claude Code starts it.

The plugin is copied to a made-up cache folder (as on the Mac), a pointer file leads to a made-up Work Assistant
folder with copies of the files the hooks import (HOOK_FILES), and a made-up brain and repo stand in for the real
ones. Nothing here touches your real folders or the network.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent.parent
SCRIPTS = REPO / "ticket-flow" / "scripts"
# The app files the hooks import, copied into the made-up Work Assistant folder. A module missing here breaks every
# test below with "no module" (retro 2026-12-06): the first test guards this list.
HOOK_FILES = ("brain_projects.py", "notes.py", "second_brain.py", "todos.py")
SECRET = "the vendor login: password: Summer2026!"


def repo_imports(file):
    """The modules this file imports (at the top or inside a function) that are files in the repo folder."""
    names = re.findall(r"^\s*(?:import|from) +(\w+)", Path(file).read_text(encoding="utf-8"), flags=re.M)
    return {f"{name}.py" for name in names if (REPO / f"{name}.py").is_file()}


def test_every_repo_module_the_hooks_import_is_copied():
    """Followed through every copied file: a module imported by brain_projects.py counts too."""
    needed, todo = set(), [*repo_imports(SCRIPTS / "door.py"), *repo_imports(SCRIPTS / "session_start.py"),
                           *repo_imports(SCRIPTS / "guards.py")]
    while todo:
        file = todo.pop()
        if file not in needed:
            needed.add(file)
            todo += repo_imports(REPO / file)
    assert needed <= set(HOOK_FILES), f"add to HOOK_FILES: {sorted(needed - set(HOOK_FILES))}"


def git(folder, *args):
    subprocess.run(["git", *args], cwd=folder, check=True, capture_output=True, text=True)


@pytest.fixture
def box(tmp_path):
    """(the door in the copied plugin, environment for it, the made-up repo, the made-up brain)."""
    plugin = tmp_path / "cache" / "ticket-flow"
    shutil.copytree(REPO / "ticket-flow", plugin, ignore=shutil.ignore_patterns("__pycache__"))
    home = tmp_path / "work-assistant"
    home.mkdir()
    for name in HOOK_FILES:
        shutil.copy(REPO / name, home / name)
    brain, work_repos = tmp_path / "brain", tmp_path / "work_repos"
    project = brain / "projects" / "DEMO-42"
    project.mkdir(parents=True)
    (brain / "index.md").write_text("# Second brain: index\n\n## paths\nHolds: folders.\n"
                                    "- [Prod share](paths/prod.md): the Z: share\n", encoding="utf-8")
    repo = work_repos / "DEMO-42"
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    git(repo, "-c", "user.email=t@example.com", "-c", "user.name=T", "commit", "-q", "--allow-empty", "-m", "first")
    (project / "overview.md").write_text("---\ntitle: Demo\n---\n\n## Goal\nA demo.\n", encoding="utf-8")
    (project / "handoff.md").write_text("# DEMO-42: handoff\n\n## Now working on\nM1 — read the file\n\n"
                                        "## Next up\nM2 — mail it\n\n## Last update\n- 2026-12-18 — plan approved\n",
                                        encoding="utf-8")
    (home / "settings.ini").write_text(f"brain_folder={brain}\nwork_repos_folder={work_repos}\n", encoding="utf-8")
    claude = tmp_path / "claude"
    claude.mkdir()
    (claude / "ticket-flow-home.txt").write_text(str(home), encoding="utf-8")
    env = {key: value for key, value in os.environ.items() if key != "CLAUDE_PROJECT_DIR"}
    return plugin / "scripts" / "door.py", {**env, "CLAUDE_CONFIG_DIR": str(claude)}, repo, brain


def hook(box, event):
    script, env, _, _ = box
    return subprocess.run([sys.executable, str(script)], input=json.dumps(event), env=env,
                          capture_output=True, text=True, timeout=30)


def test_session_start_from_a_cache_copy_hands_the_brain_and_the_project(box):
    _, _, repo, _ = box
    done = hook(box, {"hook_event_name": "SessionStart", "cwd": str(repo), "source": "startup"})
    assert done.returncode == 0 and done.stderr == ""
    text = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert "- [Prod share](paths/prod.md): the Z: share" in text
    assert "Now working on: M1 — read the file" in text


def test_the_guards_refuse_a_force_push_and_a_secret_in_the_brain(box):
    _, _, repo, brain = box
    push = hook(box, {"hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": str(repo),
                      "tool_input": {"command": "git push --force"}})
    assert json.loads(push.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    write = hook(box, {"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": str(repo),
                       "tool_input": {"file_path": str(brain / "apis" / "x.md"), "content": SECRET}})
    assert json.loads(write.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    fine = hook(box, {"hook_event_name": "PreToolUse", "tool_name": "Write", "cwd": str(repo),
                      "tool_input": {"file_path": str(repo / "app.py"), "content": "print(1)\n"}})
    assert (fine.returncode, fine.stdout, fine.stderr) == (0, "", "")


def test_without_the_pointer_file_the_user_is_told_and_only_the_git_guards_run(box):
    _, env, repo, brain = box
    (Path(env["CLAUDE_CONFIG_DIR"]) / "ticket-flow-home.txt").unlink()
    start = hook(box, {"hook_event_name": "SessionStart", "cwd": str(repo), "source": "startup"})
    assert start.returncode == 0 and "check_setup.py" in json.loads(start.stdout)["hookSpecificOutput"]["additionalContext"]
    push = hook(box, {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "git push -f"}})
    assert json.loads(push.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    write = hook(box, {"hook_event_name": "PreToolUse", "tool_name": "Write",
                       "tool_input": {"file_path": str(brain / "x.md"), "content": SECRET}})
    assert (write.returncode, write.stdout, write.stderr) == (0, "", "")
