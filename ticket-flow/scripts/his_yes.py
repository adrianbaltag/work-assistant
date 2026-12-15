"""A script knows his yes: a yes he typed himself, after the question, counts once (setup rethink M10).

    ask(folder, what)     a script asks; the ask waits in <folder>/.claude/state/yes.json (a new ask forgets an old yes)
    note(event)           the door, on every prompt: a message that is only a yes word, with an ask waiting, is kept
    given(folder, what)   True once: a yes came after this ask and the transcript marks it typed by a person
    drop(folder, what)    he said no: the ask is forgotten

Outside a repo (setup rethink M13) folder is None: the ask waits in <Claude folder>/state/yes-outside.json, and
ask(None, what, session) ties it to the session that asked, so a yes typed in another session never counts.

Yes words: the whole message is yes, y or ok (any capitals, one . or ! after it).
Typed by him = the transcript row of that message has origin.kind "human" (gate_proof.is_human, the check the
"tested ok" proof uses). Built once, for every script that needs his yes: swap_handoff.py is the first.
"""
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))             # run_hook.py sits next to this file
sys.path.insert(0, str(Path(__file__).resolve().parent / "gates"))
import gate_proof  # noqa: E402
import run_hook  # noqa: E402

log = logging.getLogger("his_yes")

YES_FILE = Path(".claude") / "state" / "yes.json"
OUTSIDE_FILE = Path("state") / "yes-outside.json"            # in Claude Code's folder (~/.claude)
YES = re.compile(r"^(?:yes|y|ok)[.!]?$", re.I)


def read_ask(file):
    """The waiting ask, or None (none, or damaged: logged)."""
    if not file.is_file():
        return None
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        log.warning("The waiting ask %s can't be read, so no yes counts: %s", file, err)
        return None
    return data if isinstance(data, dict) and isinstance(data.get("what"), str) else None


def write_ask(file, data):
    """Write through a temporary file, so a crash can't leave half a file."""
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(f"{file.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temporary, file)


def ask_file(folder):
    """Where an ask waits: <folder>/.claude/state/yes.json, or (folder None, outside a repo) the Claude folder's."""
    return Path(folder) / YES_FILE if folder is not None else run_hook.claude_folder(os.environ) / OUTSIDE_FILE


def ask(folder, what, session=None):
    """A script (or a hook) asks him now. Any yes from before this ask no longer counts.
    session: only a yes typed in this session counts (None: any session)."""
    write_ask(ask_file(folder), {"what": what, "asked": time.time(), "yes": None, "session": session})


def waiting_file(cwd):
    """The ask file in cwd or a folder above it (Claude may have cd'd into tests/), or None."""
    if not cwd:
        return None
    here = Path(cwd)
    return next((folder / YES_FILE for folder in [here, *here.parents] if (folder / YES_FILE).is_file()), None)


def note(event):
    """Keep a yes word sent while an ask waits: the repo's ask above cwd, and the ask outside a repo.
    The transcript row is checked later, in given()."""
    if not YES.match(gate_proof.typed_text(event.get("prompt") or "")):
        return
    for file in (waiting_file(event.get("cwd")), ask_file(None)):
        data = read_ask(file) if file else None
        if data is None or data.get("session") not in (None, event.get("session_id")):
            continue
        data["yes"] = {"prompt_id": event.get("prompt_id"), "transcript": event.get("transcript_path"),
                       "when": time.time()}
        write_ask(file, data)


def typed_by_him(yes):
    """Does the transcript mark this message as typed by a person? No row, or no transcript = no."""
    if not isinstance(yes, dict) or not yes.get("prompt_id") or not yes.get("transcript"):
        return False
    try:
        return any(gate_proof.is_human(row) for row in gate_proof.transcript_rows(yes["transcript"])
                   if row.get("promptId") == yes["prompt_id"])
    except (OSError, TypeError) as err:
        log.warning("The transcript %s can't be read, so the yes does not count: %s", yes.get("transcript"), err)
        return False


def given(folder, what):
    """True once: his yes to this ask, after it, typed by him. The ask is then used up."""
    file = ask_file(folder)
    data = read_ask(file)
    if data is None or data["what"] != what:
        return False
    yes = data.get("yes")
    if not isinstance(yes, dict) or yes.get("when", 0) < data.get("asked", 0) or not typed_by_him(yes):
        return False
    file.unlink()
    return True


def drop(folder, what):
    """He said no: forget this ask, so a later yes can't count for it. Another ask is left as it is."""
    file = ask_file(folder)
    data = read_ask(file)
    if data is None or data["what"] != what:
        return
    try:
        file.unlink()
    except OSError as err:
        log.warning("The ask %s was not removed after his no: %s", file, err)
