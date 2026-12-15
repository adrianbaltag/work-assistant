"""Claude Code status line: model | folder | Git branch | context %, plus a NOT SAVED reminder.

Python standard library only (no bash, no jq), so the same script runs on the Mac and on Windows.
Claude Code sends the session's data as JSON on stdin and shows what this prints.

The reminder: a dot that switches bright / dim every second (with "refreshInterval": 1 in the
statusLine setting) and "NOT SAVED: type done". It shows while the session has no saved mark
(<claude folder>/state/saved/<session_id>, written when a close finishes, milestones 11 and 13)
and the flow is on: the start folder has a .claude/gates.json that does not say "new_guards": "off"
(milestone 31; group 3 plan, decision 2), or the session started outside a repo while the second brain
folder exists (milestone 13: `done` there asks to add the talk to the OPEN ITEMS). Outside a repo = no .git
at or above the start folder, and not a project folder inside work_repos (settings.ini of the Work Assistant folder).

Mac setting (~/.claude/settings.json):
  "statusLine": {"type": "command", "command": "python3 <clone>/ticket-flow/scripts/statusline.py",
                 "refreshInterval": 1}
Windows: the same, with "python" and the clone's path written with / (both READMEs).
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "gates"))
import gate_core  # noqa: E402  (it also puts this folder on the path, for run_hook)
import run_hook  # noqa: E402
from run_hook import claude_folder  # noqa: E402

RESET = "\033[0m"
BRANCH_COLOUR = "\033[35m"
GREEN, YELLOW, RED_BOLD = "\033[32m", "\033[33m", "\033[1;31m"
DOT_BRIGHT, DOT_DIM = "\033[1;31m●" + RESET, "\033[2;31m●" + RESET
REMINDER = RED_BOLD + "NOT SAVED: type done" + RESET
BAD_INPUT = "Status line: Claude Code's data could not be read. Restart Claude Code if this stays."
GIT_TIMEOUT = 2  # seconds; the line re-runs every second, so a slow Git must not hold it up


def folder_name(path):
    """The last part of a folder path, Mac or Windows style (the JSON may hold either)."""
    parts = [part for part in re.split(r"[\\/]", path) if part]
    return parts[-1] if parts else path


def branch_of(folder):
    """The folder's current Git branch, or "" (no Git, not a repo, detached, too slow)."""
    try:
        result = subprocess.run(["git", "-C", folder, "branch", "--show-current"],
                                capture_output=True, text=True, timeout=GIT_TIMEOUT)
    except (OSError, subprocess.SubprocessError):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def context_part(used):
    """Context % in today's colours: green under 60, yellow 60-79, red from 80 (the pause point)."""
    try:
        pct = int(float(used or 0))
    except (TypeError, ValueError):
        pct = 0
    if pct >= 80:
        return f"{RED_BOLD}{pct}% CONTEXT — PAUSE POINT{RESET}"
    if pct >= 60:
        return f"{YELLOW}{pct}% context{RESET}"
    return f"{GREEN}{pct}% context{RESET}"


def flow_on(start):
    """Is the new flow on where this session started? Yes in a project unless its gates.json says "off", or outside a repo."""
    if not start:
        return False
    root = gate_core.find_project(start)
    if root is not None and gate_core.new_guards_on(root):
        return True
    return outside_on(start)


def find_home():
    """The Work Assistant folder (it holds settings.ini), or None."""
    return run_hook.find_home(Path(__file__).resolve().parent.parent, claude_folder(os.environ))


def read_settings():
    """settings.ini's key=value lines, {} when it is missing or can't be read (the line must never fail)."""
    home = find_home()
    if home is None:
        return {}
    try:
        lines = (Path(home) / "settings.ini").read_text(encoding="utf-8-sig").splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    found = {}
    for text in lines:
        key, sign, value = text.partition("=")
        if sign and not key.strip().startswith("#"):
            found[key.strip()] = value.strip()
    return found


def outside_on(start):
    """Outside a repo, with the brain folder there: `done` closes the talk there (milestone 13)."""
    settings = read_settings()
    brain = settings.get("brain_folder", "")
    if not brain or not Path(brain).is_dir():
        return False
    here = Path(start)
    if any((folder / ".git").exists() for folder in [here, *here.parents]):
        return False
    work_repos = settings.get("work_repos_folder") or settings.get("work_jira_folder", "")   # its old name too
    if work_repos:
        try:
            inside = here.resolve().relative_to(Path(work_repos).resolve()).parts
        except ValueError:
            inside = ()
        if inside:                                   # a project folder (or below it) in work_repos: a repo
            return False
    return True


def is_saved(session_id):
    """Has this session's close finished? A missing session id can't be checked, so it counts as saved."""
    name = Path(str(session_id or "")).name  # the name only: a session id can't point outside the folder
    if not name or name in (".", ".."):
        return True
    return (claude_folder(os.environ) / "state" / "saved" / name).is_file()


def line(stdin_text, now):
    """The status line for this JSON. Bad JSON gives one plain line, never a crash."""
    try:
        data = json.loads(stdin_text)
        if not isinstance(data, dict):
            raise ValueError(f"expected one JSON object, got {type(data).__name__}")
    except ValueError:
        gate_core.record_failure(None, "status line (reading Claude Code's JSON)")
        return BAD_INPUT
    workspace = data.get("workspace") or {}
    folder = workspace.get("current_dir") or data.get("cwd") or "?"
    start = workspace.get("project_dir") or folder
    model = (data.get("model") or {}).get("display_name") or "?"
    branch = branch_of(folder) if folder != "?" else ""
    text = f"[{model}] 📁 {folder_name(folder)}"
    if branch:
        text += f" | {BRANCH_COLOUR}{branch}{RESET}"
    text += " | " + context_part((data.get("context_window") or {}).get("used_percentage"))
    if start != "?" and flow_on(start) and not is_saved(data.get("session_id")):
        dot = DOT_BRIGHT if int(now) % 2 == 0 else DOT_DIM
        text += f" | {dot} {REMINDER}"
    return text


def main():
    sys.stdout.reconfigure(encoding="utf-8")  # a Windows code page has no 📁 or ●
    sys.stdout.write(line(sys.stdin.read(), time.time()) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
