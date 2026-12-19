"""Keep dashboard cards in step with project folders in work_repos. Pure Python, no Flask.

Work Claude runs it (when a hook asks), and the hooks in work_repos_hooks.py call it:

    python project_note.py create ABC-123 --title "Alarm update" --goal "One or two lines"
    python project_note.py sync   ABC-123

Each work_repos project folder has a card file with three sections (see card_file): handoffs/HANDOFF.md,
else the newest handoff in COMPLETED_HANDOFFS/, else the old tracking_log.md:
    ## Now working on   -> status (PENDING ... = pending + blocked_by); working_on: when there is no checklist
    ## Next up          -> next: when the checklist has no milestone after the current one
                           (tick boxes: the open ones only, joined by "; ")
    ## Last update      -> "date · Claude · text" history line(s) from the newest-dated line(s)
                           (not Claude's copy of a dashboard message: the card has the user's own line)
An empty ## Goal on the card is filled once from the pasted ticket (the last part of requirements.md;
an older folder: ticket.md's description).
Paths come from settings.ini: projects_folder= and work_repos_folder=.
"""
import argparse
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import notes

# Claude's copy of a dashboard message starts with one of these (moved here from dashboard_inbox.py, which went in
# redesign M4; this file goes in M5).
LOG_WORDS = {"note": "Dashboard note:", "blocker": "Dashboard blocker:", "unblock": "Dashboard unblock"}


def is_echo(said):
    """True when a log entry (its text after the date) is Claude's copy of a dashboard message: it starts with one of
    LOG_WORDS, capitals or not. "Dashboard unblocked the page" is not one: the word goes on."""
    said = said.strip().casefold()
    for words in LOG_WORDS.values():
        words = words.casefold()
        if said.startswith(words) and (words.endswith(":") or not said[len(words):][:1].isalnum()):
            return True
    return False


TRACKING_LOG = "tracking_log.md"     # the old card file: read when the folder has no handoff yet
HANDOFF = "handoffs/HANDOFF.md"      # the handoff (the handoff skill writes it): the card reads it first
COMPLETED_HANDOFFS = "COMPLETED_HANDOFFS"   # finished handoffs, named handoff-YYYYMMDD-HHMM.md (newest name = newest)
REQUIREMENTS = "requirements.md"     # its "- [x] M1 — ..." lines are the milestones (the hooks check them)
TICKET = "ticket.md"                 # older folders only: the pasted Jira description (now in requirements.md)
TICKET_HEADING = "## The ticket, as pasted (never change)"   # the last part of requirements.md: the pasted ticket
DESCRIPTION_HEADING = "## Description (pasted from Jira)"    # in ticket.md (and in a converted ticket part)
CREATED_BY = re.compile(r"^[ \t]*created by:.*$", re.I | re.M)
GOAL_HEADING = "## Goal"
GOAL_CHARS = 300                     # an empty Goal gets at most this much of the description
SOURCE = notes.WORK_SOURCE   # source: work_repos = this card follows a work_repos folder (and may be auto-archived)
WHO = "Claude"
STAMP_FIELD = "sync_stamp"  # card field: mtime_ns-size of the card file and requirements.md at the last sync
MOVED_TO_PROD = "Folder left work_repos (moved to prod): archived automatically"
BACK_FROM_PROD = "Folder back in work_repos: restored automatically"
# The same two lines as written before the rename (work_jira): read as the new ones, never written.
OLD_EVENTS = {"Folder left work_jira (moved to prod): archived automatically": MOVED_TO_PROD,
              "Folder back in work_jira: restored automatically": BACK_FROM_PROD}
RESTORED_BY_HAND = "Restored from archive"          # the app's Restore button (notes.restore_project)
COMPLETED_CLOSED = "Completed: ticket closed"       # ✓ Complete on a card whose ticket has ## Closed
MARKED_DONE = "Marked done and archived"            # the old "Mark done & archive" button (before the Completed tab)
CARD_EVENTS = {MOVED_TO_PROD, BACK_FROM_PROD, RESTORED_BY_HAND, MARKED_DONE, notes.COMPLETED, COMPLETED_CLOSED}
# "How it ended" on the Completed tab, from the card's newest event line. Anything else = "Completed".
ENDED = {COMPLETED_CLOSED: "Ticket closed", notes.COMPLETED: "Completed", MARKED_DONE: "Marked done",
         MOVED_TO_PROD: "Moved to prod"}
SECTIONS = {"now working on": "now", "next up": "next", "last update": "last"}
HEADINGS = {"now": "## Now working on", "next": "## Next up", "last": "## Last update"}
BOX = re.compile(r"[-*]\s+\[([ xX])\]\s*(.*)")     # a tick box line under ## Next up: "- [ ] email it"


