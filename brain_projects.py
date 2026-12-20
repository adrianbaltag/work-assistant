"""A project's pages in the second brain: read them, write them, check them. Pure Python, no Flask.

    <brain_folder>/projects/NAME/      NAME = the repo folder's name, same letters
        overview.md       the fields between two "---" lines (title, priority, tags, jira, my_blocker, repo), then ## Goal
        handoff.md        ## Now working on, ## Next up, ## Last update ("- YYYY-MM-DD — what happened", newest first)
        requirements.md   its "- [x] M1 — ..." lines are the milestones; ## Closed / ## Reopened say if it is done

The code is in the repo: work_repos/NAME, or the full path on the overview's repo: line.
Nothing here is stored twice. Status, working on, next, the git line and "notes behind" are worked out on every read.

    python brain_projects.py check     prints what does not fit between work_repos and the brain, then "N problems"
"""
import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import notes
import second_brain

log = logging.getLogger(__name__)

OVERVIEW = second_brain.OVERVIEW        # overview.md: the page that makes a folder a project folder
HANDOFF = "handoff.md"
REQUIREMENTS = "requirements.md"     # its "- [x] M1 — ..." lines are the milestones
TICKET_HEADING = "## The ticket, as pasted (never change)"   # the last part of requirements.md: the pasted ticket
SECTIONS = {"now working on": "now", "next up": "next", "last update": "last"}
HEADINGS = {"now": "## Now working on", "next": "## Next up", "last": "## Last update"}
BOX = re.compile(r"[-*]\s+\[([ xX])\]\s*(.*)")     # a tick box line under ## Next up: "- [ ] email it"


class PageProblem(Exception):
    """A project page that can't be read as it is. The message is plain English and says what to fix."""


# ---------- overview.md: the fields and the goal ----------

FIELDS = {"title": "", "priority": "normal", "tags": "", "jira": "", "my_blocker": "", "repo": ""}   # field: default
PRIORITIES = ("critical", "high", "normal")      # the only priorities; capitals don't count
GOAL_HEADING = "## Goal"
CANT_OPEN = "Could not open {} ({}). Close it in other programs, then reload this page (F5)."


def page_text(folder, name):
    """A project page as text. PageProblem when it is not saved as UTF-8 or can't be opened.
    A page that is not there is a FileNotFoundError, as for any file."""
    folder = Path(folder)
    shown = Path(folder.name) / name                 # "late-orders/handoff.md", written as this laptop writes paths
    try:
        return (folder / name).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise PageProblem(notes.NOT_UTF8.format(shown)) from None
    except FileNotFoundError:
        raise
    except OSError as err:
        raise PageProblem(CANT_OPEN.format(shown, err.strerror or err)) from None


def read_overview(folder):
    """overview.md as a dict: the FIELDS (an empty or missing one gets its default; title = the folder name)
    and "goal". A priority that is not one of PRIORITIES reads as normal. Other keys in the file are left alone,
    and not read."""
    folder = Path(folder)
    fields, body = notes.parse_note(page_text(folder, OVERVIEW))
    overview = {**FIELDS, "title": folder.name}
    overview.update({key: fields[key] for key in FIELDS if fields.get(key)})
    priority = overview["priority"].casefold()
    overview["priority"] = priority if priority in PRIORITIES else FIELDS["priority"]
    overview["goal"] = goal_of(body)
    return overview


def goal_of(body):
    """The text under ## Goal, up to the next heading, as written. No ## Goal heading = the whole text."""
    lines = body.splitlines()
    for i, line in enumerate(lines):
        if line.strip().casefold() == GOAL_HEADING.casefold():
            rest = lines[i + 1:]
            end = next((n for n, after in enumerate(rest) if re.match(r"#{1,2}\s", after)), len(rest))
            return "\n".join(rest[:end]).strip()
    return body.strip()


def repo_of(folder, work_repos):
    """Where the project's code is: the overview's repo: line when it has one (a full path, ~ allowed), else
    work_repos/NAME.
    None = no repo to look at: the repo: line is no full path (it would be read against the folder the app started
    in, or it starts with the ~name of a user this laptop does not know), or there is no repo: line and no
    work_repos folder is set."""
    folder = Path(folder)
    named = read_overview(folder)["repo"]
    if named:
        try:
            repo = Path(named).expanduser()
        except RuntimeError:                    # ~nobody/x: no such user, so no home folder to put in its place
            return None
        return repo if repo.is_absolute() else None
    return Path(work_repos) / folder.name if str(work_repos or "").strip() else None


# ---------- reading handoff.md (moved from project_note.py, same behaviour) ----------

