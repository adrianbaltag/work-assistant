"""The project-summary's two helper checks, as the hooks saw them stop (setup rethink M24c, check 1).

    note(event)            the door, on SubagentStop: a summary-checker or summary-reader that stopped is recorded
    missing_since(when)    the helper checks with no stop after `when` (a time.time() value), in a fixed order

The records live in Claude Code's folder, state/helper-checks.json, so they work in every folder, repo or not.
brain_save.py story asks missing_since(<the drafts' last change>): a check that ran on an older draft does not count.
Only the last MAX_RECORDS stops are kept.
"""
import json
import logging
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))             # run_hook.py sits next to this file
import run_hook  # noqa: E402

log = logging.getLogger("helper_checks")

RECORDS = "helper-checks.json"
MAX_RECORDS = 50
HELPERS = {"summary-checker": "truth check", "summary-reader": "fresh reader test"}   # agent -> what he is told


def records_file():
    return run_hook.claude_folder(os.environ) / "state" / RECORDS


def read_records(file):
    """The saved stops. None there, or damaged (logged) = none."""
    if not file.is_file():
        return []
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        log.warning("The helper check records %s can't be read, so none count: %s", file, err)
        return []
    return [row for row in data if isinstance(row, dict)] if isinstance(data, list) else []


def helper_of(agent_type):
    """`ticket-flow:summary-reader` or `summary-reader` -> `summary-reader`; any other agent -> None."""
    name = str(agent_type or "").rsplit(":", 1)[-1]
    return name if name in HELPERS else None


def note(event):
    """Record a summary helper that stopped. Every other event and agent is left alone."""
    if event.get("hook_event_name") != "SubagentStop":
        return
    helper = helper_of(event.get("agent_type"))
    if helper is None:
        return
    file = records_file()
    rows = read_records(file)
    rows.append({"helper": helper, "when": time.time(), "session": event.get("session_id")})
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(f"{file.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(rows[-MAX_RECORDS:]), encoding="utf-8")
    os.replace(temporary, file)


def missing_since(when):
    """What he is told for each helper check that did not stop after `when`: [] = both ran."""
    rows = read_records(records_file())
    ran = {row.get("helper") for row in rows if isinstance(row.get("when"), (int, float)) and row["when"] > when}
    return [told for helper, told in HELPERS.items() if helper not in ran]
