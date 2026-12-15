"""The gates half: the project checks. The ticket-flow door (../door.py) calls half() on each hook event, and
commit() for Git's pre-commit. main() runs one event alone, for a hook try or a test.

Watch mode only logs, to .claude/state/gates.log in the project. Block mode also refuses: before an edit,
at Stop, and on Claude's commits only. A bug never refuses anything: a crash refuses nothing.
In a folder with no .claude/gates.json every new guard runs, the old checks don't (milestone 31, group 7 ruling d1):
it is judged from its git top with the defaults, and the switch and log of the project the session started in, else
Claude's folder stands in, its log <Claude folder>/state/gates.log (gate_run.outside). The off switch is the door's (~/.claude/ticket-flow-OFF).

The check files load inside half() and commit(), so a broken one can't get past that promise.
"""

import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

# The same rule as run_hook.claude_folder, written out: this file must load even when no other file does.
CLAUDE_FOLDER = Path(os.environ.get("CLAUDE_CONFIG_DIR", "").strip() or Path.home() / ".claude")
ERROR_LOG = CLAUDE_FOLDER / "state" / "gates-errors.log"
CRASH_LOG_BYTES = 1_000_000
REFUSED = 2  # Claude Code reads exit 2 as "refused" and shows stderr to Claude. Git stops on any exit but 0.


def note_crash():
    """Log a crash with the standard library alone, because the cause may be a broken check file.

    It doesn't use setup_logging.py for the same reason. A broken check crashes on every event, so the file rotates.
    """
    crash_logger = logging.getLogger("gates-crash")
    crash_logger.propagate = False
    try:
        ERROR_LOG.parent.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(ERROR_LOG, maxBytes=CRASH_LOG_BYTES, backupCount=1, encoding="utf-8")
    except OSError:
        return  # Nowhere left to say so, and the session must carry on.
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    crash_logger.addHandler(handler)
    crash_logger.exception("A hook crashed")
    crash_logger.removeHandler(handler)
    handler.close()


def half(event):
    """Run one event (Claude Code's JSON, already read). Returns the refusals block mode collected, else []."""
    try:
        import gate_run
        return gate_run.run(event)
    except Exception:
        note_crash()
        return []


def commit():
    """Git's pre-commit check, in the current folder. Returns the refusals, as half() does."""
    try:
        import gate_run
        return gate_run.run_commit()
    except Exception:
        note_crash()
        return []


def message(refusals):
    """What Claude reads when a check refuses: each reason and its fix."""
    import gate_run
    return gate_run.refusal_message(refusals)


def main(stdin=None, args=None):
    """Run one event alone, or the commit check for `pre-commit`. Returns 2 if block mode refused it, else 0."""
    try:
        if (sys.argv[1:] if args is None else args) == ["pre-commit"]:
            refusals = commit()
        else:
            try:
                event = json.load(stdin or sys.stdin)
            except ValueError:
                import gate_core
                gate_core.record_failure(None, "gates")
                return 0
            refusals = half(event)
        if not refusals:
            return 0
        sys.stderr.write(message(refusals))
        return REFUSED
    except Exception:
        note_crash()
        return 0


if __name__ == "__main__":
    sys.exit(main())