class SyncError(Exception):
    """The card file is missing or does not have the three headings. The message says what to fix."""


class NoCard(Exception):
    """The project has no open dashboard card yet."""


# ---------- reading the card file (handoffs/HANDOFF.md or tracking_log.md) ----------

def card_file(work_folder):
    """The file the card reads, or None when there is none:
    1. handoffs/HANDOFF.md,
    2. else the newest handoff in COMPLETED_HANDOFFS/ (a finished project keeps its card): newest = the last name,
       because the move names it handoff-YYYYMMDD-HHMM.md (a file's time can change when it is copied),
    3. else the old tracking_log.md.
    """
    work = Path(work_folder)
    if (work / HANDOFF).is_file():
        return work / HANDOFF
    try:
        finished = [f for f in (work / COMPLETED_HANDOFFS).iterdir() if f.suffix.lower() == ".md" and f.is_file()]
    except OSError:                     # no COMPLETED_HANDOFFS/ (or it can't be opened): no finished handoff
        finished = []
    if finished:
        return max(finished, key=lambda f: f.name.casefold())
    return work / TRACKING_LOG if (work / TRACKING_LOG).is_file() else None


def shown_name(work_folder, file):
    """The card file's name as people see it in messages: "handoffs/HANDOFF.md", "tracking_log.md"."""
    try:
        return Path(file).relative_to(work_folder).as_posix()
    except ValueError:
        return Path(file).name


def read_tracking_log(text, name=TRACKING_LOG):
    """The sections of a card file: {"now": one line, "next": one line, "last": [lines]}. name = for the errors.

    Only "# " and "## " lines are headings: "### Phase 2" or "#42 needs review" are part of the section.
    "last" = the entry(ies) with the newest "YYYY-MM-DD — " date, wherever they are in the section
    (Claude may add new entries at the top or the bottom). An entry = a dated line plus the undated lines
    after it (see last_entries). No dated line = the first line. Empty = [].
    "next" with tick boxes = the open boxes only, in order, joined by "; " (see open_boxes).
    """
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)       # the rules comment at the top is not content
    found, key = {}, None
    for line in text.splitlines():
        if re.match(r"#{1,2}\s", line):
            key = SECTIONS.get(line.lstrip("#").strip().lower())     # None for headings we don't use
            if key:
                found[key] = []
        elif key:
            found[key].append(line.strip())
    missing = [HEADINGS[k] for k in HEADINGS if k not in found]
    if missing:
        raise SyncError(f"{name} has no {', '.join(missing)} heading. "
                        "Put the headings back, then run project_note.py sync again.")
    log = {k: " ".join(part for part in lines if part) for k, lines in found.items()}
    boxes = open_boxes(found["next"])
    if boxes is not None:
        log["next"] = "; ".join(boxes)
    lines = [part for part in found["last"] if plain(part)]      # "**" or "- **" alone: nothing once cleaned
    entries = last_entries(lines)
    newest = max((last_update(e, None)[0] for e in entries), default=None)     # "YYYY-MM-DD" sorts like a date
    log["last"] = [e for e in entries if last_update(e, None)[0] == newest] if newest else lines[:1]
    return log


def open_boxes(lines):
    """The open tick boxes' text under ## Next up, in order, or None when the section has no box at all.

    A box = its "- [ ] " line plus the plain lines after it (a box may run on). "- [x]" boxes are done: left out.
    """
    if not any(BOX.fullmatch(line) for line in lines):
        return None
    boxes = []                          # [ticked, text] for each box
    for line in lines:
        match = BOX.fullmatch(line)
        if match:
            boxes.append([match[1] != " ", match[2].strip()])
        elif line and boxes:
            boxes[-1][1] = f"{boxes[-1][1]} {line}".strip()
    return [text for ticked, text in boxes if not ticked and text]


def last_entries(lines):
    """The dated entries of "## Last update": a dated line starts one, the undated lines after it belong to it.

    Undated lines before the first dated line belong to no entry. An entry with no text at all is skipped.
    """
    entries = []
    for line in lines:
        if last_update(line, None)[0]:
            entries.append(line)
        elif entries:
            entries[-1] += " " + line
    return [e for e in entries if last_update(e, None)[1]]


def read_log_file(log_file, name=None):
    """read_tracking_log of a card file. A file that is not UTF-8 (Notepad's ANSI) is a SyncError.

    name = the file as the errors call it (default: the file's own name).
    """
    name = name or Path(log_file).name
    try:
        return read_tracking_log(Path(log_file).read_text(encoding="utf-8-sig"), name)
    except UnicodeDecodeError:
        raise SyncError(f"{name} is not saved as UTF-8, so it can't be read. Open it in Notepad, choose "
                        "File > Save As, set Encoding to UTF-8, save it over the same file, then try again.") from None


