"""The one door: Claude Code runs this for every ticket-flow hook (redesign M4: four hooks, hooks/hooks.json).

    SessionStart              the session start text (session_start.py), as additionalContext
    PreToolUse Bash|PowerShell    guards.force_push, guards.adds_all, guards.secret_in_brain
    PreToolUse Write|Edit|MultiEdit|NotebookEdit    guards.secret_in_brain

A refusal is the "deny" answer, with each guard's one sentence that says what to do. Anything else: no answer.
A crash refuses nothing: it is logged in ~/.claude/state/ticket-flow-errors.log (CLAUDE_CONFIG_DIR moves it).
The Work Assistant folder (settings.ini, brain_projects.py, second_brain.py) is found by run_hook.find_home.
"""
import json
import logging
import os
import sys
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))                  # run_hook.py, guards.py and session_start.py sit next to this file
import guards  # noqa: E402
import run_hook  # noqa: E402

CRASH_LOG_NAME = "ticket-flow-errors.log"
CRASH_LOG_BYTES = 1_000_000
FIND = object()                                # main(home=FIND): look for the Work Assistant folder


def note_crash(claude, what):
    """Log what went wrong, with the traceback, using the standard library alone. Never raises."""
    crash_logger = logging.getLogger("ticket-flow-door")
    crash_logger.propagate = False
    try:
        folder = Path(claude) / "state"
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(folder / CRASH_LOG_NAME, maxBytes=CRASH_LOG_BYTES, backupCount=1,
                                      encoding="utf-8")
    except OSError:
        return                                  # nowhere left to say so, and the session must carry on
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    crash_logger.addHandler(handler)
    crash_logger.error("%s", what, exc_info=sys.exc_info()[0] is not None)
    crash_logger.removeHandler(handler)
    handler.close()


def read_event(stdin):
    """Claude Code's JSON, as UTF-8 even where Windows pipes use an old code page. Raises ValueError if it is bad."""
    raw = stdin.buffer.read().decode("utf-8") if hasattr(stdin, "buffer") else stdin.read()
    event = json.loads(raw or "{}")
    if not isinstance(event, dict):
        raise ValueError("the hook event is not a JSON object")
    return event


def brain_of(home):
    """The brain folder settings.ini names, or None (no Work Assistant folder, no setting: nothing to guard)."""
    if home is None:
        return None
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    import notes
    import second_brain
    try:
        settings = notes.load_settings(Path(home) / "settings.ini")
    except SystemExit:
        return None
    return second_brain.brain_folder(settings)[0]


def refusals(event, home):
    """The guards' sentences for this tool call, [] = allowed."""
    found = []
    if event.get("tool_name") in guards.SHELL_TOOLS:
        command = guards.shell_command(event)
        found += [guards.force_push(command), guards.adds_all(command)]
    if event.get("tool_name") in (*guards.SHELL_TOOLS, *guards.WRITE_TOOLS):
        found.append(guards.secret_in_brain(event, brain_of(home)))
    return [reason for reason in found if reason]


def start_text(event, home):
    if home is None:
        return f"Now: {datetime.now():%m/%d/%Y %H:%M}. {run_hook.NOT_FOUND}"
    import session_start
    return session_start.text(event.get("cwd") or os.getcwd(), home, datetime.now())    # stamped as New York time


def answer(event, home):
    """The JSON answer for this event, or None for no answer."""
    name = event.get("hook_event_name")
    if name == "SessionStart":
        return {"hookSpecificOutput": {"hookEventName": name, "additionalContext": start_text(event, home)}}
    if name == "PreToolUse":
        reasons = refusals(event, home)
        if reasons:
            return {"hookSpecificOutput": {"hookEventName": name, "permissionDecision": "deny",
                                           "permissionDecisionReason": " ".join(reasons)}}
    return None


def main(argv=None, stdin=None, env=None, plugin_root=None, home=FIND, out=None, err=None):
    """Returns the exit code for Claude Code: always 0 (a refusal is the JSON answer). Tests pass home and the rest."""
    env = os.environ if env is None else env
    out = out or sys.stdout
    claude = run_hook.claude_folder(env)
    try:
        event = read_event(stdin or sys.stdin)
    except (ValueError, OSError):
        note_crash(claude, "the hook event could not be read")
        return 0
    try:
        if home is FIND:
            home = run_hook.find_home(plugin_root or HERE.parent, claude)
        reply = answer(event, home)
    except Exception:                           # a bug in a hook never blocks Claude
        note_crash(claude, f"the {event.get('hook_event_name')} hook crashed")
        return 0
    if reply:
        out.write(json.dumps(reply))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main())