def read_handoff(text, name=HANDOFF):
    """The three sections of a handoff: {"now": one line, "next": one line, "last": [lines]}. name = for the error.

    The three headings are taken wherever they are; other headings are not read.
    Only "# " and "## " lines are headings: "### Phase 2" or "#42 needs review" are part of the section.
    "last" = the entry(ies) with the newest "YYYY-MM-DD — " date, wherever they are in the section
    (new entries may be added at the top or the bottom). An entry = a dated line plus the undated lines
    after it (see last_entries). No dated line = the first line. Empty = [].
    "next" with tick boxes = the open boxes only, in order, joined by "; " (see open_boxes).
    """
    found = sections_of(text)
    missing = [HEADINGS[k] for k in HEADINGS if k not in found]
    if missing:
        raise PageProblem(f"{name} has no {', '.join(missing)} heading. Put the headings back, then try again.")
    handoff = {k: " ".join(part for part in lines if part) for k, lines in found.items()}
    boxes = open_boxes(found["next"])
    if boxes is not None:
        handoff["next"] = "; ".join(boxes)
    lines = [part for part in found["last"] if plain(part)]      # "**" or "- **" alone: nothing once cleaned
    entries = last_entries(lines)
    newest = max((last_update(e)[0] for e in entries), default=None)     # "YYYY-MM-DD" sorts like a date
    handoff["last"] = [e for e in entries if last_update(e)[0] == newest] if newest else lines[:1]
    return handoff


def section_key(line):
    """What a line of a handoff is: "now", "next" or "last" for one of the three headings, "" for another heading,
    None for a line that is no heading. Only "# " and "## " lines are headings."""
    if not re.match(r"#{1,2}\s", line):
        return None
    return SECTIONS.get(line.lstrip("#").strip().lower(), "")


def sections_of(text):
    """{"now": [lines], "next": [lines], "last": [lines]}: the stripped lines under each of the three headings
    the text has. A <!-- comment --> is not content."""
    found, key = {}, ""
    for line in without_comments(text).splitlines():
        heading = section_key(line)
        if heading is None:
            if key:
                found[key].append(line.strip())
        else:
            key = heading                       # "" for a heading we don't use: its lines are not read
            if key:
                found[key] = []
    return found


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
        if last_update(line)[0]:
            entries.append(line)
        elif entries:
            entries[-1] += " " + line
    return [e for e in entries if last_update(e)[1]]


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
    """Working on: the whole line, or when pending only the text after the reason (the reason is in blocked_by)."""
    parts = pending_parts(now_working_on)
    return parts[1] if parts else plain(now_working_on)


def plain(text):
    """Without a list bullet and Markdown **bold** marks: the dashboard shows text as it is."""
    return re.sub(r"^[-*]\s+", "", text.strip()).replace("**", "").strip()


def last_update(text):
    """(date, text) of a line under "## Last update", e.g. "2026-10-21 — M1 ticked". No date = (None, text).
    Empty = None.

    Also read: a bullet, a **bold** date ("**2026-10-21** — x"), and the "Date: 2026-10-21 — x" form.
    """
    text = plain(text)
    if not text:
        return None
    match = re.match(r"(?:date\s*:\s*)?(\d{4}-\d{2}-\d{2})(?:\s*[—–:-]+\s*|\s+|$)(.*)", text, re.I)
    return match.groups() if match else (None, text)


# ---------- reading the milestones in requirements.md (moved from project_note.py, same behaviour) ----------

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
    text = without_comments(text)
    for line in text.splitlines():
        match = re.match(r"\s*[-*]\s+\[([ xX])\]\s+(?:\*\*)?[Mm](\d+[A-Za-z]?)\b", line)
        outside_code = re.sub(r"`[^`]*`", "", line)   # a <word> in a `code` quote is a real one, not a placeholder
        if match and not re.search(r"<[^\s<>][^<>]*>", outside_code):
            yield "M" + match.group(2).lower(), match.group(1) != " ", line[match.end():]


def requirements_text(folder):
    """The folder's requirements.md, "" when there is none yet.

    Odd characters (a file saved as ANSI by Notepad) are replaced, never an error: only the M-lines matter.
    """
    file = Path(folder) / REQUIREMENTS
    return file.read_text(encoding="utf-8-sig", errors="replace") if file.is_file() else ""


def milestone_count(folder):
    """How many milestones of requirements.md are ticked, and how many there are, for the row's thin bar:
    {"milestones_done": 9, "milestones_total": 11}. Each milestone line counts, so a split one (M3a, M3b) is two.
    No checklist = 0 and 0.
    """
    ticked = read_milestones(requirements_text(folder))
    return {"milestones_done": sum(1 for done in ticked.values() if done), "milestones_total": len(ticked)}


def steps(folder, handoff):
    """working_on / next of a project. handoff = what read_handoff gave.

    With a checklist in requirements.md: the first unticked milestone and the one after it,
    e.g. "M8 of 12 · hourly job runs" and "M9 · email the report".
    The checklist runs out (last one, or all ticked) = next from ## Next up. No checklist = the handoff only.
    """
    text = requirements_text(folder)
    names, ticked = milestone_names(text), read_milestones(text)
    if not names:
        return {"working_on": working_on_from(handoff["now"]), "next": plain(handoff["next"])}
    todo = [m for m in names if not ticked[m]]
    return {"working_on": labelled(f"{todo[0]} of {len(names)}", names[todo[0]]) if todo
            else f"All {len(names)} milestones done",
            "next": labelled(todo[1], names[todo[1]]) if len(todo) > 1 else plain(handoff["next"])}


def labelled(label, name):
    """ "M8 of 12" + "hourly job runs" = "M8 of 12 · hourly job runs". No name = the label alone."""
    return f"{label} · {name}" if name else label


# ---------- where a ticket stands (moved from work_repos_hooks.py, same behaviour) ----------

