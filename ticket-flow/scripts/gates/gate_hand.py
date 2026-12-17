"""Lazy loading (setup rethink M16): a rule text is handed at the moment it is needed, not at every session start.

Seven moments, one table (MOMENTS: moment -> how, text file). M18 adds its rows to the same table: the logging
text per laptop (gate_laptop), the wait-what steps and the new decision record text (gate_words). Each text lives in
the skill that does that job, one copy, and that skill's other files link to it; a whole SKILL.md is handed as its
body (no front matter, no comments). Three ways to hand one:
- refuse once: the first Write/Edit of such a file this session is refused, with the text as the reason. The same
  edit goes through the second time. Used where the rules shape a file before it is written.
- late: the text rides on the event's answer (additionalContext). Used where nothing is about to be written: a
  review that came back, a session start, a typed message.
- every time: late, with no mark: the wait-what steps come each time a message asks again.
Each other text once per session (the decision text once per file: the caller names the mark); a /compact hands
them again. A text file that is missing or longer than MAX_TEXT
hands nothing and logs one FLAG line; the cap holds on the text that is handed.

On unless the project's gates.json says "new_guards": "off" (milestone 31): there each would-be hand only logs
WOULD-HAND and marks nothing, so a switch turned on mid-session still hands the text. A folder with no gates.json
gets them too, judged from its git top (gate_run.outside, ruling d1).

Skips:
- refuse once: every file not in the table (PLAN.md and requirements.md count only at the project's top), files
  outside the project (a folder with no gates.json is judged as its own, gate_run.outside), `exempt` globs, writes
  from a shell command (Bash), a page in no git repo (an explain page: gate_run.outside skips it).
- reviewer back: agents that are not reviewers, and a folder with no requirements.md (not a ticket folder).
- done or reopen: a bare `done` (that word closes the session), and any message that names neither.
- new ticket folder: a folder outside the work folder (settings.ini `work_repos_folder=`), or one with files of its
  own beyond the pasted ticket.
"""

import re
from pathlib import Path

import gate_core
import gate_edit
import gate_proof

SKILLS = gate_edit.PLUGIN_ROOT / "skills"
MAX_TEXT = 2000  # Several texts on one event stay under Claude Code's 10,000-character cap.
REFUSE, LATE, EVERY = "refuse once", "late", "every time"
MOMENTS = {
    "test-file": (REFUSE, "build-milestone/at-test-file.md"),
    "page-file": (REFUSE, "ui-standards/at-page-file.md"),
    "reviewer-back": (LATE, "build-milestone/at-reviewer-back.md"),
    "plan": (REFUSE, "plan-milestones/at-plan.md"),
    "requirements": (REFUSE, "clear-ticket/at-requirements.md"),
    "new-folder": (LATE, "clear-ticket/at-new-folder.md"),
    "ticket-done": (LATE, "build-milestone/at-ticket-done.md"),     # done or reopen: one moment, two texts
    "reopen": (LATE, "plan-milestones/at-reopen.md"),
    "python-personal": (LATE, "build-milestone/at-python-personal.md"),   # 18b: the first .py write, by laptop
    "python-work": (LATE, "build-milestone/at-python-work.md"),
    "wait-what": (EVERY, "wait-what/SKILL.md"),                          # 18c: the skill's body
    "new-decision": (LATE, "domain-modeling/at-new-decision.md"),        # 18c: once per new record
}
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
COMMENT = re.compile(r"<!--.*?-->", re.S)
TOP_FILES = {"PLAN.md": "plan", "requirements.md": "requirements"}
EDIT_TOOLS = ("Write", "Edit", "MultiEdit")
CARRIERS = ("PostToolUse", "UserPromptSubmit", "Stop")  # events whose answer can carry a text that is due
DONE_WORDS = ("this ticket is done", "ticket is done", "ticket done")
REOPEN_START = "reopen:"
WORK_SETTING = "work_repos_folder"
OLD_TICKET = "ticket.md"
REQUIREMENTS = "requirements.md"
PASTED_HEADING = "## The ticket, as pasted (never change)"  # project_note.TICKET_HEADING, written out
FIX = "Read the rules above, then make the same edit again: it goes through this time."


def rule_of(moment):
    return f"rules-{moment}"


def skill_body(text):
    """A SKILL.md without its front matter and comments: the steps alone."""
    return COMMENT.sub("", FRONT_MATTER.sub("", text)).strip()


def text_for(root, session, moment):
    """The moment's text, or None (missing or too long, with one FLAG line). A SKILL.md gives its body."""
    name = MOMENTS[moment][1]
    try:
        text = (SKILLS / name).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as err:
        gate_core.finding(root, session, "FLAG", "rules-text", f"{name} not handed, it can't be read: {err}")
        return None
    if Path(name).name == "SKILL.md":
        text = skill_body(text)
    if not text or len(text) > MAX_TEXT:
        gate_core.finding(root, session, "FLAG", "rules-text",
                          f"{name} not handed: {len(text)} characters, it must hold 1 to {MAX_TEXT}")
        return None
    return text


