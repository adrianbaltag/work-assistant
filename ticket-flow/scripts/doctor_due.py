"""doctor_due.py - reminds him when the next setup checkup (/doctor) is due. It never runs /doctor and never
changes the setup: it reads the setup and writes only its own small state file.

    python3 doctor_due.py check    at SessionStart (the door runs it): one line when a checkup is due, once a day
    python3 doctor_due.py done     after the /doctor reports are saved: records today and the setup's fingerprint
    python3 doctor_due.py diff     the newest report in doctor-reports/ against the one before: only the new lines

Due = more than 30 days since `done`, or the setup changed since then (no `done` yet = due).
The fingerprint: the skill folders, the hook files, the plugin list and the settings file in Claude Code's folder,
each with its last-changed time.
Reports: Claude Code's folder, doctor-reports/, one dated file per checkup (YYYY-MM-DD.md). State:
state/doctor-due.json there. Runs in every folder, ticket folders too (one flow everywhere).
The checkup itself is report only: it never suggests removing a safety rule, a deny rule or a gate.
"""
import datetime
import json
import logging
import os
import sys
from pathlib import Path

log = logging.getLogger("doctor_due")

STATE_NAME = "doctor-due.json"
REPORTS = "doctor-reports"
DUE_DAYS = 30
SHOWN_CHANGES = 3
PREFIX = "Setup checkup is due: run /doctor"


def claude_folder(env=os.environ):
    return Path((env.get("CLAUDE_CONFIG_DIR") or "").strip() or Path.home() / ".claude")


def state_file(claude):
    return Path(claude) / "state" / STATE_NAME


def read_state(claude):
    """The saved state, or {} when there is none or it can't be read (= a fresh start, so a checkup is due)."""
    try:
        state = json.loads(state_file(claude).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        log.warning("The doctor state file could not be read, starting fresh: %s", error)
        return {}
    return state if isinstance(state, dict) else {}


def save_state(claude, state):
    """Returns False when the state can't be written (logged)."""
    path = state_file(claude)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError as error:
        log.warning("The doctor state file could not be written: %s", error)
        return False
    return True


def fingerprint(claude):
    """{part of the setup: its last-changed time} for the skill folders, hook files, plugin list and settings."""
    claude = Path(claude)
    parts = []
    for folder in ("skills", "hooks"):
        if (claude / folder).is_dir():
            parts += [path for path in (claude / folder).iterdir() if not path.name.startswith(".")]
    parts += [claude / "settings.json", claude / "plugins" / "installed_plugins.json"]
    found = {}
    for path in parts:
        try:
            found[path.relative_to(claude).as_posix()] = int(path.stat().st_mtime)
        except OSError:
            continue                            # not there: simply not part of this setup
    return found


def what_changed(old, new):
    """The changed parts as short words, at most SHOWN_CHANGES of them named."""
    names = sorted(name for name in set(old) | set(new) if old.get(name) != new.get(name))
    words = [f"{'new' if name not in old else 'gone' if name not in new else 'changed'}: {name}" for name in names]
    more = len(words) - SHOWN_CHANGES
    return ", ".join(words[:SHOWN_CHANGES]) + (f" and {more} more" if more > 0 else "")


def us_date(iso):
    return datetime.date.fromisoformat(iso).strftime("%m/%d/%Y")


def reason_due(state, now_print, today):
    """Why a checkup is due, or None."""
    last = state.get("last_done")
    if not last:
        return "no checkup yet"
    if (today - datetime.date.fromisoformat(last)).days > DUE_DAYS:
        return "30 days"
    if state.get("fingerprint") != now_print:
        return "the setup changed (" + what_changed(state.get("fingerprint") or {}, now_print) + ")"
    return None


def check(claude, today=None):
    """The reminder line, or None. Shown at most once a day."""
    today = today or datetime.date.today()
    state = read_state(claude)
    if state.get("last_reminded") == today.isoformat():
        return None
    reason = reason_due(state, fingerprint(claude), today)
    if reason is None:
        return None
    state["last_reminded"] = today.isoformat()
    if not save_state(claude, state):           # it could not remember showing it: stay quiet, not every session
        return None
    last = us_date(state["last_done"]) if state.get("last_done") else "never"
    return f"{PREFIX} (last one: {last}, reason: {reason})"


def done(claude, today=None):
    today = today or datetime.date.today()
    state = read_state(claude)
    state.update(last_done=today.isoformat(), fingerprint=fingerprint(claude))
    if not save_state(claude, state):
        return f"Not recorded: {state_file(claude)} could not be written; check you can open that folder, then run done again."
    log.info("Setup checkup recorded for %s", today.isoformat())
    return f"Checkup recorded: {us_date(today.isoformat())}. The next one is due in 30 days or when the setup changes."


def diff(claude):
    """The lines of the newest report that the one before did not have."""
    folder = Path(claude) / REPORTS
    reports = sorted(folder.glob("*.md")) if folder.is_dir() else []
    if len(reports) < 2:
        return ["Fewer than 2 reports in doctor-reports/: nothing to compare."]
    before = set(reports[-2].read_text(encoding="utf-8").splitlines())
    return [line for line in reports[-1].read_text(encoding="utf-8").splitlines() if line.strip() and line not in before]


def session_start(claude, today=None):
    """What the door hands at SessionStart: a message for him, or None."""
    line = check(claude, today)
    return {"systemMessage": line} if line else None


def main(argv=None, claude=None, today=None):
    argv = sys.argv[1:] if argv is None else argv
    claude = Path(claude) if claude else claude_folder()
    if argv == ["check"]:
        line = check(claude, today)
        if line:
            print(line)
    elif argv == ["done"]:
        print(done(claude, today))
    elif argv == ["diff"]:
        print("\n".join(diff(claude)) or "No new lines in the newest report.")
    else:
        sys.stderr.write("Use one of: check, done, diff (the top of doctor_due.py says what each does).\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