PENDING = re.compile(r"pending\s*(?:[(:]|$)", re.I)
ABBREVIATIONS = {"dr", "mr", "mrs", "ms", "prof", "st", "vs", "etc", "e.g", "i.e", "approx", "no", "fig", "inc", "ltd"}


def pending_parts(now_working_on):
    """(reason, the rest) of "PENDING (who, date): reason. More.", or None when it is not pending.

    Pending = "PENDING" followed by "(" or ":" or nothing (after a list bullet and **bold** marks):
    "pending review of M3" is not.
    The reason ends at the first full stop that ends a sentence: not after "Dr." or an initial ("J. Smith"),
    and not before a lower-case word.
    """
    text = plain(now_working_on)
    if not PENDING.match(text):
        return None
    rest = re.sub(r"^\s*\([^)]*\)", "", text[len("pending"):].lstrip())    # drop "(user, 2026-10-22)"
    rest = rest.lstrip(" :—–-")
    for sentence in re.finditer(r"[.!?](?=\s|$)", rest):
        word = re.search(r"(\S*)$", rest[:sentence.start()]).group(1).strip("(`*_\"'").lower()
        after = rest[sentence.end():].lstrip()
        if (rest[sentence.start()] == "." and (word in ABBREVIATIONS or len(word) == 1)) or after[:1].islower():
            continue
        return rest[:sentence.end()], after
    return rest, ""


def status_from(now_working_on):
    """(status, blocked_by) from "## Now working on". "PENDING (who, date): reason. More." = pending."""
    parts = pending_parts(now_working_on)
    return ("pending", parts[0]) if parts else ("active", "")


def working_on_from(now_working_on):
    """The card's working_on: the whole line, or when pending only the text after the reason (it is in blocked_by)."""
    parts = pending_parts(now_working_on)
    return parts[1] if parts else plain(now_working_on)


def plain(text):
    """Without a list bullet and Markdown **bold** marks: the dashboard shows text as it is."""
    return re.sub(r"^[-*]\s+", "", text.strip()).replace("**", "").strip()


def last_update(text, now):
    """(date, text) from "## Last update", e.g. "2026-10-21 — M1 ticked". No date = (None, text). Empty = None.

    Also read: a bullet, a **bold** date ("**2026-10-21** — x"), and the "Date: 2026-10-21 — x" form.
    """
    text = plain(text)
    if not text:
        return None
    match = re.match(r"(?:date\s*:\s*)?(\d{4}-\d{2}-\d{2})(?:\s*[—–:-]+\s*|\s+|$)(.*)", text, re.I)
    return match.groups() if match else (None, text)


# ---------- reading milestones from requirements.md ----------

def read_milestones(text):
    """{"M1": True, "M3a": False, ...}: each milestone line in requirements.md, in file order, True = ticked.

    A milestone line is "- [x] M<number><optional letter> ..." (the ID may be **bold**). Lines with
    <placeholders> are the template, not a real milestone ("< 5 ms" is not a placeholder: it starts
    with a space). Commented-out lines don't count.
    """
    return {m: ticked for m, ticked, _ in milestone_lines(text)}


def milestone_names(text):
    """{"M1": "read the alarm file", ...}: the short name of each milestone, in file order ("" = no name).

    Short = the text before "· Done when", without the ID's dash or colon and without **bold** and `code`
    marks (the dashboard shows it as it is).
    """
    names = {}
    for m, _, rest in milestone_lines(text):
        rest = re.split(r"·|Done when", rest.replace("**", "").replace("`", ""))[0]
        names[m] = rest.strip().lstrip("—–-:").strip()
    return names


def milestone_lines(text):
    """(ID, ticked, the rest of the line) for each milestone line: what read_milestones describes."""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    for line in text.splitlines():
        match = re.match(r"\s*[-*]\s+\[([ xX])\]\s+(?:\*\*)?[Mm](\d+[A-Za-z]?)\b", line)
        outside_code = re.sub(r"`[^`]*`", "", line)   # a <word> in a `code` quote is a real one, not a placeholder
        if match and not re.search(r"<[^\s<>][^<>]*>", outside_code):
            yield "M" + match.group(2).lower(), match.group(1) != " ", line[match.end():]


def folder_milestones(work_folder):
    """read_milestones of the folder's requirements.md; {} when there is none yet."""
    return read_milestones(requirements_text(work_folder))


def requirements_text(work_folder):
    """The folder's requirements.md, "" when there is none yet.

    Odd characters (a file saved as ANSI by Notepad) are replaced, never an error: only the M-lines matter.
    """
    file = Path(work_folder) / REQUIREMENTS
    return file.read_text(encoding="utf-8-sig", errors="replace") if file.is_file() else ""