def handed(root, session, moment):
    return moment in gate_core.read_notes(root, session).get("handed", [])


def mark(root, session, moment, key="handed"):
    notes = gate_core.read_notes(root, session)
    notes[key] = [*notes.get(key, []), moment]
    gate_core.save_notes(root, session, notes)


def hand(root, session, moment, what, key=None):
    """Hand the moment's text once this session: as a refusal or a late text. Off = a WOULD-HAND line.

    key = the mark in the session notes (the moment unless named, as the decision text is once per file).
    An "every time" moment keeps no mark."""
    how = MOMENTS[moment][0]
    key = key or moment
    if how != EVERY and handed(root, session, key):
        return
    text = text_for(root, session, moment)
    if text is None:
        return
    rule = rule_of(moment)
    if not gate_core.new_guards_on(root):
        gate_core.finding(root, session, "WOULD-HAND", rule, what)
        return
    if how == REFUSE:
        if gate_core.refusals is None:          # only PreToolUse reaches here, and it can always be refused
            return
        gate_core.refusals.append((rule, text))
    else:
        gate_core.add_text(text)
    if how != EVERY:
        mark(root, session, key)
    gate_core.record(root, "HANDED", rule, f"{how}: {what}")


def forget(root, session):
    """After a compact Claude may have lost the texts: hand them again."""
    notes = gate_core.read_notes(root, session)
    notes["handed"], notes["due"] = [], []
    gate_core.save_notes(root, session, notes)


# ---------- which moment ----------

def file_moment(root, config, file_path):
    """The refuse-once moment of a file, or None."""
    path = gate_core.relative(root, file_path)
    if path is None or gate_edit.is_exempt(config, path):
        return None
    if path in TOP_FILES:
        return TOP_FILES[path]
    if gate_core.matches(path, config["test_globs"]):
        return "test-file"
    if Path(path).suffix.lower() in gate_edit.FRONT_END_FILES:
        return "page-file"
    return None


def typed_moment(prompt):
    """ticket-done or reopen if the typed message says so, else None. A bare `done` is the session close."""
    text = gate_proof.typed_text(prompt).casefold()
    if text.startswith(REOPEN_START):
        return "reopen"
    if any(words in text for words in DONE_WORDS):
        return "ticket-done"
    return None


def only_pasted(folder):
    """requirements.md holds only its "# title" line and the pasted ticket (project_note.only_pasted, written out)."""
    try:
        text = (folder / REQUIREMENTS).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return False
    if PASTED_HEADING not in text:
        return False
    before = [line for line in text.partition(PASTED_HEADING)[0].splitlines() if line.strip()]
    return all(line.startswith("# ") for line in before) and len(before) <= 1


def is_new_ticket(root):
    """A child of the work folder that only holds a pasted ticket: the folders the session start calls new."""
    work = gate_edit.setting_path(root, WORK_SETTING, "new ticket folder text")
    if work is None or Path(root).resolve().parent != work.resolve():
        return False
    files = {path.name for path in Path(root).iterdir() if not path.name.startswith(".")}
    return files <= {OLD_TICKET} or (files == {REQUIREMENTS} and only_pasted(Path(root)))


# ---------- the events ----------

def on_event(root, config, event):
    """gate_run sends every event of a project here, after its other checks."""
    name, session = event.get("hook_event_name"), event.get("session_id")
    if name == "SessionStart":
        if event.get("source") == "compact":
            forget(root, session)
        if is_new_ticket(root):
            hand(root, session, "new-folder", Path(root).name)
    elif name == "SubagentStop":
        if (gate_proof.is_reviewer(event) and (Path(root) / REQUIREMENTS).is_file()
                and not handed(root, session, "reviewer-back")):
            mark(root, session, "reviewer-back", key="due")
        return
    elif name == "UserPromptSubmit":
        moment = typed_moment(event.get("prompt") or "")
        if moment:
            hand(root, session, moment, "typed")
    elif name == "PreToolUse" and event.get("tool_name") in EDIT_TOOLS:
        moment = file_moment(root, config, (event.get("tool_input") or {}).get("file_path") or "")
        if moment:
            hand(root, session, moment, gate_core.relative(root, event["tool_input"]["file_path"]))
    if name in CARRIERS:
        hand_due(root, session)


def hand_due(root, session):
    """A reviewer that came back marks its text due; the next event that can carry text hands it."""
    due = gate_core.read_notes(root, session).get("due", [])
    if not due:
        return
    notes = gate_core.read_notes(root, session)
    notes["due"] = []
    gate_core.save_notes(root, session, notes)
    for moment in dict.fromkeys(due):
        hand(root, session, moment, "a review came back")
