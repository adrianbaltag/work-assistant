"""Which laptop (setup rethink M18b): machine=work or machine=personal in the Work Assistant's settings.ini.
Missing, or any other value, counts as work; another value also logs one FLAG line.

Three guards hang on it:
1. Logging, personal only: a .py file whose text after the edit imports another logging package is refused
   (code-work.md "Logging": the standard logging library only). At work the team's logging wins.
2. The logging text, once per session at the first .py write: the personal or the work one (gate_late).
3. No plugin edits at work: a file tool on a file inside a ticket-flow plugin folder (the clone, any cache copy).
   Goes by the project the session started in, as the brain guards do (gate_run.outside_guards).

Skips: logging = files that are not .py, exempt globs, Bash; plugin guard = files outside a ticket-flow plugin
folder, Bash, a session started outside any project.
"""

import json
import re
from pathlib import Path

import gate_core
import gate_edit
import gate_late
import gate_milestones

SETTING = "machine"
LAPTOPS = ("work", "personal")
DEFAULT = "work"
OTHER_LOGGING = ("loguru", "structlog", "logbook", "logzero", "eliot")
IMPORT = re.compile(rf"^\s*(?:import|from)\s+({'|'.join(OTHER_LOGGING)})\b", re.M)
TEXTS = gate_edit.PLUGIN_ROOT / "skills" / "build-milestone"
LOGGING_TEXTS = {"personal": TEXTS / "at-python-personal.md", "work": TEXTS / "at-python-work.md"}
PLUGIN_NAME = "ticket-flow"
PLUGIN_FILE = Path(".claude-plugin") / "plugin.json"


def machine(root, session_id):
    """work or personal, from machine= in settings.ini. Missing or unreadable = work."""
    home = gate_edit.work_assistant_folder()
    settings = home / "settings.ini" if home else None
    try:
        lines = settings.read_text(encoding="utf-8-sig").splitlines() if settings else []
    except FileNotFoundError:
        lines = []
    except (OSError, UnicodeDecodeError) as err:
        gate_core.log_problem(root, "machine= not read, so work counts: %s can't be read (save it as UTF-8): %s",
                              settings, err)
        lines = []
    for line in lines:
        key, _, value = line.partition("=")
        if key.strip() == SETTING:
            laptop = value.strip().lower()
            if laptop in LAPTOPS:
                return laptop
            gate_core.finding(root, session_id, "FLAG", "machine",
                              f"settings.ini has {SETTING}={value.strip()}: it must be work or personal, so work counts")
            return DEFAULT
    return DEFAULT


def is_python(config, path):
    return Path(path).suffix.lower() == ".py" and not gate_edit.is_exempt(config, path)


def before_python_edit(root, config, session_id, path, event):
    """Personal: refuse a .py file that would import another logging package."""
    if not is_python(config, path) or machine(root, session_id) != "personal":
        return
    found = IMPORT.search(gate_milestones.text_after(root, event, path) or "")
    if found:
        gate_core.guard(root, session_id, "other-logging",
                        f"{path}: imports {found.group(1)}; this laptop uses only the standard logging library")


def after_python_edit(root, config, session_id, path):
    """The logging text for this laptop, once per session, after the first .py write."""
    if not is_python(config, path):
        return
    file = LOGGING_TEXTS[machine(root, session_id)]
    if file.name not in gate_core.read_notes(root, session_id).get(gate_late.NOTES_KEY, []):
        gate_late.hand(root, session_id, file.name, gate_late.read(root, session_id, file))


def plugin_folder(root, file_path):
    """The ticket-flow plugin folder this file sits in, or None. Walks up to a .claude-plugin/plugin.json.

    A manifest that can't be read counts as not ticket-flow, and the reason goes in root's gates.log."""
    for folder in Path(file_path).resolve().parents:
        manifest = folder / PLUGIN_FILE
        if manifest.is_file():
            try:
                name = json.loads(manifest.read_text(encoding="utf-8")).get("name")
            except (OSError, ValueError, AttributeError) as err:
                gate_core.log_problem(root, "plugin guard skipped %s: %s can't be read: %s", file_path, manifest, err)
                return None
            return folder if name == PLUGIN_NAME else None
    return None


def check_plugin_edit(root, session_id, event):
    """At work: a file tool on a file in a ticket-flow plugin folder is refused. root = the start folder's project."""
    tool_input = event.get("tool_input") or {}
    path = tool_input.get("file_path") or tool_input.get("notebook_path")
    if path and plugin_folder(root, path) and machine(root, session_id) == "work":
        gate_core.guard(root, session_id, "plugin-at-work", f"{path}: a ticket-flow plugin file, on the work laptop")
