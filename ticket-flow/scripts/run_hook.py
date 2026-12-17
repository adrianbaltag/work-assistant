"""Finds the Work Assistant folder for the ticket-flow scripts (door.py, run_bring_in.py).

The ticket hook code is not in this plugin. It is work_repos_hooks.py in the Work Assistant folder, next to
settings.ini. door.py imports it from there, in its own Python: one Python start per hook event.

Where the folder is:
1. Around this plugin, when Claude Code reads the plugin in place (the plugin folder sits inside it).
2. Else in the pointer file ticket-flow-home.txt in Claude Code's folder. One line: the folder's path.
   check_setup.py writes it. Needed when Claude Code copied the plugin to its cache.

Folder not found = door.py says so once at session start, and the ticket half does nothing
(so no write is ever stopped by mistake). The gates and helpers halves still run.
"""
from pathlib import Path

HOOK_FILE = "work_repos_hooks.py"
POINTER = "ticket-flow-home.txt"
NOT_FOUND = ("ticket-flow cannot find the Work Assistant folder. Run check_setup.py in that folder. "
             "Until then the ticket hooks (ticket folders, milestones, the dashboard) do nothing; the project checks "
             "and the small helpers still run.")


def claude_folder(env):
    """Claude Code's own folder: ~/.claude, unless CLAUDE_CONFIG_DIR says another one."""
    other = (env.get("CLAUDE_CONFIG_DIR") or "").strip()
    return Path(other) if other else Path.home() / ".claude"


def find_home(plugin_root, claude):
    """The Work Assistant folder (the one that holds work_repos_hooks.py), or None."""
    around = Path(plugin_root).parent
    if (around / HOOK_FILE).is_file():
        return around
    try:
        lines = (Path(claude) / POINTER).read_text(encoding="utf-8-sig").split("\n")
    except (OSError, UnicodeDecodeError):
        return None
    written = lines[0].strip()
    if written and (Path(written) / HOOK_FILE).is_file():
        return Path(written)
    return None