# ---------- which folder is a work_repos project ----------

def same_folder(a, b):
    return os.path.normcase(str(a)) == os.path.normcase(str(b))     # Windows: case does not matter


def is_project_folder(path):
    """A work_repos project folder: a folder whose name doesn't start with _ (e.g. _templates) or . (e.g. .claude)."""
    path = Path(path)
    return not path.name.startswith(("_", ".")) and path.is_dir()


def work_project(work_repos_folder, cwd):
    """The project folder (right under work_repos) that cwd is in, or None.

    Claude may have cd'd deeper (e.g. into tests\\), so we walk up. _templates and hidden folders are not projects.
    """
    if not str(work_repos_folder).strip():
        return None
    work_repos = Path(work_repos_folder).resolve()
    here = Path(cwd).resolve()
    for folder in [here, *here.parents]:
        if same_folder(folder.parent, work_repos) and folder != folder.parent:
            return folder if is_project_folder(folder) else None
    return None


# ---------- sync: the card file -> dashboard card ----------

def sync(projects_folder, work_folder, now):
    """Copy working_on / next / status / blocked_by and a new history line into the card.

    working_on / next come from requirements.md's checklist when it has one (see steps).
    """
    log_file = card_file(work_folder)
    if log_file is None:
        raise SyncError(f"No {HANDOFF} or {TRACKING_LOG} in {work_folder}. Write {HANDOFF} first, "
                        "then run project_note.py sync again.")
    stamp = work_stamp(work_folder)         # before reading: a file saved while we read is synced again next time
    log = read_log_file(log_file, shown_name(work_folder, log_file))
    card = notes.find_project(projects_folder, Path(work_folder).name)
    if card is None:
        raise NoCard(Path(work_folder).name)

    note = card / notes.NOTE_FILE
    text = note.read_text(encoding="utf-8-sig")
    status, blocked_by = status_from(log["now"])
    before = text
    text = notes.set_fields(text, {**steps(work_folder, log), "status": status, "blocked_by": blocked_by,
                                   "source": SOURCE, "folder": str(work_folder), STAMP_FIELD: stamp})
    text = fill_goal(text, ticket_goal(work_folder))
    entries = [last_update(line, now) for line in log["last"]]
    entries = [e for e in entries if not is_echo(e[1])]      # the user's own line is there already
    in_log = {" ".join(said.split()) for _, said in entries}      # their own History lines: never replaced
    for date, said in reversed(entries):      # each goes on top, so reversed keeps the file's order
        if not already_in_history(text, date, said):
            day = date or now.strftime("%Y-%m-%d")                 # an entry without a date is today's
            text = grown_entry(text, day, said, in_log) or notes.add_history(text, said, day, who=WHO)
    if text != before:                          # nothing new = no write (the card's "days ago" stays true)
        path_only = text == notes.set_fields(before, {"source": SOURCE, "folder": str(work_folder)})
        times = note.stat()
        notes.safe_write(note, text)
        if path_only:       # only the folder moved (work_jira renamed by hand): no news, so keep "days ago" true
            os.utime(note, ns=(times.st_atime_ns, times.st_mtime_ns))
    return card


def steps(work_folder, log):
    """working_on / next for the card.

    With a checklist in requirements.md: the first unticked milestone and the one after it,
    e.g. "M8 of 12 · hourly job runs" and "M9 · email the report".
    The checklist runs out (last one, or all ticked) = next from ## Next up. No checklist = the log only.
    """
    text = requirements_text(work_folder)
    names, ticked = milestone_names(text), read_milestones(text)
    if not names:
        return {"working_on": working_on_from(log["now"]), "next": plain(log["next"])}
    todo = [m for m in names if not ticked[m]]
    return {"working_on": labelled(f"{todo[0]} of {len(names)}", names[todo[0]]) if todo
            else f"All {len(names)} milestones done",
            "next": labelled(todo[1], names[todo[1]]) if len(todo) > 1 else plain(log["next"])}


def labelled(label, name):
    """ "M8 of 12" + "hourly job runs" = "M8 of 12 · hourly job runs". No name = the label alone."""
    return f"{label} · {name}" if name else label


def already_in_history(text, date, said):
    """date None (the line had no date) = the same text on any day counts."""
    said = " ".join(said.split())
    return any((date is None or h["date"] == date) and h["who"] == WHO and h["text"] == said
               for h in notes.read_history(text))


