"""The one door: Claude Code runs this on every ticket-flow hook event, and Git before a commit (`door.py pre-commit`).

One Python start per event. It reads Claude Code's JSON once, then runs its halves in this same Python:
  1. the ticket half: work_repos_hooks.py in the Work Assistant folder (found by run_hook.find_home);
  2. the gates half: the project checks in gates/ next to this file;
  3. the helpers half: small_helpers.py next to this file (the /doctor reminder, skill runs, skill labels).
On a prompt it also hands the message to his_yes.py (a yes a script waits for).
On SubagentStop it hands a summary helper's stop to helper_checks.py, and before a shell command its session
(a `brain_save.py story` command needs it).
Each half runs inside its own try. A crash is logged (~/.claude/state/ticket-flow-errors.log), refuses nothing,
and the other halves still run.

The answers become ONE: texts for Claude are joined; a refusal from any half is one "deny" with every reason
(before an edit). A refusal at Stop is exit 2 with the reasons on stderr, as the gates did on their own.

Off switch: while ~/.claude/ticket-flow-OFF exists (CLAUDE_CONFIG_DIR moves it), the door does nothing at all.
"""
import contextlib
import io
import json
import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))                  # run_hook.py sits next to this file
import run_hook  # noqa: E402

GATES_FOLDER = HERE / "gates"
OFF_NAME = "ticket-flow-OFF"
CRASH_LOG_NAME = "ticket-flow-errors.log"
CRASH_LOG_BYTES = 1_000_000
REFUSED = 2            # Claude Code reads exit 2 as "refused" and shows stderr to Claude. Git stops on any exit but 0.
WORDS = {"SessionStart": "session-start", "UserPromptSubmit": "prompt", "Stop": "stop"}
GATE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit")        # the ticket gate, before a write
AFTER_EDIT_TOOLS = ("Write", "Edit", "MultiEdit")                  # the milestone check, after one
TEXT_LIMIT = 10_000     # Claude Code's limit for one hook event's text (setup rethink M11)
CUT_END = "\n... (cut here: this hook's text is at most 10,000 characters)"


def off_file(env):
    return run_hook.claude_folder(env) / OFF_NAME


def ticket_word(event):
    """Which ticket hook this event is (the word hooks.json used to pass), or None if the ticket half has none."""
    name, tool = event.get("hook_event_name"), event.get("tool_name")
    if name == "PreToolUse":
        return "gate" if tool in GATE_TOOLS else None
    if name == "PostToolUse":
        return "after-edit" if tool in AFTER_EDIT_TOOLS else None
    return WORDS.get(name)


def note_crash(claude, what):
    """Log what went wrong, with the standard library alone (the cause may be a broken half). Never raises."""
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


# ---------- the two halves ----------

def ticket_half(event, plugin_root, claude):
    """Run work_repos_hooks.py for this event. Returns its exit code (0, or 1 for a problem it reports)."""
    word = ticket_word(event)
    home = run_hook.find_home(plugin_root, claude)
    if home is None:
        if word == "session-start":             # once per session: the other events come too often to repeat it
            sys.stdout.write(json.dumps({"systemMessage": run_hook.NOT_FOUND}))
        return 0
    if word is None:
        return 0
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    gates_on_path()                             # the handoff flow asks the running plugin's switch (setup rethink M11)
    import work_repos_hooks
    return work_repos_hooks.main([word], event=event)


def yes_half(event):
    """Every prompt: a yes word he sends while a script waits for his yes is kept (his_yes.py, setup rethink M10)."""
    if event.get("hook_event_name") == "UserPromptSubmit":
        import his_yes
        his_yes.note(event)


def summary_half(event):
    """For brain_save.py story's check 1 (helper_checks.py, M24c): a summary helper that stopped is recorded, and the
    session of a story shell command is stamped just before it runs."""
    if event.get("hook_event_name") in ("SubagentStop", "PreToolUse"):
        import helper_checks
        helper_checks.note(event)


def gates_on_path():
    if str(GATES_FOLDER) not in sys.path:
        sys.path.insert(0, str(GATES_FOLDER))


def gates_half(event):
    """Run the project checks for this event. Returns the refusals (block mode only), else []."""
    gates_on_path()
    import gates
    return gates.half(event)


def helpers_half(event, claude):
    """Run the small helpers for this event. Returns the texts that block a stop, else []."""
    import small_helpers
    return small_helpers.half(event, claude)


def commit_check():
    """Git's pre-commit: the project checks on the staged files. Returns the refusals."""
    gates_on_path()
    import gates
    return gates.commit()


def refusal_text(refusals):
    """The gates' own words for a refusal: each reason and its fix."""
    try:
        gates_on_path()
        import gates
        return gates.message(refusals)
    except Exception:                           # the words are only a nicety: the refusal still stands
        return "The project checks refused this:\n" + "".join(f"- {rule}: {detail}\n" for rule, detail in refusals)