END_HEADING = re.compile(r"^ {0,3}##[ \t]+(closed|reopened)(?![ \t]*[a-z])", re.I | re.M)
STATUS_LINE = re.compile(r"^[ \t>*-]*status\**[ \t]*:\**[ \t]*(waiting for|confirmed by)[ \t]+creator\b", re.I | re.M)
YES_HEADING = "## The creator's yes"
QUOTE = re.compile(r"^>[ \t]*\S", re.M)
WHO_WHERE_WHEN = re.compile(r"^\([^()]+,[^()]+,[^()]+\)$", re.M)


def without_comments(text):
    """The text without its <!-- ... --> comments (a commented-out line does not count)."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def is_closed(text):
    """True when the newest ## Closed / ## Reopened heading of requirements.md (outside comments) is ## Closed.

    It counts at every stage: a dropped ticket can be closed before the creator's yes, and an old ticket
    (no Status line) too.
    """
    return newest_end(without_comments(text)) == "closed"


def newest_end(text):
    """"closed" or "reopened": the newest of those two headings in this text (comments already taken out), or ""."""
    headings = END_HEADING.findall(text)
    return headings[-1].casefold() if headings else ""


def fix_milestone_missing(text):
    """True when the ticket was reopened and no milestone line sits under its newest ## Reopened heading yet.

    The fix milestone goes under that heading: a milestone above it is an old one. Comments already taken out.
    """
    if newest_end(text) != "reopened":
        return False
    last = list(END_HEADING.finditer(text))[-1]
    return not read_milestones(text[last.end():])


def state_of_text(text, need_proof=False):
    """Where a ticket stands, from the text of its requirements.md:

    "new"      no requirements.md, or nothing in it
    "old"      it has text but no Status line (a ticket from before ticket-flow)
    "waiting"  the Status line says WAITING FOR CREATOR
    "plan"     the creator said yes; no approved plan yet (no milestone lines, or no "Plan approved by" line)
    "build"    approved plan with an open milestone
    "done"     approved plan, every milestone ticked
    "reopened" like "done", but reopened and its fix milestone is not added yet (under the ## Reopened heading)
    "closed"   its newest ## Closed / ## Reopened heading is ## Closed (this wins at every stage)
    The pasted ticket (the part under TICKET_HEADING, to the end) is never read: it is the creator's text.
    Only a "# title" line above it = "new" (nothing written above the pasted ticket yet).
    need_proof: a CONFIRMED line counts only with the creator's yes under it (has_proof), else "waiting".
    """
    text, pasted, _ = without_comments(text).partition(TICKET_HEADING)
    if not text.strip():
        return "new"
    if pasted and all(line.startswith("# ") for line in text.splitlines() if line.strip()):
        return "new"
    if is_closed(text):
        return "closed"
    said = {word.upper() for word in STATUS_LINE.findall(text)}
    if not said:
        return "old"
    if "CONFIRMED BY" not in said:                   # a waiting line left in next to the yes: the yes wins
        return "waiting"
    if need_proof and not has_proof(text):
        return "waiting"
    milestones = read_milestones(text)
    if not milestones or not re.search(r"^[ \t>*-]*plan approved by\b", text, re.I | re.M):
        return "plan"
    if not all(milestones.values()):
        return "build"
    return "reopened" if fix_milestone_missing(text) else "done"


def yes_section(text):
    """The lines under `## The creator's yes`, up to the next ## heading, without their indent. None = no such
    heading. Comments and the pasted ticket are not read."""
    top = without_comments(text).partition(TICKET_HEADING)[0]
    part = "\n".join(line.strip() for line in top.splitlines())
    start = re.search(rf"^{re.escape(YES_HEADING)}[ \t]*$", part, re.M)
    if not start:
        return None
    rest = part[start.end():]
    end = re.search(r"^##[ \t]", rest, re.M)
    return rest[:end.start()] if end else rest


def has_proof(text):
    """Is the creator's yes written under `## The creator's yes`, in one of clear-ticket's three shapes?"""
    section = yes_section(text)
    if section is None:
        return False
    if re.search(r"^Told by [^:\n]+:[ \t]*\S", section, re.M):
        return True
    if re.search(r"^Pasted:", section, re.M) and QUOTE.search(section) and WHO_WHERE_WHEN.search(section):
        return True
    return bool(re.search(r"^Said in this chat:[ \t]*\S", section, re.M)
                and re.search(r"^\(own project,[^()]+\)$", section, re.M))


# ---------- git: the last commit, the branch, what is not committed ----------

GIT_SECONDS = 5                      # the limit of all git calls for one repo: a slow drive must not hang the list
GIT_WORKERS = 8                      # how many repos have their git read at the same time


def run_git(repo, *args, may_fail=False, seconds=None):
    """What one git command printed in this repo. None = it failed, took over its time (seconds; None =
    GIT_SECONDS), or there is no git program. A problem is written to the log once, not on every refresh
    (may_fail: a failure is no problem).

    --no-optional-locks: git only reads here, so it never gets in the way of a git command Claude runs in the repo.
    """
    key = f"git {args[0]} in {repo}"
    try:
        done = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True,
                              encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
                              timeout=GIT_SECONDS if seconds is None else seconds)
    except (OSError, subprocess.TimeoutExpired) as err:
        notes.log_once(key, f"did not run ({type(err).__name__}: {err})")
        return None
    if done.returncode != 0:
        if not may_fail:
            said = (done.stderr or "").strip().splitlines()
            notes.log_once(key, f"failed: {said[0] if said else f'exit code {done.returncode}'}")
        return None
    notes.log_once(key, None)
    return done.stdout


def git_line(repo):
    """What git says about a repo folder: {"commit": short hash, "subject", "when": the commit's time in seconds,
    "branch", "unsaved": how many lines `git status --porcelain` prints}.

    None = no git repo there (the folder itself holds no .git), or no git program, or git did not answer
    within GIT_SECONDS: all three calls together, not each one.
    A repo with no commit yet: commit "", subject "", when 0.
    """
    if repo is None or not (Path(repo) / ".git").exists():
        return None
    end = time.monotonic() + GIT_SECONDS

    def left():
        """The seconds left for the next git call; 0 or less = the time for this repo is up."""
        return end - time.monotonic()

    status = run_git(repo, "status", "--porcelain", seconds=left())
    branch = run_git(repo, "branch", "--show-current", seconds=left()) if status is not None and left() > 0 else None
    if branch is None or left() <= 0:
        return None
    last = run_git(repo, "log", "-1", "--format=%h%x00%ct%x00%s", may_fail=True, seconds=left())  # fails: no commit
    if last is None and left() <= 0:
        return None                  # it ran out of time: that is not "no commit yet"
    commit, when, subject = last.rstrip("\n").split("\x00", 2) if last else ("", "0", "")
    return {"commit": commit, "subject": subject, "when": int(when), "branch": branch.strip(),
            "unsaved": len(status.splitlines())}


def git_text(git):
    """The git line as the page shows it: "355ae38 · main · 2 unsaved". No git line = ""."""
    if not git:
        return ""
    return f"{git['commit'] or 'no commit yet'} · {git['branch'] or 'no branch'} · {git['unsaved']} unsaved"


def notes_behind(folder, git):
    """True when the repo has a commit, and handoff.md is missing or was last changed before that commit.
    git = what git_line gave (None, or no commit yet: never behind)."""
    if not git or not git["commit"]:
        return False
    try:
        return (Path(folder) / HANDOFF).stat().st_mtime < git["when"]
    except FileNotFoundError:
        return True
    except OSError as err:
        notes.log_once(f"notes behind check of {folder}", f"can't look at {HANDOFF} ({err.strerror or err})")
        return False


# ---------- one project's row, worked out on every read ----------

NO_HANDOFF = {"now": "", "next": "", "last": []}      # a project with no handoff.md yet


def repo_there(repo):
    """True when the project's repo folder (what repo_of gave) is there right now."""
    return repo is not None and repo.is_dir()


def is_idea(folder, work_repos):
    """An idea: no requirements.md in its brain folder, and its repo is not there. It may hold a handoff.md."""
    folder = Path(folder)
    return not (folder / REQUIREMENTS).is_file() and not repo_there(repo_of(folder, work_repos))


def read_history(text):
    """Every entry under ## Last update of a handoff, as {"date", "text"}, newest first (one day: in file order).

    An entry = a dated line plus the undated lines after it. A section with no dated line at all gives its lines,
    each with date "".
    """
    lines = [line for line in sections_of(text).get("last", []) if plain(line)]
    entries = [last_update(entry) for entry in last_entries(lines)] or [last_update(line) for line in lines]
    newest_first = sorted(entries, key=lambda entry: entry[0] or "", reverse=True)     # stable: file order in a day
    return [{"date": day or "", "text": said} for day, said in newest_first]


def ready_to_complete(folder, linked):
    """Can this project move to Completed, and why, in the words the page knows:

    "closed"           its newest ## Closed / ## Reopened heading in requirements.md is ## Closed
    "no_ticket"        no repo and nothing in requirements.md: you decide when it is done
    "no_requirements"  a repo, and nothing in requirements.md (yet): you decide, the page asks first
    "old_ticket"       requirements.md has no Status line (a ticket from before ticket-flow): you decide
    ""                 the ticket is still open
    """
    text = requirements_text(folder)
    if is_closed(text):
        return "closed"
    state = state_of_text(text)
    if state == "new":
        return "no_requirements" if linked else "no_ticket"
    return "old_ticket" if state == "old" else ""


def read_project(folder, work_repos, now):
    """One project's row for the dashboard: the overview's fields and goal, plus what is worked out here.

    status        "idea" (see is_idea), "pending" (Now working on starts with PENDING), else "active"
    blockers      who blocks it now: [{"by": "you" (the overview's my_blocker) or "log" (PENDING in the handoff),
                  "text": the reason}]; blocked = there is one; shown_status = "pending" while blocked
    working_on, next   from the milestones in requirements.md, else from the handoff (see steps)
    days_ago, quiet    days since the newest change of a brain page or a file in the repo (its first two folder
                  levels); quiet = not an idea and untouched for notes.QUIET_DAYS
    linked        its repo folder is there; ready = see ready_to_complete
    git, notes_behind  see git_line and notes_behind; history = see read_history
    PageProblem when a page can't be read (list_projects turns it into a problem row).
    """
    folder = Path(folder)
    overview = read_overview(folder)
    repo = repo_of(folder, work_repos)
    linked = repo_there(repo)
    git = git_line(repo) if linked else None
    try:
        text = page_text(folder, HANDOFF)
        handoff = read_handoff(text, str(Path(folder.name) / HANDOFF))
    except FileNotFoundError:
        text, handoff = "", NO_HANDOFF
    status, blocked_by = status_from(handoff["now"])
    blockers = [{"by": "you", "text": overview["my_blocker"]}] if overview["my_blocker"] else []
    if status == "pending":
        blockers.append({"by": "log", "text": blocked_by})
    if is_idea(folder, work_repos):
        status = "idea"
    changed = max(notes.newest_change(folder), notes.newest_change(repo, notes.WORK_FOLDER_DEPTH) if linked else 0)
    last = datetime.fromtimestamp(changed).date()
    days_ago = max(0, (now.date() - last).days)             # never negative (a clock ahead on a network drive)
    return {**overview, "id": folder.name, "status": status, "shown_status": "pending" if blockers else status,
            **steps(folder, handoff), **milestone_count(folder), "blocked_by": blocked_by, "blockers": blockers, "blocked": bool(blockers),
            "days_ago": days_ago, "quiet": status != "idea" and days_ago >= notes.QUIET_DAYS,
            "linked": linked, "ready": ready_to_complete(folder, linked), "git": git, "git_text": git_text(git),
            "notes_behind": notes_behind(folder, git), "history": read_history(text)}


# ---------- the list of open projects ----------

PROJECTS = "projects"                # the brain folder that holds one folder per open project
CANT_SHOW = "Could not read the project {} ({}). Look at its pages in the second brain, then reload this page (F5)."


def project_folders(brain):
    """The folders in projects/ that hold an overview.md, A to Z (capitals don't count). No projects/ folder = []."""
    try:
        return project_folders_in(Path(brain) / PROJECTS)
    except OSError:
        return []


def project_folders_in(place):
    """The folders in this place that hold an overview.md, A to Z. No such place = []; OSError when it can't be
    listed."""
    place = Path(place)
    if not place.is_dir():
        return []
    return [folder for folder in sorted(place.iterdir(), key=notes.by_name)
            if folder.is_dir() and not folder.name.startswith(".") and (folder / OVERVIEW).is_file()]


def list_projects(brain, work_repos, now):
    """Every open project's row (see read_project): critical first, then the longest untouched.

    A project that can't be read gives a row with "problem" (plain words, what to do), never an error:
    one bad page must not blank the whole list. The problem is written to the log once.
    The projects are read at the same time (GIT_WORKERS at once), so a slow repo holds up only its own row,
    and for GIT_SECONDS at most.
    """
    folders = project_folders(brain)
    with ThreadPoolExecutor(max_workers=max(1, min(GIT_WORKERS, len(folders)))) as pool:
        rows = list(pool.map(lambda folder: row_or_problem(folder, work_repos, now), folders))
    return sorted(rows, key=lambda row: (row["priority"] != "critical", -row["days_ago"]))


def row_or_problem(folder, work_repos, now):
    """read_project, or the problem row when the project can't be read (see list_projects)."""
    try:
        row = read_project(folder, work_repos, now)
        notes.log_once(f"Project {folder}", None)
        return row
    except Exception as err:        # anything: this runs on every dashboard refresh
        problem = str(err) if isinstance(err, PageProblem) else CANT_SHOW.format(folder.name, plain_why(err))
        notes.log_once(f"Project {folder}", f"shown as a problem row ({type(err).__name__}: {err})")
        return problem_row(folder, problem)


def plain_why(err):
    """An error in plain words: "Permission denied: C:\\...\\overview.md", not "[Errno 13] ..." with the path's
    backslashes doubled (str() of an OSError quotes the path as Python code)."""
    if isinstance(err, OSError) and err.strerror:
        return f"{err.strerror}: {err.filename}" if err.filename else err.strerror
    return str(err)


def problem_row(folder, problem):
    """The row of a project that can't be read: every key of a good row, plus "problem".
    working_on carries the same text, so the list shows it where the eye goes."""
    return {**FIELDS, "title": folder.name, "goal": "", "id": folder.name, "status": "active",
            "shown_status": "active", "working_on": problem, "next": "", "milestones_done": 0,
            "milestones_total": 0, "blocked_by": "", "blockers": [],
            "blocked": False, "days_ago": 0, "quiet": False, "linked": False, "ready": "", "git": None,
            "git_text": "", "notes_behind": False, "history": [], "problem": problem}


# ---------- the card: its pages and its files; the Completed tab ----------

COMPLETED = "completed_projects"     # the brain folder that holds one folder per finished project
FILE_FOLDERS = ("meetings", "drafts", "raw")      # a card's files; its pages are the .md files next to overview.md


def find_project(brain, name, where=PROJECTS):
    """projects/NAME/ (or completed_projects/NAME/) when it holds an overview.md, else None.
    Only a plain name: "../x" or "a/b" never reaches another folder."""
    if not notes.plain_name(name):
        return None
    folder = Path(brain) / where / name
    return folder if (folder / OVERVIEW).is_file() else None


def page_names(folder):
    """The names of the project's pages: the .md files in its folder, A to Z (capitals don't count)."""
    return [path.name for path in sorted(Path(folder).iterdir(), key=notes.by_name)
            if path.is_file() and path.suffix.casefold() == ".md" and not path.name.startswith(".")]


def page_path(folder, name):
    """folder/name when name is one of the project's pages (see page_names), else None."""
    return Path(folder) / name if notes.plain_name(name) and name in page_names(folder) else None


def list_files(folder):
    """{"meetings": [...], "drafts": [...], "raw": [...]}: each file as {"name", "size"}, newest name first."""
    files = {}
    for dir in FILE_FOLDERS:
        path = Path(folder) / dir
        found = path.iterdir() if path.is_dir() else []
        files[dir] = [{"name": f.name, "size": f.stat().st_size}
                      for f in sorted(found, key=notes.by_name, reverse=True)
                      if f.is_file() and not f.name.startswith(".")]
    return files


def file_path(folder, dir, name):
    """folder/dir/name, or None when dir is not one of FILE_FOLDERS or name is not a plain, visible file name."""
    if dir not in FILE_FOLDERS or not notes.plain_name(name):
        return None
    return Path(folder) / dir / name


def list_completed(brain):
    """The Completed tab: every folder in completed_projects/ that holds an overview.md, last finished first.

    A row: id, title, jira, finished (the newest ## Last update date, else the overview's own date) and ended
    (that line's text, else "Completed"). A folder that can't be read is left out and logged: one bad page must
    not blank the dashboard.
    """
    try:
        folders = project_folders_in(Path(brain) / COMPLETED)
    except OSError as err:
        notes.log_once(f"Completed tab: {brain}", f"can't open {COMPLETED}, the tab shows nothing ({err.strerror or err})")
        return []
    found = []
    for folder in folders:
        try:
            fields = read_overview(folder)
            try:
                history = read_history(page_text(folder, HANDOFF))
            except FileNotFoundError:
                history = []
            last = next((entry for entry in history if entry["date"]), None)
            finished = last["date"] if last else f"{datetime.fromtimestamp((folder / OVERVIEW).stat().st_mtime):%Y-%m-%d}"
            found.append({"id": folder.name, "title": fields["title"], "jira": fields["jira"],
                          "finished": finished, "ended": last["text"] if last else "Completed"})
            notes.log_once(f"Completed tab: {folder}", None)
        except (OSError, PageProblem) as err:
            notes.log_once(f"Completed tab: {folder}", f"left out, can't read it ({err})")
    return sorted(found, key=lambda row: row["finished"], reverse=True)


# ---------- writing the pages ----------

TITLE_MARKS = "[]()|"                # these would break the shape of an index line
STARTER_HANDOFF = "# {}: handoff\n\n## Now working on\n## Next up\n## Last update\n"
SECRET_REFUSED = ("Not saved: {what} looks like it holds {kind}. A secret never goes into the second brain: take it "
                  "out (keep it in your password manager), then try again.")


def refuse_secret(text, what="the text"):
    """ValueError in plain words when the text has the shape of a secret (second_brain.find_secret): the dashboard
    never writes one into the brain (M1 review, note 2). Nothing is written by the caller then."""
    kind = second_brain.find_secret(str(text))
    if kind:
        raise ValueError(SECRET_REFUSED.format(what=what, kind=kind))


def card_stamp(folder):
    """The version of the two pages the card saves into, overview.md and handoff.md, as one text. If it differs
    later, someone else saved one of them since the card read them. A page that is not there counts as "-"."""
    parts = []
    for name in (OVERVIEW, HANDOFF):
        try:
            parts.append(notes.file_stamp(Path(folder) / name))
        except FileNotFoundError:
            parts.append("-")
    return "|".join(parts)


def new_project(brain, name, title="", goal="", repo="", jira=""):
    """Make projects/NAME/ with its overview.md, and its one line in index.md. Returns the folder.

    FileExistsError when something with that name is there: nothing is touched.
    ValueError for a name the index can't hold (empty, a path, a space, a bracket), or a title or goal that holds a
    secret (refuse_secret): nothing is made.
    second_brain.BrainError when index.md can't be read or has no `## projects` heading: nothing is made.
    A page that can't be saved (notes.Locked, OSError) takes back the folder made here.
    """
    brain = Path(brain)
    if not notes.plain_name(name) or any(mark.isspace() or mark in TITLE_MARKS for mark in name):
        raise ValueError(f'"{name}" can\'t be a project name: use letters, digits, - and _ (no spaces, no brackets).')
    title = " ".join("".join(" " if mark in TITLE_MARKS else mark for mark in title).split()) or name
    # A line starting with "#" gets a "\" in front, so it can't become a heading that ends the Goal (goal_of).
    goal = "\n".join(("\\" + line.lstrip()) if line.lstrip().startswith("#") else line.rstrip()
                     for line in goal.strip().splitlines())
    refuse_secret(title, "the name")
    refuse_secret(goal, "the goal")
    index_text, index = second_brain.read_text(brain), second_brain.read_index(brain)
    heading = next((found for found in index["categories"] if found.casefold() == PROJECTS), None)
    if heading is None:
        raise second_brain.BrainError(f"{second_brain.INDEX} has no `## {PROJECTS}` heading: add it, with a "
                                      "`Holds:` line under it, then try again.")
    folder = brain / PROJECTS / name
    folder.mkdir(parents=True)              # fails if taken: we never write into a folder we did not make
    values = {**FIELDS, "title": title, "jira": " ".join(jira.split()), "repo": " ".join(repo.split())}
    fields = "".join(f"{key}: {value}\n" if value else f"{key}:\n" for key, value in values.items())
    summary = next((line.strip() for line in goal.splitlines() if line.strip()), f"the project {name}.")
    entry = f"- [{title if title == name else f'{title} | {name}'}]({PROJECTS}/{name}/{OVERVIEW}): {summary}"
    try:
        notes.safe_write(folder / OVERVIEW, f"---\n{fields}---\n\n{GOAL_HEADING}\n{goal}\n")
        notes.safe_write(brain / second_brain.INDEX, second_brain.with_index_line(index_text, index, heading, entry))
    except (OSError, ValueError) as err:
        log.warning("New project %s not made, its folder is taken back: %s", name, err)
        shutil.rmtree(folder, ignore_errors=True)       # only the folder we just made
        raise
    return folder


def set_overview(folder, changes):
    """Write only these fields ({"priority": "high"}) into overview.md. Every other line stays as it is.
    ValueError for a priority that is not one of PRIORITIES, or a value that holds a secret: nothing is written.
    notes.Locked when another program has the page open: it is left as it was."""
    changes = dict(changes)
    for key, value in changes.items():
        refuse_secret(value, f"the {key.replace('_', ' ')}")
    if "priority" in changes:
        changes["priority"] = str(changes["priority"]).strip().casefold()
        if changes["priority"] not in PRIORITIES:
            raise ValueError(f'A priority is critical, high or normal, not "{changes["priority"]}". Pick one of the three.')
    notes.safe_write(Path(folder) / OVERVIEW, notes.set_fields(page_text(folder, OVERVIEW), changes))


def handoff_lines(folder):
    """handoff.md's lines. A project folder with no handoff.md yet gives the starter: the title and the three
    headings. FileNotFoundError when the project folder itself is not there."""
    folder = Path(folder)
    try:
        return page_text(folder, HANDOFF).splitlines()
    except FileNotFoundError:
        if not folder.is_dir():
            raise
        return STARTER_HANDOFF.format(folder.name).splitlines()


def heading_line(lines, key):
    """The line number of the handoff heading read for this key ("now", "next", "last"), added at the end when the
    page lacks it. The last one counts when a page has it twice, as for read_handoff."""
    found = [number for number, line in enumerate(lines) if section_key(line) == key]
    if not found:
        lines += ["", HEADINGS[key]]
        return len(lines) - 1
    return found[-1]


def add_update(folder, text, day):
    """Add "- YYYY-MM-DD — text" as the first line under ## Last update of handoff.md. day = a date.

    The text goes on one line. handoff.md is made, with the three headings, when the project has none yet.
    notes.Locked when another program has the page open: it is left as it was. ValueError for a text that holds a
    secret: nothing is written.
    """
    refuse_secret(text)
    lines = handoff_lines(folder)
    lines.insert(heading_line(lines, "last") + 1, f"- {day:%Y-%m-%d} — {' '.join(text.split())}")
    notes.safe_write(Path(folder) / HANDOFF, "\n".join(lines) + "\n")


def set_section(folder, heading, text):
    """Replace the text under ## Now working on or ## Next up of handoff.md (heading: with or without "## ").

    Every other line stays, and so do the empty lines the section ended with. handoff.md is made when the project
    has none yet. ValueError for any other heading (## Last update only grows, through add_update), or for a text
    that holds a secret: nothing is written.
    """
    key = SECTIONS.get(heading.lstrip("#").strip().lower())
    if key not in ("now", "next"):
        raise ValueError(f"set_section changes {HEADINGS['now']} or {HEADINGS['next']}, not {heading}.")
    refuse_secret(text)
    lines = handoff_lines(folder)
    start = heading_line(lines, key) + 1
    end = next((number for number in range(start, len(lines)) if section_key(lines[number]) is not None), len(lines))
    empty_tail = 0                      # how many empty lines the section ends with now
    while empty_tail < end - start and not lines[end - 1 - empty_tail].strip():
        empty_tail += 1
    lines[start:end] = text.strip().splitlines() + [""] * empty_tail
    notes.safe_write(Path(folder) / HANDOFF, "\n".join(lines) + "\n")


# ---------- the check: do work_repos and the brain fit together ----------

# Notes that belong in a project's brain folder, not in its repo. Capitals don't count.
NOTE_FILES = ("requirements.md", "PLAN.md", "review-notes.md", "tracking_log.md", "ticket.md", "TODO.md",
              "GLOSSARY.md")
NOTE_FOLDERS = ("handoffs", "COMPLETED_HANDOFFS", "meetings", "drafts", "old", "docs/research", "docs/decisions",
                "docs/design")
NOTES_IN_REPO = NOTE_FILES + NOTE_FOLDERS
GLOSSARY = "GLOSSARY.md"


def same(path):
    """A folder's full path in one spelling, so two ways to write it compare equal (Windows: capitals don't count)."""
    return os.path.normcase(str(Path(path).resolve()))


def found_in(repo, name):
    """Where this NOTES_IN_REPO name is in the repo, spelled as it is on disk, or None. Capitals don't count."""
    place = Path(repo)
    for part in name.split("/"):
        try:
            place = next((inside for inside in place.iterdir() if inside.name.casefold() == part.casefold()), None)
        except OSError:
            return None
        if place is None:
            return None
    return place if (place.is_file() if name in NOTE_FILES else place.is_dir()) else None


def check(brain, work_repos):
    """What does not fit between work_repos and the brain: one plain line per problem. [] = all fits.

    1. a folder in work_repos with no projects/NAME/ (hidden folders, names that start with _ and loose files
       are no project folders)
    2. a project that is not an idea, whose repo is not there
    3. a NOTES_IN_REPO name found in a project's repo
    4. a GLOSSARY.md at the top of work_repos
    Also: a folder the settings name that is not there, a project page that can't be read, and a repo: line
    that is no full path.
    """
    brain, work_repos = Path(brain), Path(work_repos)
    if not brain.is_dir():
        return [f"The second brain folder {brain} is not there: check brain_folder= in settings.ini."]
    try:
        places = sorted(work_repos.iterdir(), key=notes.by_name)
    except OSError as err:
        log.warning("Check: could not list %s (%s)", work_repos, err)
        return [f"Could not open the work_repos folder {work_repos} ({err.strerror or 'it is not there'}): "
                "check work_repos_folder= in settings.ini."]
    by_name, elsewhere, away, left_notes, bad_pages = {}, set(), [], [], []
    for folder in project_folders(brain):
        name = folder.name
        by_name[name.casefold()] = name         # every brain folder, found by its name without capitals
        try:
            repo_line = read_overview(folder)["repo"]
            repo = repo_of(folder, work_repos)
        except PageProblem as err:
            log.warning("Check: %s", err)
            bad_pages.append(str(err))
            continue
        if repo is None:                        # work_repos is set here, so: its repo: line is no full path
            bad_pages.append(f"The repo: line in {PROJECTS}/{name}/{OVERVIEW} is not a full path ({repo_line}): "
                             f"write the full path, or empty the line to use work_repos/{name}.")
            continue
        if repo_line:
            elsewhere.add(same(repo))           # a folder named on a repo: line has its brain folder, whatever its name
        if not repo.is_dir():
            if not is_idea(folder, work_repos):
                away.append(f"The project {name} has no repo: {repo} is not there. Bring the folder back, or fix "
                            f"the repo: line in {PROJECTS}/{name}/{OVERVIEW}, or complete the project.")
            continue
        for note in NOTES_IN_REPO:
            found = found_in(repo, note)
            if found:
                left_notes.append(f"The repo {repo} still holds {found.relative_to(repo)}: notes belong in the "
                                  f"second brain. Move it into {PROJECTS}/{name}/.")
    no_brain_folder = []
    for place in places:
        if not place.is_dir() or place.name.startswith((".", "_")) or same(place) in elsewhere:
            continue
        brain_name = by_name.get(place.name.casefold())
        if brain_name is None:
            no_brain_folder.append(f"work_repos has the folder {place.name}, and the second brain has no "
                                   f"{PROJECTS}/{place.name}/ with an {OVERVIEW}: make it, or move the folder out "
                                   "of work_repos.")
        elif brain_name != place.name:          # letter for letter, on every laptop (Windows folds capitals itself)
            no_brain_folder.append(f"The brain folder {PROJECTS}/{brain_name}/ and the folder {place.name} in "
                                   "work_repos differ in capitals: rename one, so both have the same letters.")
    glossary = [f"{place.name} is at the top of work_repos: the team words go at the top of the second brain. "
                f"Move it to {brain / GLOSSARY}."
                for place in places if place.is_file() and place.name.casefold() == GLOSSARY.casefold()]
    return no_brain_folder + away + left_notes + glossary + bad_pages


# ---------- command line ----------

def main(argv, settings_path=notes.SETTINGS_FILE):
    """`check`: print each problem (see check), then "N problems". Returns 0 only for "0 problems", else 1.
    The folders come from settings.ini: brain_folder= and work_repos_folder=."""
    parser = argparse.ArgumentParser(prog="brain_projects.py",
                                     description="Check that work_repos and the second brain fit together.")
    parser.add_argument("action", choices=["check"])
    parser.parse_args(argv)
    try:
        settings = notes.load_settings(settings_path)
    except SystemExit as err:
        return fail(str(err))
    brain, problem = second_brain.brain_folder(settings)
    if brain is None:
        return fail(problem)
    work_repos = settings.get("work_repos_folder", "").strip()
    if not work_repos:
        return fail("settings.ini has no work_repos_folder=. Add it: the folder that holds your project folders.")
    problems = check(brain, work_repos)
    for line in problems:
        print(line)
    print(f"{len(problems)} problem{'' if len(problems) == 1 else 's'}")
    return 1 if problems else 0


def fail(message):
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main(sys.argv[1:]))