def grown_entry(text, date, said, in_log=()):
    """The note text with Claude's History line for this log entry replaced by its text of now, or None.

    Grown: an entry that got more words in the card file starts with the words the card already has.
    Shrunk: the card's line starts with the words the entry has now (the card follows the log).
    Either way the card keeps one line for it, not two (see starts_entry for "starts with").
    Only Claude's own line of the same day (date) is ever replaced, never the line of another entry that
    is in the log now (in_log), and of several the one closest in length.
    """
    said = " ".join(said.split())
    lines = text.splitlines(keepends=True)
    found = notes.history_lines(lines)
    best, best_gap = None, 0
    for i in range(*found) if found else ():
        match = notes.HISTORY_LINE.fullmatch(lines[i][2:].strip()) if lines[i].startswith("- ") else None
        if not (match and match[2] == WHO and match[1] == date and match[3] not in in_log):
            continue
        gap = abs(len(said) - len(match[3]))
        if (starts_entry(match[3], said) or starts_entry(said, match[3])) and (best is None or gap < best_gap):
            best, best_gap = i, gap
    if best is None:
        return None
    lines[best] = f"- {date} · {WHO} · {said}\n"
    return "".join(lines)


def starts_entry(start, whole):
    """True when whole is start plus more text, and start ends at a word.

    The character after start is a space or a mark like , ; : . and never a letter or a digit:
    "M2 ticked" starts "M2 ticked, 4 tests green", but "M2" does not start "M20 ticked".
    """
    return bool(start) and len(whole) > len(start) and whole.startswith(start) and not whole[len(start)].isalnum()


def work_stamp(work_folder):
    """The changed time and size of the card file (see card_file) and requirements.md, as text ("none" = no such file).

    The card keeps it (STAMP_FIELD) from the last sync: a different stamp now = the files changed since.
    """
    parts = []
    for file in (card_file(work_folder) or Path(work_folder) / TRACKING_LOG, Path(work_folder) / REQUIREMENTS):
        try:
            parts.append(notes.file_stamp(file))
        except OSError:
            parts.append("none")
    return " ".join(parts)


def needs_sync(card, work_folder):
    """True when the card file or requirements.md is not as it was at the card's last sync (see work_stamp),
    or when the card's folder: line names another place (work_jira renamed to work_repos by hand, for example).

    A card that was never synced has no stamp: it needs one sync.
    """
    if card_file(work_folder) is None:
        return False
    fields = notes.parse_note((Path(card) / notes.NOTE_FILE).read_text(encoding="utf-8-sig"))[0]
    return (fields.get(STAMP_FIELD, "") != work_stamp(work_folder)
            or not same_folder(Path(notes.linked_folder(fields)).resolve(), Path(work_folder).resolve()))


def sync_all(projects_folder, work_repos_folder, now):
    """Sync every card whose work_repos folder changed since the card's last sync. Returns the IDs synced.

    Never raises for one folder: a bad log, a missing card, a file in use or an error nobody thought of
    is skipped (tried again next time) and written to the terminal once.
    Cheap when nothing changed: it compares stamps and reads a work folder's files only when they differ.
    """
    if not str(work_repos_folder).strip():
        return []
    try:
        folders = sorted((f for f in Path(work_repos_folder).iterdir() if is_project_folder(f)), key=notes.by_name)
    except OSError:
        return []
    synced = []
    for folder in folders:
        try:
            card = notes.find_project(projects_folder, folder.name)
            if card and needs_sync(card, folder):
                sync(projects_folder, folder, now)
                synced.append(folder.name)
            notes.log_once(f"Dashboard sync of {folder}", None)
        except Exception as err:      # anything: this runs on every dashboard refresh, one card must not blank it
            notes.log_once(f"Dashboard sync of {folder}", f"skipped ({type(err).__name__}: {err})")
            continue
    return synced


# ---------- create: a new card (or bring an archived one back) ----------

def create(projects_folder, work_folder, title, goal, now):
    """Make sure the work_repos project has a filled dashboard card. Returns (card folder, what happened).

    what = "exists"   (it had one: just synced)
           "restored" (its card was on the Completed tab, e.g. the folder came back from prod)
           "created"  (a new card, made by the same code as the app's + New project)
    """
    name = Path(work_folder).name
    card = notes.find_project(projects_folder, name)
    archived = None if card else newest_archived(projects_folder, name)
    if card:
        what = "exists"
    elif archived:
        if (Path(projects_folder) / name).exists():       # a stray folder or file: restoring would add a suffix
            raise FileExistsError(name)
        notes.restore_project(projects_folder, archived, now, name=name, said=BACK_FROM_PROD)
        card, what = Path(projects_folder) / name, "restored"
    else:
        card, what = notes.new_project(projects_folder, name, title), "created"
        if goal.strip():
            note = card / notes.NOTE_FILE
            text = note.read_text(encoding="utf-8")
            notes.safe_write(note, text.replace("## Goal\n", f"## Goal\n{goal.strip()}\n", 1))

    fill_jira(card, name)
    if card_file(work_folder):
        sync(projects_folder, work_folder, now)
    else:                                   # created before the md set exists: just link the card
        link_card(card, work_folder)
    return card, what