def safely(claude, err, half, *args):
    """Run one half. Returns (ran, its answer, what it printed). A crash = (False, None, ""), logged."""
    printed = io.StringIO()
    try:
        with contextlib.redirect_stdout(printed), contextlib.redirect_stderr(err):
            answer = half(*args)
    except (Exception, SystemExit):             # a bug in a half never blocks Claude, and never stops the other half
        note_crash(claude, f"{getattr(half, '__name__', 'a half')} crashed")
        return False, None, ""
    return True, answer, printed.getvalue()


# ---------- one answer ----------

def pieces_of(claude, printed):
    """Each half's printed JSON as a dict. Something that is not a JSON object is logged and left out."""
    pieces = []
    for text in printed:
        if not text.strip():
            continue
        try:
            piece = json.loads(text)
        except ValueError:
            piece = None
        if isinstance(piece, dict):
            pieces.append(piece)
        else:
            note_crash(claude, f"a half printed something that is not a JSON answer: {text.strip()[:200]}")
    return pieces


def merge(event_name, pieces, refusals, ticket_code, blocks=()):
    """The answers into one. blocks = the helpers' texts that block a stop. Returns (exit code, stdout, stderr)."""
    contexts, messages, reasons = [], [], []
    for piece in pieces:
        inner = piece.get("hookSpecificOutput") or {}
        if inner.get("additionalContext"):
            contexts.append(inner["additionalContext"])
        if inner.get("permissionDecision") == "deny":
            reasons.append(inner.get("permissionDecisionReason") or "")
        if piece.get("systemMessage"):
            messages.append(piece["systemMessage"])
    blocks = list(blocks) if event_name == "Stop" else []
    if refusals or blocks:
        texts = ([refusal_text(refusals).rstrip("\n")] if refusals else []) + blocks
        if event_name != "PreToolUse":          # Stop: exit 2. Claude Code reads no JSON then, so the texts go too.
            return REFUSED, "", "\n\n".join([*texts, *contexts]) + "\n"
        reasons.extend(texts)
    inner = {}
    if contexts:
        inner["additionalContext"] = capped("\n\n".join(contexts))
    if reasons:
        inner.update(permissionDecision="deny", permissionDecisionReason="\n\n".join(reasons))
    answer = {}
    if inner:
        answer["hookSpecificOutput"] = {"hookEventName": event_name, **inner}
    if messages:
        answer["systemMessage"] = "\n".join(messages)
    if answer:
        return 0, json.dumps(answer), ""        # JSON counts only with exit 0
    return ticket_code, "", ""


def capped(text):
    """At most TEXT_LIMIT characters, cut at the end with one line that says so. The ticket half's text comes first and
    is already at most TEXT_LIMIT (handoff.assemble), so a cut here trims the gates' brief, in a rare full start."""
    if len(text) <= TEXT_LIMIT:
        return text
    return text[:TEXT_LIMIT - len(CUT_END)] + CUT_END


def read_event(stdin):
    """Claude Code's JSON, as UTF-8 even where Windows pipes use an old code page. Raises ValueError if it is bad."""
    raw = stdin.buffer.read().decode("utf-8") if hasattr(stdin, "buffer") else stdin.read()
    event = json.loads(raw or "{}")
    if not isinstance(event, dict):
        raise ValueError("the hook event is not a JSON object")
    return event


def main(argv=None, stdin=None, env=None, plugin_root=None, halves=None, commit=None, out=None, err=None):
    """Returns the exit code for Claude Code (or Git). halves, commit, out and err are swapped in by tests.
    Tests that pass only the ticket and gates halves run no helpers half."""
    env = os.environ if env is None else env
    argv = sys.argv[1:] if argv is None else argv
    out, err = out or sys.stdout, err or sys.stderr
    claude = run_hook.claude_folder(env)
    if off_file(env).exists():
        return 0
    if argv == ["pre-commit"]:
        ran, refusals, _ = safely(claude, err, commit or commit_check)
        if ran and refusals:
            err.write(refusal_text(refusals))
            return REFUSED
        return 0
    try:
        event = read_event(stdin or sys.stdin)
    except (ValueError, OSError):
        note_crash(claude, "the hook event could not be read")
        return 0
    ticket, gates, *helpers = halves or (ticket_half, gates_half, helpers_half)
    ticket_ran, ticket_code, ticket_out = safely(claude, err, ticket, event,
                                                 plugin_root or HERE.parent, claude)
    gates_ran, refusals, gates_out = safely(claude, err, gates, event)
    safely(claude, err, yes_half, event)
    safely(claude, err, summary_half, event)
    helpers_ran, blocks, helpers_out = safely(claude, err, helpers[0], event, claude) if helpers else (False, [], "")
    code, text_out, text_err = merge(event.get("hook_event_name"),
                                     pieces_of(claude, [ticket_out, gates_out, helpers_out]),
                                     refusals if gates_ran else [],
                                     ticket_code if ticket_ran and ticket_code in (0, 1) else 0,
                                     blocks if helpers_ran and isinstance(blocks, list) else [])
    out.write(text_out)
    err.write(text_err)
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main())
