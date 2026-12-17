"""The handoff guard (setup rethink M10): Claude writes the handoff only in the agreed shape, and only in handoffs/.

Checked before a Write, Edit or MultiEdit in a project, or in a folder with no gates.json (judged from its git top,
gate_run.outside: milestone 31, group 7 ruling d1):
- handoffs/HANDOFF.md and handoffs/HANDOFF-new.md: the text after the edit must have the agreed shape
  (handoff.py's problems: headings in order, tick boxes under ## Next up, dated Last update lines, no secret);
- a file named HANDOFF*.md (any capitals) anywhere else: refused, the handoff lives in handoffs/;
- any other file inside handoffs/ (any depth): refused, handoffs/ holds only those two;
- any file inside COMPLETED_HANDOFFS/: refused, only swap_handoff.py moves files there;
- a file named OPEN_ITEMS.md (any capitals, any folder): refused, OPEN ITEMS live in the second brain only (M13).
Checked before a shell command: a part of it that names handoffs/HANDOFF or COMPLETED_HANDOFFS is refused, unless
that part runs swap_handoff.py.

Files it skips: every path outside handoffs/ and COMPLETED_HANDOFFS/ not named HANDOFF*.md or OPEN_ITEMS.md.
The brain's own OPEN_ITEMS.md and O.I._HANDOFFS/*.md sit in no project: the ticket half's gate checks those
(work_repos_hooks.outside_gate: OPEN_ITEMS.md only through brain_save.py, a topic's handoff in the agreed shape).

It refuses unless gates.json says "new_guards": "off" (gate_core.guard); there it logs WOULD-BLOCK.
A file in the brain folder: the brain guards judge it, not this one (gate_run.outside).
handoff.py comes from the Work Assistant folder; not found = the shape check is skipped and that is logged.
"""

import fnmatch
import sys
from pathlib import PurePosixPath

import gate_core
import gate_edit
import gate_milestones

FOLDER = "handoffs"
DONE_FOLDER = "completed_handoffs"          # compared without capitals: Windows and the Mac ignore them
ALLOWED = ("handoffs/HANDOFF.md", "handoffs/HANDOFF-new.md")
SWAP_SCRIPT = "swap_handoff.py"
SHELL_NAMES = ("handoffs/handoff", "completed_handoffs")
OPEN_ITEMS = "open_items.md"


def load_handoff(root):
    """handoff.py from the Work Assistant folder, or None (logged in the project's gates.log)."""
    home = gate_edit.work_assistant_folder()
    if home is None:
        gate_core.log_problem(root, "handoff shape check skipped: the Work Assistant folder was not found")
        return None
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    import handoff
    return handoff


def check_edit(root, session_id, path, event):
    """path: project-relative, with / separators."""
    parts = PurePosixPath(path).parts
    top = parts[0].casefold() if len(parts) > 1 else ""
    if top == DONE_FOLDER:
        gate_core.guard(root, session_id, "handoff-done", f"{path}: only {SWAP_SCRIPT} moves files into COMPLETED_HANDOFFS/")
        return
    if path.casefold() in (name.casefold() for name in ALLOWED):     # capitals don't count, as DONE_FOLDER
        check_shape(root, session_id, path, event)
        return
    if parts[-1].casefold() == OPEN_ITEMS:
        gate_core.guard(root, session_id, "open-items-place", f"{path}: OPEN_ITEMS.md lives in the second brain only")
    elif top == FOLDER:
        gate_core.guard(root, session_id, "handoff-place",
                        f"{path}: handoffs/ holds only HANDOFF.md and HANDOFF-new.md")
    elif fnmatch.fnmatch(parts[-1].casefold(), "handoff*.md"):
        gate_core.guard(root, session_id, "handoff-place", f"{path}: the handoff is handoffs/HANDOFF.md")


def check_shape(root, session_id, path, event):
    handoff = load_handoff(root)
    text = gate_milestones.text_after(root, event, path)
    if handoff is None or text is None:     # an Edit whose old text isn't there fails on its own
        return
    problems = handoff.problems(text)
    if problems:
        gate_core.guard(root, session_id, "handoff-shape", f"{path}: " + " ".join(problems))


def check_shell(root, session_id, event):
    """Each part of a command line is judged on its own: `swap_handoff.py swap && rm handoffs/HANDOFF.md` is refused."""
    command = (event.get("tool_input") or {}).get("command") or ""
    for part in gate_edit.split_commands(command):
        text = part.replace("\\", "/").casefold()
        if any(name in text for name in SHELL_NAMES) and SWAP_SCRIPT not in text:
            gate_core.guard(root, session_id, "handoff-shell",     # never the command: it may hold a secret
                            f"a shell command named the handoff files: only {SWAP_SCRIPT} moves them")
            return