def ticket_key(name):
    """The Jira key a folder name stands for, in capitals ("abc-123" -> "ABC-123"), or "" when it isn't a ticket.

    The same rule as + New project (notes.TICKET_ID), but for any letter case.
    """
    return name.upper() if notes.TICKET_ID.fullmatch(name.upper()) else ""


def fill_jira(card, name):
    """Put the ticket's key in an empty jira: of the card (the Jira button). A jira: with text is never changed."""
    key = ticket_key(name)
    note = Path(card) / notes.NOTE_FILE
    text = note.read_text(encoding="utf-8-sig")
    if key and not notes.parse_note(text)[0].get("jira"):
        notes.safe_write(note, notes.set_fields(text, {"jira": key}))


def link_card(card, work_folder):
    """Mark the card as following this work_repos folder (source: + folder:), and fill an empty Goal."""
    note = Path(card) / notes.NOTE_FILE
    text = notes.set_fields(note.read_text(encoding="utf-8-sig"), {"source": SOURCE, "folder": str(work_folder)})
    notes.safe_write(note, fill_goal(text, ticket_goal(work_folder)))


def pasted_ticket(work_folder):
    """The pasted ticket: the part of requirements.md under TICKET_HEADING (to the end), or None when it has none."""
    text = requirements_text(work_folder)
    return text.partition(TICKET_HEADING)[2] if TICKET_HEADING in text else None


def only_pasted(work_folder):
    """True for a new folder: requirements.md holds only its "# title" line and the pasted ticket (made by
    + New project, nothing written by Claude yet)."""
    text = requirements_text(work_folder)
    if TICKET_HEADING not in text:
        return False
    before = [line for line in text.partition(TICKET_HEADING)[0].splitlines() if line.strip()]
    return all(line.startswith("# ") for line in before) and len(before) <= 1


def ticket_goal(work_folder):
    """The pasted Jira description on one line, cut at a word after GOAL_CHARS. "" = no description.

    From the pasted part of requirements.md (without its "Created by:" line; a converted ticket.md keeps its
    description heading: then only the words after it), else from an older folder's ticket.md.
    """
    pasted = pasted_ticket(work_folder)
    if pasted is not None:
        text = pasted if DESCRIPTION_HEADING in pasted else DESCRIPTION_HEADING + CREATED_BY.sub("", pasted)
    else:
        try:
            text = (Path(work_folder) / TICKET).read_text(encoding="utf-8-sig")
        except (OSError, UnicodeDecodeError):       # no ticket.md (made by hand), or not a text file
            return ""
    words = " ".join(text.partition(DESCRIPTION_HEADING)[2].split()).lstrip("# ")    # "## x" would read as a heading
    if len(words) <= GOAL_CHARS:
        return words
    return words[:GOAL_CHARS].rsplit(" ", 1)[0] + " …"


def fill_goal(text, goal):
    """note.md text with goal put under an empty ## Goal. A Goal with any text in it is never changed."""
    lines = text.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.rstrip() == GOAL_HEADING:
            section = []
            for after in lines[i + 1:]:
                if after.startswith("## "):
                    break
                section.append(after)
            if goal and not "".join(section).strip():
                lines.insert(i + 1, goal + "\n")
            break
    return "".join(lines)


def start_work_folder(work_repos_folder, name, description, created_by):
    """The app's + New project with "Work project" ticked: make work_repos\\<name>\\ and its requirements.md,
    which holds only the pasted ticket under TICKET_HEADING (Claude writes the rest above it).

    Returns (folder, made). An existing folder is never touched (made = False).
    No description and no "created by" = an empty folder. Raises FileNotFoundError if work_repos is missing.
    """
    work_repos = Path(work_repos_folder)
    if not work_repos.is_dir():
        raise FileNotFoundError(2, "folder not found", str(work_repos))
    folder = work_repos / name
    if folder.exists():
        return folder, False
    folder.mkdir()
    description = "\n".join(description.strip().splitlines())      # pasted text may have Windows line ends
    created_by = created_by.strip()
    if description or created_by:
        (folder / REQUIREMENTS).write_text(f"# {name}\n\n{TICKET_HEADING}\nCreated by: {created_by}\n\n"
                                           f"{description}\n", encoding="utf-8")
    return folder, True


def last_event(note_file):
    """The newest archive/restore line in a card's History (e.g. MOVED_TO_PROD), or "" if none.

    A sync line from Claude newer than it counts as an event too ("" back): the folder was worked on since.
    """
    return newest_event(notes.read_history(Path(note_file).read_text(encoding="utf-8-sig")))


