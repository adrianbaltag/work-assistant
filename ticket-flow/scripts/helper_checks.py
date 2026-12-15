"""The project-summary's two helper checks, as the hooks saw them stop (setup rethink M24c, check 1).

    note(event)                     the door: on SubagentStop a summary-checker or summary-reader that stopped is
                                    recorded; on PreToolUse of a `brain_save.py story` shell command, its session
    this_session()                  the session that ran the story command a moment ago, or None
    missing_since(when, session)    the helper checks with no stop in `session` after `when` (a time.time() value),
                                    in a fixed order

The records live in Claude Code's folder, state/helper-checks.json, so they work in every folder, repo or not.
brain_save.py runs as a shell command, so it cannot see its session: the hook that sees the command stamps it in
state/story-session.json just before it runs (M24 review d2, his answer: only this session's checks count).
brain_save.py story asks missing_since(<the drafts' last change>, this_session()): a check that ran on an older draft,
or in another window, does not count. Only the last MAX_RECORDS stops are kept.
"""
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))             # run_hook.py sits next to this file
import run_hook  # noqa: E402

log = logging.getLogger("helper_checks")

RECORDS = "helper-checks.json"
STAMP = "story-session.json"
STAMP_SECONDS = 300     # the stamp is written just before the command runs; older = from some earlier command
STORY_COMMAND = re.compile(r"brain_save\.py[\"']?\s+story(?![\w-])")
MAX_RECORDS = 50
HELPERS = {"summary-checker": "truth check", "summary-reader": "fresh reader test"}   # agent -> what he is told


def records_file():
    return run_hook.claude_folder(os.environ) / "state" / RECORDS


def stamp_file():
    return run_hook.claude_folder(os.environ) / "state" / STAMP


def read_json(file, what):
    """The file's JSON, or None when it is not there or damaged (logged)."""
    if not file.is_file():
        return None
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        log.warning("The %s %s can't be read, so it does not count: %s", what, file, err)
        return None


def write_json(file, data):
    """Written whole: a side file, then one swap (two hooks may write at once)."""
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(f"{file.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temporary, file)


def read_records(file):
    """The saved stops. None there, or damaged (logged) = none."""
    data = read_json(file, "helper check records")
    return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []


def helper_of(agent_type):
    """`ticket-flow:summary-reader` or `summary-reader` -> `summary-reader`; any other agent -> None."""
    name = str(agent_type or "").rsplit(":", 1)[-1]
    return name if name in HELPERS else None


def note(event):
    """Record a summary helper that stopped, or the session of a story command about to run. Every other event,
    agent and command is left alone."""
    name = event.get("hook_event_name")
    if name == "PreToolUse" and event.get("tool_name") == "Bash":
        command = (event.get("tool_input") or {}).get("command") or ""
        if STORY_COMMAND.search(str(command)) and event.get("session_id"):
            write_json(stamp_file(), {"session": event["session_id"], "when": time.time()})
        return
    if name != "SubagentStop":
        return
    helper = helper_of(event.get("agent_type"))
    if helper is None:
        return
    file = records_file()
    rows = read_records(file)
    rows.append({"helper": helper, "when": time.time(), "session": event.get("session_id")})
    write_json(file, rows[-MAX_RECORDS:])


def this_session():
    """The session whose story command the hook saw in the last STAMP_SECONDS, or None (none seen, old, damaged)."""
    data = read_json(stamp_file(), "story session stamp")
    if not isinstance(data, dict) or not isinstance(data.get("when"), (int, float)) or not data.get("session"):
        return None
    if time.time() - data["when"] > STAMP_SECONDS:
        log.warning("The story session stamp is %d seconds old, so it does not count", time.time() - data["when"])
        return None
    return data["session"]


def missing_since(when, session):
    """What he is told for each helper check that did not stop in `session` after `when`: [] = both ran."""
    rows = read_records(records_file())
    ran = {row.get("helper") for row in rows
           if isinstance(row.get("when"), (int, float)) and row["when"] > when and row.get("session") == session}
    return [told for helper, told in HELPERS.items() if helper not in ran]