def newest_event(history):
    """last_event, for History lines already read (newest first)."""
    return next((event_text(h) if event_text(h) in CARD_EVENTS else "" for h in history
                 if event_text(h) in CARD_EVENTS or h["who"] == WHO), "")


def event_text(line):
    """A History line's text, with a line from before the rename read as today's line (see OLD_EVENTS)."""
    return OLD_EVENTS.get(line["text"], line["text"])


# ---------- the Completed tab: the cards in _archive ----------

def day(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")


def list_completed(projects_folder):
    """The Completed tab: every card in _archive, last finished first.

    Read on every dashboard refresh, so it reads only each note.md (never walks a project's files).
    A card that can't be read at all is left out and logged: one bad card must not blank the dashboard.
    """
    archive = Path(projects_folder) / notes.ARCHIVE_FOLDER
    try:
        folders = sorted(archive.iterdir(), key=notes.by_name) if archive.is_dir() else []
        notes.log_once(f"Completed tab: {archive}", None)
    except OSError as err:
        notes.log_once(f"Completed tab: {archive}", f"can't open it, the tab shows nothing ({err.strerror or err})")
        return []
    found = []
    for folder in folders:
        note = folder / notes.NOTE_FILE
        try:
            if not (folder.is_dir() and notes.plain_name(folder.name) and note.is_file()):
                continue
            found.append(completed_row(folder))
            notes.log_once(f"Completed tab: {note}", None)
        except OSError as err:
            notes.log_once(f"Completed tab: {note}", f"left out, can't read it ({err.strerror or err})")
    return sorted(found, key=lambda p: (p["finished"], p["updated"]), reverse=True)


def completed_row(folder):
    """One Completed row: the card's fields, plus
    ended    = how it ended, from its newest event line ("Ticket closed", "Moved to prod" ...)
    finished = the date on that line; a card without one = note.md's own date.
    A note that isn't UTF-8 still gets a row, with a plain "problem" (as on the dashboard).
    """
    note = Path(folder) / notes.NOTE_FILE
    updated = note.stat().st_mtime
    base = {**notes.DEFAULTS, "title": folder.name}
    try:
        text = note.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        problem = notes.NOT_UTF8.format(f"{folder.name}\\{notes.NOTE_FILE}")
        return {**base, "id": folder.name, "updated": updated, "problem": problem,
                "ended": ENDED[notes.COMPLETED], "finished": day(updated)}
    history = notes.read_history(text)
    event = newest_event(history)
    when = next((h["date"] for h in history if event_text(h) == event), "") if event in ENDED else ""
    return {**base, **notes.parse_note(text)[0], "id": folder.name, "updated": updated,
            "ended": ENDED.get(event, ENDED[notes.COMPLETED]), "finished": when or day(updated)}


def newest_archived(projects_folder, name):
    """The newest archived card for this name ("ABC-1" or "ABC-1 (2026-10-24 10-00)"), or None.

    Capitals don't count (abc-1 = ABC-1), as on Windows.
    """
    archive = Path(projects_folder) / notes.ARCHIVE_FOLDER
    name = name.casefold()
    found = [f for f in (archive.iterdir() if archive.is_dir() else [])
             if (f.name.casefold() == name or f.name.casefold().startswith(name + " ("))
             and (f / notes.NOTE_FILE).is_file()]
    return max(found, key=lambda f: (f / notes.NOTE_FILE).stat().st_mtime_ns, default=None)


# ---------- archive check: folders that left work_repos ----------

def archive_gone(projects_folder, work_repos_folder, now):
    """Archive every work_repos card whose folder is no longer in work_repos (moved to prod). Returns their IDs.

    Does nothing when work_repos is missing, unreadable or has no project folders: better no archive than a wrong one.
    Cards without source: work_repos (personal ideas, + New project unticked) are never touched,
    nor a card you brought back yourself with Restore (until it is archived again).
    Reads only each note.md, not every file in every project: this runs at every session start.
    """
    if not str(work_repos_folder).strip():
        return []
    try:
        here = {f.name.casefold() for f in Path(work_repos_folder).iterdir() if is_project_folder(f)}
    except OSError:
        return []
    if not here:
        return []
    archived = []
    for card in sorted(Path(projects_folder).iterdir(), key=notes.by_name):
        note = card / notes.NOTE_FILE
        if card.name == notes.ARCHIVE_FOLDER or card.name.startswith(".") or card.name.casefold() in here:
            continue
        try:
            if not note.is_file() or notes.parse_note(note.read_text(encoding="utf-8-sig"))[0].get("source") not in notes.WORK_SOURCES:
                continue
            if last_event(note) == RESTORED_BY_HAND:
                continue
            notes.archive_project(projects_folder, card, now, said=MOVED_TO_PROD)
        except (OSError, UnicodeDecodeError) as err:       # a file is open (e.g. in Excel), or a note saved as cp1252
            why = "not saved as UTF-8" if isinstance(err, UnicodeDecodeError) else f"{type(err).__name__}: {err}"
            notes.log_once(f"Archive check of {note}", f"card not moved to the Archive ({why})")
            continue            # try again next session
        notes.log_once(f"Archive check of {note}", None)
        archived.append(card.name)
    return archived


# ---------- import: a card for every work_repos folder ----------

def import_missing(projects_folder, work_repos_folder, now):
    """Make a card for every work_repos project folder that has none. Returns their IDs, A-Z.

    Rule: every folder in work_repos has a card, on the Dashboard or on the Completed tab.
    A card you archived yourself stays archived; one archived because the folder left (prod) comes back.
    No card file yet (see card_file) = a bare card (title = folder name), filled in once Claude works in the folder.
    A card that can't be made (a stray file has the name, a file is open) is skipped: tried again next session.
    """
    if not str(work_repos_folder).strip():
        return []
    try:
        folders = sorted((f for f in Path(work_repos_folder).iterdir() if is_project_folder(f)), key=notes.by_name)
    except OSError:
        return []
    added = []
    for folder in folders:
        try:
            if notes.find_project(projects_folder, folder.name):
                continue
            archived = newest_archived(projects_folder, folder.name)
            if archived and last_event(archived / notes.NOTE_FILE) != MOVED_TO_PROD:
                continue                                    # you archived it yourself
            create(projects_folder, folder, "", "", now)
        except SyncError:                                   # bad card file headings: the card is made, link it
            try:
                card = notes.find_project(projects_folder, folder.name)
                link_card(card, folder)
            except OSError:
                continue
        except (OSError, ValueError):
            continue
        added.append(folder.name)
    return added


# ---------- command line ----------

def main(argv, settings_path=notes.SETTINGS_FILE, now=None):
    """Run "create" or "sync" for one project folder name. Returns 0 (ok) or 1 (error, message on stderr)."""
    parser = argparse.ArgumentParser(prog="project_note.py", description="Keep a dashboard card in step with work_repos.")
    parser.add_argument("action", choices=["create", "sync"])
    parser.add_argument("name", help="the project folder name in work_repos, e.g. ABC-123")
    parser.add_argument("--title", default="", help="create: short project name for the card")
    parser.add_argument("--goal", default="", help="create: one or two lines for the card's Goal")
    args = parser.parse_args(argv)
    now = now or datetime.now()

    try:
        settings = notes.load_settings(settings_path)
    except SystemExit as err:
        return fail(str(err))
    projects_folder = settings.get("projects_folder", "").strip()
    work_repos = settings.get("work_repos_folder", "").strip()
    if not work_repos:
        return fail("settings.ini has no work_repos_folder=. Add it: the folder that holds your project folders.")
    if not projects_folder or not Path(projects_folder).is_dir():
        return fail(f"settings.ini projects_folder= is {'empty' if not projects_folder else 'not a folder: ' + projects_folder}. "
                    "Set it to your dashboard projects folder, then try again.")
    work = Path(work_repos) / args.name
    if not notes.plain_name(args.name) or not work.is_dir():
        return fail(f"No folder {args.name} in {work_repos}. Use the project folder's exact name.")
    if not is_project_folder(work):
        return fail(f"{args.name} is not a project folder (names starting with _ or . are skipped). "
                    "Use a project folder's name.")

    source = card_file(work)
    source = shown_name(work, source) if source else TRACKING_LOG
    try:
        if args.action == "create":
            card, what = create(projects_folder, work, args.title, args.goal, now)
            print({"created": f"Dashboard card {args.name} created and filled from {source}.",
                   "restored": f"Dashboard card {args.name} brought back from the Completed tab and updated.",
                   "exists": f"Dashboard card {args.name} already existed: updated it."}[what])
        else:
            sync(projects_folder, work, now)
            print(f"Dashboard card {args.name} updated from {source}.")
    except NoCard:
        return fail(f"{args.name} has no dashboard card yet. Run: project_note.py create {args.name} "
                    '--title "short name" --goal "one or two lines"')
    except SyncError as err:
        return fail(str(err))
    except FileExistsError:
        return fail(f"Something named {args.name} is already in {projects_folder} but it is not a card "
                    "(no note.md). Rename or move it, then try again.")
    except OSError as err:
        return fail(f"Could not update the card ({err.strerror or err}). Is note.md open in another program? "
                    "Close it and try again.")
    return 0


def fail(message):
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main(sys.argv[1:]))
