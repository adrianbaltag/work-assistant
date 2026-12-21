"""The one-time move: a project's notes leave its repo (and its dashboard card) and go into the second brain.

    python tools/move_to_brain.py REPO --dry-run      prints the list, changes nothing
    python tools/move_to_brain.py REPO                moves one project's notes
    python tools/move_to_brain.py --finished [--dry-run]   every card in the cards folder's _archive/
    python tools/move_to_brain.py --shared [--dry-run]     the To do list, the Ideas list, the team words (the old
                                                           index line that pointed at them goes), the open items

The folders come from settings.ini: brain_folder=, work_repos_folder= and projects_folder= (the old cards folder,
read by this tool only).

What becomes what, for one project (brain folder projects/NAME/, or completed_projects/NAME/ for a finished one):
    the card note.md              -> overview.md (title, priority, tags, jira, my_blocker, the Goal; repo: only when
                                     the repo is not work_repos/NAME). No card: title = the folder name.
    handoffs/HANDOFF.md, else tracking_log.md -> handoff.md, every line kept, only the title line changes
    requirements.md, review-notes.md -> as they are; PLAN.md -> plan.md; ticket.md -> the pasted ticket at the end
                                     of requirements.md
    meetings/, drafts/ keep their names; docs/decisions/ -> decisions/; the card's sessions/ -> meetings/, raw/ -> raw/
    every other notes name (brain_projects.NOTES_IN_REPO) -> raw/<its old path>
    a card History line you typed that the handoff lacks -> under ## Last update, by its date
    the old brain page projects/name.md -> raw/ in the folder (completed_projects/name.md -> story.md), its index line goes
    the repo's CLAUDE.md gets one line naming the brain folder; its lines naming a moved file are printed
A brain page that is there is never overwritten: the same text = nothing to do, other text = the moved file goes to
raw/<its old path>. The card files are copied (the cards folder goes as a whole later); the repo's files leave it.

The order of a real run: the brain pages; in the repo `git rm` the tracked files it moved and `git add CLAUDE.md`,
then one commit "Notes moved to the second brain" that holds only these paths; the Last update line "notes moved to
the second brain"; a commit of the brain's new files by name when the brain is a git repo. A failure before the repo
commit puts the repo files back and takes back every brain change of this run.
"""
import argparse
import logging
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))     # run as a script: find notes.py etc.

import brain_projects as bp     # noqa: E402
import notes                    # noqa: E402
import second_brain as sb       # noqa: E402
import todos                    # noqa: E402
from convert_ticket_folder import requirements_with_ticket     # noqa: E402

log = logging.getLogger("move_to_brain")
log.addHandler(logging.NullHandler())       # the plain errors are printed by main(); the log is for whoever sets it up

REPO_COMMIT = "Notes moved to the second brain"
MOVED_LINE = "notes moved to the second brain"
OPEN, DONE = "projects", "completed_projects"
JUNK = {".ds_store", "desktop.ini", "thumbs.db"}      # made by the system: deleted with their folder, never moved
GIT_SECONDS = 60
STAMP = re.compile(r"^\d\d/\d\d/\d{4} \d\d:\d\d E[SD]T:\s*")      # "12/18/2026 22:03 EST: " before a handoff line
NOTHING = {"none", "nothing", "none yet", "nothing yet",          # a whole ## Open line that says no more than this
           "none open", "nothing open", "nothing is open", "no open items"}    # is no To do item (fix 12/20/2026)


class MoveError(Exception):
    """A plain-English reason the move stopped. The message says what to do."""


# ---------- small file and git helpers ----------

def write_bytes(path, data):
    """Save the file whole or not at all: a side file first, then one swap."""
    path = Path(path)
    side = path.with_name(f".{path.name}.moving")
    try:
        side.write_bytes(data)
        os.replace(side, path)
    except OSError:
        side.unlink(missing_ok=True)
        raise


def read_bytes(path):
    """The file's bytes, None when it is not there."""
    try:
        return Path(path).read_bytes()
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return None


def as_text(data, shown):
    """UTF-8 text of a file's bytes (a BOM is dropped). MoveError when it is not UTF-8."""
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise MoveError(f"{shown} is not saved as UTF-8, so it can't be read. Open it in Notepad, choose File > "
                        "Save As, set Encoding to UTF-8, save it over the same file, then run this again. "
                        "Nothing was moved.") from None


def git(repo, *args):
    """What one git command printed. MoveError (plain English) when it fails."""
    try:
        done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, encoding="utf-8",
                              errors="replace", stdin=subprocess.DEVNULL, timeout=GIT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as err:
        log.error("git %s in %s did not run: %s", args[0], repo, err)
        raise MoveError(f"git did not run in {repo} ({err}). Check that git is installed, then try again.") from err
    if done.returncode != 0:
        said = (done.stderr or done.stdout or "").strip()
        log.error("git %s in %s failed: %s", args[0], repo, said)
        raise MoveError(f"git {args[0]} failed in {repo}: {said or f'exit code {done.returncode}'}")
    return done.stdout


def is_git_repo(folder):
    return folder is not None and (Path(folder) / ".git").exists()


def files_under(folder):
    """Every file under folder, A to Z, .git left out."""
    return sorted((p for p in Path(folder).rglob("*") if p.is_file() and ".git" not in p.relative_to(folder).parts),
                  key=lambda p: p.as_posix().casefold())


# ---------- the plan of one move ----------

@dataclass
class Page:
    rel: str            # where it goes, inside the brain folder of the project (or the brain, for --shared)
    data: bytes
    source: str         # what it came from, as the list shows it
    note: str = ""      # e.g. "(title line changed)"


@dataclass
class Plan:
    name: str
    home: Path                  # the brain folder these pages go into
    brain: Path
    repo: Path = None
    pages: list = field(default_factory=list)          # Page: to write
    same: list = field(default_factory=list)           # (source, rel): already in the brain with the same text
    history: list = field(default_factory=list)        # the card's lines you typed, added under ## Last update
    tracked: list = field(default_factory=list)        # repo paths (posix) that leave in the commit
    untracked: list = field(default_factory=list)      # repo paths that leave without git
    junk: list = field(default_factory=list)           # repo paths of system files in note folders: deleted
    unsaved: set = field(default_factory=set)
    note_dirs: list = field(default_factory=list)      # repo note folders, removed when empty after the move
    brain_leaves: list = field(default_factory=list)   # brain paths (relative to the brain) that leave their place
    index: str = None                                  # index.md's new text, None = no change (for the list)
    index_of: tuple = ()                               # what index_with needs, to work it out again at the write
    claude_md: str = None                              # CLAUDE.md's new text, None = no change
    claude_names: list = field(default_factory=list)   # (line number, line) naming a moved file
    kept: list = field(default_factory=list)           # plain lines: left as they are, and why

    def taken(self, rel):
        return any(p.rel.casefold() == rel.casefold() for p in self.pages)

    def place(self, source, rel, data, note="", raw=None):
        """Plan one page. Already there with the same bytes: nothing. Other bytes (or planned twice): raw/<raw>."""
        there = read_bytes(self.home / rel)
        if there is None and not self.taken(rel):
            self.pages.append(Page(rel, data, source, note))
            return
        if there == data:
            self.same.append((source, rel))
            return
        raw = raw or source
        target = f"raw/{raw}"
        number = 1
        while True:
            there = read_bytes(self.home / target)
            if there == (original := self.original.get(source, data)):
                self.same.append((source, target))
                return
            if there is None and not self.taken(target):
                break
            number += 1
            stem, dot, ext = raw.rpartition(".")
            target = f"raw/{stem} ({number}).{ext}" if dot else f"raw/{raw} ({number})"
        self.pages.append(Page(target, original, source, f"(the brain has its own {rel}: kept)"))

    original: dict = field(default_factory=dict)       # source -> its own bytes, when the page is a changed copy


def target_of(rel):
    """Where a repo notes file goes in the project's brain folder. rel = its path in the repo, as on disk."""
    parts = rel.split("/")
    top = parts[0].casefold()
    if len(parts) == 1 and top in ("requirements.md", "review-notes.md"):
        return top
    if len(parts) == 1 and top == "plan.md":
        return "plan.md"
    if top in ("meetings", "drafts") and len(parts) > 1:
        return "/".join([top, *parts[1:]])
    if top == "docs" and len(parts) > 2 and parts[1].casefold() == "decisions":
        return "/".join(["decisions", *parts[2:]])
    return f"raw/{rel}"


def retitled(text, name):
    """The handoff text with its title line changed to "# NAME: handoff" (added when it has no title line)."""
    lines = text.splitlines()
    title = f"# {name}: handoff"
    if lines and lines[0].startswith("# "):
        lines[0] = title
    else:
        lines = [title, ""] + lines
    return "\n".join(lines) + "\n"


def typed_history(card_text):
    """The card's History lines you typed, as (date, text), newest first."""
    return [(h["date"], h["text"]) for h in notes.read_history(card_text) if h["who"] == "you" and h["date"]]


def with_history(text, lines):
    """The handoff with each (date, text) the Last update section lacks put in by its date, in the section's own order
    (newest first, or oldest first in an old log whose first date is older than its last): above the first line that
    comes after it. The section's own lines keep their order."""
    entries = [bp.last_update(line) or (None, "") for line in bp.sections_of(text).get("last", [])]
    have = {(d, bp.plain(t).casefold()) for d, t in entries}
    missing = [(d, t) for d, t in lines if (d, bp.plain(t).casefold()) not in have]
    if not missing:
        return text, []
    dates = [d for d, _ in entries if d]
    oldest_first = len(dates) > 1 and dates[0] < dates[-1]
    rows = text.splitlines()
    start = bp.heading_line(rows, "last") + 1
    for d, t in missing:
        end = next((n for n in range(start, len(rows)) if rows[n].startswith("#")), len(rows))
        after = (n for n in range(start, end) if (entry := bp.last_update(rows[n])) and entry[0]
                 and (entry[0] > d if oldest_first else entry[0] < d))
        last_line = max((n for n in range(start, end) if rows[n].strip()), default=start - 1)
        rows.insert(next(after, last_line + 1), f"- {d} — {' '.join(t.split())}")
    return "\n".join(rows) + "\n", missing


def overview_text(values, goal):
    """overview.md: the fields between two "---" lines, then ## Goal (the shape brain_projects reads)."""
    fields = "".join(f"{key}: {values[key]}\n" if values[key] else f"{key}:\n" for key in bp.FIELDS)
    return f"---\n{fields}---\n\n{bp.GOAL_HEADING}\n{goal}\n" if goal else f"---\n{fields}---\n\n{bp.GOAL_HEADING}\n"


def card_overview(card_text, name, repo_line):
    """(overview.md text, its title, its goal) from the card's text (None = no card)."""
    fields, body = notes.parse_note(card_text) if card_text is not None else ({}, "")
    values = {key: " ".join(fields.get(key, "").split()) for key in bp.FIELDS}
    values["title"] = values["title"] or name
    priority = values["priority"].casefold()
    values["priority"] = priority if priority in bp.PRIORITIES else bp.FIELDS["priority"]
    values["repo"] = repo_line
    has_goal = any(line.strip().casefold() == bp.GOAL_HEADING.casefold() for line in body.splitlines())
    goal = bp.goal_of(body) if has_goal else ""
    return overview_text(values, goal), values["title"], goal


def index_with(text, kind, name, title, goal, old_links):
    """index.md with the old pages' lines gone and one line for the folder under ## kind (when it has none yet)."""
    link = f"{kind}/{name}/{bp.OVERVIEW}"
    lines = [line for line in text.splitlines()
             if not ((m := sb.PAGE_LINE.match(line.rstrip())) and m["link"].casefold() in old_links)]
    if any((m := sb.PAGE_LINE.match(line.rstrip())) and m["link"].casefold() == link.casefold() for line in lines):
        return "\n".join(lines) + "\n"
    at = next((n for n, line in enumerate(lines) if line.strip().casefold() == f"## {kind}"), None)
    if at is None:
        raise MoveError(f"{sb.INDEX} in the second brain has no `## {kind}` heading: add it, with a `Holds:` line "
                        "under it, then run this again. Nothing was moved.")
    end = next((n for n in range(at + 1, len(lines)) if sb.HEADING.match(lines[n])), len(lines))
    last = max(n for n in range(at, end) if lines[n].strip())
    title = " ".join("".join(" " if c in bp.TITLE_MARKS else c for c in title).split()) or name
    summary = next((line.strip() for line in goal.splitlines() if line.strip()), f"the project {name}.")
    lines.insert(last + 1, f"- [{title if title == name else f'{title} | {name}'}]({link}): {summary}")
    return "\n".join(lines) + "\n"


def plan_project(brain, name, repo, card, kind, repo_line):
    """What one project's move would do (nothing is changed here). card = the card's folder or None."""
    brain = Path(brain)
    plan = Plan(name=name, home=brain / kind / name, brain=brain, repo=repo)
    card_file = Path(card) / notes.NOTE_FILE if card else None
    card_text = as_text(card_file.read_bytes(), f"the card {card_file}") if card_file and card_file.is_file() else None

    # The repo's notes files, as on disk.
    leaving = []                                        # (rel, bytes)
    if repo is not None:
        tracked = set(git(repo, "ls-files", "-z").split("\0")) if is_git_repo(repo) else set()
        if tracked:
            for entry in git(repo, "status", "--porcelain", "-z", "--untracked-files=no").split("\0"):
                if len(entry) > 3:
                    plan.unsaved.add(entry[3:])
        for note in bp.NOTES_IN_REPO:
            found = bp.found_in(repo, note)
            if found is None:
                continue
            if found.is_dir():
                plan.note_dirs.append(found)
            for file in ([found] if found.is_file() else files_under(found)):
                rel = file.relative_to(repo).as_posix()
                if file.name.casefold() in JUNK:
                    plan.junk.append(rel)
                    continue
                leaving.append((rel, file.read_bytes()))
                (plan.tracked if rel in tracked else plan.untracked).append(rel)
    found = {rel.casefold(): (rel, data) for rel, data in leaving}

    # The handoff, the requirements with the ticket, then every other file.
    handoff_from = found.get("handoffs/handoff.md") or found.get("tracking_log.md")
    ticket = found.get("ticket.md")
    requirements = found.get("requirements.md")
    done = set()
    if handoff_from:
        rel, data = handoff_from
        plan.original[rel] = data
        plan.place(rel, bp.HANDOFF, retitled(as_text(data, rel), name).encode("utf-8"), "(title line changed)")
        done.add(rel)
    if ticket:
        old = as_text(requirements[1], requirements[0]) if requirements else None
        new = requirements_with_ticket(old, name, as_text(ticket[1], ticket[0]))
        if new is not None:                             # the joined page goes wherever it lands: the ticket with it
            source = requirements[0] if requirements else ticket[0]
            plan.place(source, bp.REQUIREMENTS, new.encode("utf-8"), "(with the pasted ticket from ticket.md)")
            landed = next((p.rel for p in plan.pages if p.source == source),
                          next((rel for s, rel in plan.same if s == source), bp.REQUIREMENTS))
            if source != ticket[0]:
                plan.same.append((ticket[0], f"{landed}  (the pasted ticket, at the end)"))
            done.update({ticket[0], source})
    for rel, data in leaving:
        if rel not in done:
            plan.place(rel, target_of(rel), data)

    # The card: the overview, its files (copied), the History lines you typed.
    overview, title, goal = card_overview(card_text, name, repo_line)
    plan.place("card note.md", bp.OVERVIEW, overview.encode("utf-8"), raw="note.md")
    if card_text is not None:
        plan.original["card note.md"] = card_file.read_bytes()
    if card:
        for folder, into in (("sessions", "meetings"), ("raw", "raw")):
            if (Path(card) / folder).is_dir():
                for file in files_under(Path(card) / folder):
                    if file.name.casefold() not in JUNK:
                        inside = file.relative_to(Path(card) / folder).as_posix()
                        plan.place(f"card {folder}/{inside}", f"{into}/{inside}", file.read_bytes(),
                                   raw=f"{folder}/{inside}")
    lines = typed_history(card_text) if card_text is not None else []
    planned = next((p for p in plan.pages if p.rel == bp.HANDOFF), None)
    there = read_bytes(plan.home / bp.HANDOFF)
    base = planned.data if planned else there
    if lines:
        text = as_text(base, bp.HANDOFF) if base is not None else bp.STARTER_HANDOFF.format(name)
        text, plan.history = with_history(text, lines)
        if plan.history:
            if planned:
                planned.data = text.encode("utf-8")
            else:
                plan.pages.append(Page(bp.HANDOFF, text.encode("utf-8"), "the card's History", "(lines you typed)"))

    # The old brain pages, and the index.
    old_links = set()
    for category in (OPEN, DONE):
        page = sb.find_page(brain / category, f"{name}.md")
        if page is None:
            continue
        rel = f"{category}/{page.name}"
        into = "story.md" if kind == DONE and category == DONE else f"raw/{page.name}"
        plan.place(f"brain {rel}", into, page.read_bytes(), raw=page.name)
        plan.brain_leaves.append(rel)
        old_links.add(rel.casefold())
    plan.index_of = (kind, name, title, goal, old_links)
    index = sb.read_text(brain)
    new_index = index_with(index, *plan.index_of)
    plan.index = new_index if new_index != index else None

    # The repo's CLAUDE.md.
    if repo is not None:
        line = f"Notes for this project (requirements, plan, handoff): second brain, {kind}/{name}/."
        claude = Path(repo) / "CLAUDE.md"
        old = as_text(claude.read_bytes(), "CLAUDE.md") if claude.is_file() else None
        if old is None or line not in old.splitlines():
            plan.claude_md = (old.rstrip("\n") + "\n\n" if old and old.strip() else "") + line + "\n"
        names = {rel.split("/")[-1].casefold() for rel, _ in leaving} | {rel.split("/")[0].casefold()
                                                                        for rel, _ in leaving if "/" in rel}
        for number, said in enumerate((old or "").splitlines(), start=1):
            if said != line and any(n in said.casefold() for n in names):
                plan.claude_names.append((number, said))
    return plan


# ---------- the list ----------

def describe(plan, kind):
    """The plain list of what this move does, one line each."""
    out = [f"{plan.name}: its notes go to {plan.home}"]
    if plan.pages:
        out.append("Into the brain:")
        for p in plan.pages:
            extra = "  (unsaved changes: the brain gets the newest text)" if p.source in plan.unsaved else ""
            out.append(f"  {p.source}  ->  {p.rel}{'  ' + p.note if p.note else ''}{extra}")
    if plan.same:
        out.append("Already in the brain, or joined into another page:")
        out += [f"  {source}  ->  {rel}" for source, rel in plan.same]
    if plan.history:
        out.append(f"The card's History lines you typed  ->  {bp.HANDOFF}, ## Last update:")
        out += [f"  - {d} — {t}" for d, t in plan.history]
    overview = next((p for p in plan.pages if p.rel == bp.OVERVIEW), None)
    if overview:
        out.append(f"What {bp.OVERVIEW} will say:")
        out += [f"  {line}" for line in overview.data.decode("utf-8").splitlines()]
    if plan.brain_leaves:
        out.append("Old brain pages that move into the folder: " + ", ".join(plan.brain_leaves))
    if plan.index is not None:
        out.append(f"{sb.INDEX}: one line for {kind}/{plan.name}/ (the old page lines go)")
    if plan.tracked:
        out.append(f'Leave the repo in one commit "{REPO_COMMIT}" (git keeps them):')
        out += [f"  {rel}" for rel in plan.tracked]
    if plan.untracked:
        out.append("Not in git, so they leave the repo without a commit:")
        out += [f"  {rel}" for rel in plan.untracked]
    if plan.junk:
        out.append("System files in those folders, deleted: " + ", ".join(plan.junk))
    if plan.claude_md is not None:
        out.append(f"CLAUDE.md gets the line: {plan.claude_md.splitlines()[-1]}")
    if plan.claude_names:
        out.append("CLAUDE.md lines that name a moved file (fix them by hand):")
        out += [f"  {number}: {said}" for number, said in plan.claude_names]
    if plan.repo is not None:
        out.append("Stays in the repo: everything else (code, tests, README.md, docs/diagrams/, queries/, data/).")
    if not (plan.pages or plan.history or plan.index or plan.tracked or plan.untracked or plan.claude_md):
        out.append("Nothing to move: it is all in the brain already.")
    return out


# ---------- doing it, all or nothing ----------

class Undo:
    """What a run changed, so a failure can put it back, newest change first."""

    def __init__(self):
        self.files = []         # (path, bytes before or None)
        self.dirs = []          # folders this run made

    def mkdir(self, folder):
        missing = [p for p in [folder, *folder.parents] if not p.exists()]
        for p in reversed(missing):
            p.mkdir()
            self.dirs.append(p)

    def write(self, path, data):
        path = Path(path)
        self.mkdir(path.parent)
        before = read_bytes(path)
        write_bytes(path, data)
        self.files.append((path, before))

    def remove(self, path):
        path = Path(path)
        before = path.read_bytes()
        path.unlink()
        self.files.append((path, before))

    def back(self):
        for path, before in reversed(self.files):
            try:
                if before is None:
                    path.unlink(missing_ok=True)
                else:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    write_bytes(path, before)
            except OSError as err:
                log.error("Could not put %s back: %s", path, err)
        for folder in reversed(self.dirs):
            shutil.rmtree(folder, ignore_errors=True)


def explain(err, what):
    if isinstance(err, MoveError):
        return str(err)
    return (f"Could not {what} ({getattr(err, 'strerror', None) or err}). If the file is open in another program, "
            "close it there, and check the folder is not read-only, then run this again. Nothing was moved.")


def run_project(plan, now):
    """Do the move. Returns the plain lines of what was done. MoveError when it stopped (all is put back)."""
    undo = Undo()
    repo = plan.repo
    leaving = plan.tracked + plan.untracked + plan.junk
    in_git = is_git_repo(repo)
    committed = False
    try:
        for p in plan.pages:
            try:
                undo.write(plan.home / p.rel, p.data)
            except OSError as err:
                raise MoveError(explain(err, f"write {Path(plan.home.name) / p.rel} in the second brain")) from err
        index = sb.read_text(plan.brain)
        new_index = index_with(index, *plan.index_of)
        if new_index != index:
            undo.write(plan.brain / sb.INDEX, new_index.encode("utf-8"))
        for rel in plan.brain_leaves:
            undo.remove(plan.brain / rel)
        if repo is not None:
            if plan.claude_md is not None:
                undo.write(repo / "CLAUDE.md", plan.claude_md.encode("utf-8"))
            for rel in leaving:
                undo.remove(repo / rel)
            for folder in sorted(plan.note_dirs, key=lambda p: -len(p.parts)):
                remove_empty(folder, repo)
            commit_paths = list(plan.tracked) + (["CLAUDE.md"] if plan.claude_md is not None else [])
            if in_git and commit_paths:
                git(repo, "add", "-A", "--", *commit_paths)
                git(repo, "commit", "-q", "-m", REPO_COMMIT, "--", *commit_paths)
                committed = True
    except (MoveError, OSError) as err:
        log.error("Move of %s stopped, putting it back: %s", plan.name, err)
        if in_git and not committed:
            paths = list(plan.tracked) + ["CLAUDE.md"]
            try:
                git(repo, "reset", "-q", "--", *[p for p in paths if (repo / p).exists() or p in plan.tracked])
            except MoveError:
                pass                                    # nothing staged yet
        undo.back()
        message = explain(err, "finish the move")
        raise MoveError(message if "Nothing was moved" in message else message + " Nothing was moved.") from err
    done = [f"Moved {len(plan.pages)} page(s) into {plan.home}."]
    if committed:
        done.append(f'The repo commit "{REPO_COMMIT}" holds the files that left it.')
    if leaving:
        bp.add_update(plan.home, MOVED_LINE, now.date())
        done.append(f'{bp.HANDOFF}: "{MOVED_LINE}" added under ## Last update.')
    paths = [f"{plan.home.relative_to(plan.brain).as_posix()}/{p.rel}" for p in plan.pages]
    if leaving:
        paths.append(f"{plan.home.relative_to(plan.brain).as_posix()}/{bp.HANDOFF}")
    paths += ([sb.INDEX] if plan.index is not None else []) + plan.brain_leaves
    done += brain_commit(plan.brain, paths, f"{plan.name}: notes moved from its repo")
    return done


def remove_empty(folder, repo):
    """Remove folder and the folders above it, up to the repo, while they are empty."""
    folder = Path(folder)
    for inside in sorted((p for p in folder.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
        if not any(inside.iterdir()):
            inside.rmdir()
    while folder != Path(repo) and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def brain_commit(brain, paths, message):
    """Commit these brain paths, by name, when the brain is a git repo. Gives the plain lines of what happened."""
    if not is_git_repo(brain) or not paths:
        return []
    paths = sorted(set(paths))
    try:
        git(brain, "add", "-A", "--", *paths)
        if not git(brain, "diff", "--cached", "--name-only", "--", *paths).strip():
            return []
        git(brain, "commit", "-q", "-m", message, "--", *paths)
    except MoveError as err:
        return [f"The brain's pages are written, but its commit failed ({err}). Commit them by hand in {brain}."]
    return [f'The brain commit "{message}" holds its new pages.']


# ---------- the shared files ----------

def open_todos(brain):
    """The open things to keep: each unticked box of an open-items topic, then each live ## Open line of a session
    handoff, as plain text, in that order."""
    found = []
    topics = brain / sb.OI_FOLDER
    if topics.is_dir():
        for file in files_under(topics):
            for line in bp.without_comments(as_text(file.read_bytes(), file.name)).splitlines():
                box = bp.BOX.fullmatch(line.strip())
                if box and box[1] == " " and box[2].strip():
                    found.append(box[2].strip())
    handoffs = brain / "session_handoffs"
    if handoffs.is_dir():
        for file in files_under(handoffs):
            section = ""
            for line in as_text(file.read_bytes(), file.name).splitlines():
                if line.startswith("## "):
                    section = line[3:].strip().casefold()
                elif section == "open" and line.startswith("- ") and not sb.MARKED.search(line):
                    text = STAMP.sub("", line[2:].strip()).strip()
                    if text and text.strip(" .").casefold() not in NOTHING:
                        found.append(text)
    return found


def plan_shared(brain, cards, work_repos):
    """What --shared would do: [(path in the brain, bytes, from where)], [files that leave], [plain lines: what stays,
    and why], [the open items added to the To do list]. An open-items file leaves only when git keeps it as it is."""
    brain = Path(brain)
    writes, leaves, kept = [], [], []

    def one(source, name):
        if source is None or not source.is_file():
            return None
        data, there = source.read_bytes(), read_bytes(brain / name)
        if there is None:
            writes.append((name, data, str(source)))
        elif there != data:
            kept.append(f"The brain has its own {name}, so {source} stays where it is: join the two by hand.")
            return None
        return source

    cards = Path(cards) if cards else None
    todo_text = None
    source = cards / todos.TODO_FILE if cards else None
    if source is not None and source.is_file():
        todo_text = as_text(source.read_bytes(), str(source))
    there = read_bytes(brain / todos.TODO_FILE)
    base = as_text(there, todos.TODO_FILE) if there is not None else (todo_text or todos.HEADER + "\n\n")
    have = {line.strip()[5:].strip().casefold() for line in base.splitlines() if todos.LINE.fullmatch(line.strip())}
    extra = []
    if there is not None and todo_text is not None and todo_text != base:
        extra += [line.strip()[5:].strip() for line in todo_text.splitlines() if todos.LINE.fullmatch(line.strip())]
    extra += open_todos(brain)
    new = [text for text in dict.fromkeys(extra) if text.casefold() not in have]
    if new:
        base = base.rstrip("\n") + "\n" + "".join(f"- [ ] {text}\n" for text in new)
    if there is None or new:
        writes.append((todos.TODO_FILE, base.encode("utf-8"), "the To do list" + (", + the open items" if new else "")))
    one(cards / "ideas.md" if cards else None, "ideas.md")
    glossary = next((p for p in Path(work_repos).iterdir() if p.is_file() and p.name.casefold() == "glossary.md"),
                    None) if work_repos and Path(work_repos).is_dir() else None
    moved = one(glossary, bp.GLOSSARY)
    if moved:
        leaves.append(glossary)
    # The old index's line points at ../GLOSSARY.md. It goes when the glossary is in the brain and none is left there
    # (a glossary that stays, beside another one in the brain, keeps it: "join the two by hand").
    if (moved or (glossary is None and (brain / bp.GLOSSARY).is_file())) and (brain / sb.INDEX).is_file():
        index = sb.read_text(brain)
        rows = index.splitlines()
        at = next((n for n, line in enumerate(rows) if line.rstrip() in (sb.GLOSSARY_LINE, sb.OLD_GLOSSARY_LINE)), None)
        if at is not None:
            del rows[at:at + (2 if at + 1 < len(rows) and not rows[at + 1].strip() else 1)]
            writes.append((sb.INDEX, ("\n".join(rows) + "\n").encode("utf-8"), "the old Team words line taken out"))
    for name in (sb.OPEN_ITEMS, sb.OI_FOLDER):
        place = brain / name
        if not place.exists():
            continue
        if not is_git_repo(brain):
            kept.append(f"{name} stays: the brain is no git repo, so nothing would keep it. Its open lines are "
                        f"in {todos.TODO_FILE}: delete it by hand after a look.")
            continue
        kept_by_git = set(git(brain, "ls-files", "-z", "--", name).split("\0")) - {""}
        changed = {entry[3:] for entry in git(brain, "status", "--porcelain", "-z", "--untracked-files=no", "--",
                                              name).split("\0") if len(entry) > 3}
        for file in ([place] if place.is_file() else files_under(place)):
            rel = file.relative_to(brain).as_posix()
            if rel in kept_by_git and rel not in changed:
                leaves.append(file)
            else:
                kept.append(f"{rel} stays: git does not keep it as it is (never committed, or changed since). Its "
                            f"open boxes are in {todos.TODO_FILE}: commit it or delete it by hand after a look.")
    return writes, leaves, kept, new


def run_shared(brain, cards, work_repos, dry_run):
    writes, leaves, kept, new = plan_shared(brain, cards, work_repos)
    out = ["Dry run: nothing is changed." if dry_run else "The shared files:"]
    out += [f"  {source}  ->  {name}" for name, _, source in writes]
    out += [f"  open item  ->  {todos.TODO_FILE}: - [ ] {text}" for text in new]
    out += [f"  leaves: {path}" for path in leaves]
    out += kept
    if not (writes or leaves):
        out.append("Nothing to move: it is all in the brain already.")
    if dry_run:
        return out
    undo = Undo()
    try:
        for name, data, _ in writes:
            undo.write(Path(brain) / name, data)
        for path in leaves:
            undo.remove(path)
        if (Path(brain) / sb.OI_FOLDER).is_dir():
            remove_empty(Path(brain) / sb.OI_FOLDER, Path(brain))
    except OSError as err:
        log.error("Shared move stopped, putting it back: %s", err)
        undo.back()
        raise MoveError(explain(err, "move the shared files")) from err
    brain = Path(brain)
    paths = [name for name, _, _ in writes] + [p.relative_to(brain).as_posix() for p in leaves if brain in p.parents]
    return out + brain_commit(brain, paths, "The shared lists moved into the brain")


# ---------- command line ----------

def main(argv=None, settings_path=notes.SETTINGS_FILE, now=None):
    """Exit code 0 = done (or a dry run), 1 = stopped, with a plain message."""
    parser = argparse.ArgumentParser(prog="move_to_brain.py", description="Move notes into the second brain, once.")
    parser.add_argument("repo", nargs="?", help="the project's repo folder")
    parser.add_argument("--finished", action="store_true", help="every card in the cards folder's _archive/")
    parser.add_argument("--shared", action="store_true", help="the To do list, Ideas, team words, open items")
    parser.add_argument("--dry-run", action="store_true", help="print the list, change nothing")
    args = parser.parse_args(argv)
    now = now or datetime.now()
    if sum(bool(x) for x in (args.repo, args.finished, args.shared)) != 1:
        return fail("Name one repo folder, or --finished, or --shared.")
    try:
        settings = notes.load_settings(settings_path)
    except SystemExit as err:
        return fail(str(err))
    brain, problem = sb.brain_folder(settings)
    if brain is None or not brain.is_dir():
        return fail(problem or f"The second brain folder {brain} is not there: check brain_folder= in settings.ini.")
    work_repos = settings.get("work_repos_folder", "").strip()
    cards = settings.get("projects_folder", "").strip() or None
    try:
        if args.shared:
            lines = run_shared(brain, cards, work_repos, args.dry_run)
        elif args.finished:
            lines = run_finished(brain, cards, args.dry_run, now)
        else:
            lines = run_one(brain, Path(args.repo).expanduser(), cards, work_repos, args.dry_run, now)
    except (MoveError, sb.BrainError) as err:
        return fail(str(err))
    print("\n".join(lines))
    return 0


def run_one(brain, repo, cards, work_repos, dry_run, now):
    if not repo.is_dir():
        raise MoveError(f"The folder {repo} is not there. Check the path, then try again.")
    name = repo.name
    in_work_repos = bool(work_repos) and bp.same(repo.parent) == bp.same(work_repos)
    card = Path(cards) / name if cards and (Path(cards) / name / notes.NOTE_FILE).is_file() else None
    plan = plan_project(brain, name, repo, card, OPEN, "" if in_work_repos else str(repo))
    lines = (["Dry run: nothing is changed."] if dry_run else []) + describe(plan, OPEN)
    return lines if dry_run else lines + run_project(plan, now)


def run_finished(brain, cards, dry_run, now):
    archive = Path(cards) / notes.ARCHIVE_FOLDER if cards else None
    if archive is None or not archive.is_dir():
        return [f"No finished projects: there is no {notes.ARCHIVE_FOLDER} folder in projects_folder= ({cards})."]
    lines = ["Dry run: nothing is changed."] if dry_run else []
    plans = []                      # every card is read and planned first: a bad one stops the run before any move
    for card in sorted(archive.iterdir(), key=notes.by_name):
        if not (card / notes.NOTE_FILE).is_file():
            continue
        name = notes.archived_name(card.name)
        fields, _ = notes.parse_note(as_text((card / notes.NOTE_FILE).read_bytes(), f"the card {card.name}"))
        prod = fields.get("prod_folder", "").strip()
        repo = Path(prod).expanduser() if prod and Path(prod).expanduser().is_dir() else None
        plans.append(plan_project(brain, name, repo, card, DONE, prod))
    for plan in plans:
        lines += describe(plan, DONE)
    if dry_run:
        return lines if plans else ["No finished projects: the archive has no cards."]
    moved = []
    for plan in plans:
        try:
            lines += run_project(plan, now)
        except MoveError as err:
            said = str(err).replace("Nothing was moved.", f"Nothing of {plan.name} was moved.")
            stop = [f"Moved before the stop: {', '.join(moved)}." if moved else "Nothing moved before the stop.",
                    f"{plan.name} stopped: {said}",
                    "Run --finished again for the rest: what moved already shows as nothing to move."]
            raise MoveError("\n".join(lines + stop)) from err
        moved.append(plan.name)
    return lines or ["No finished projects: the archive has no cards."]


def fail(message):
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main(sys.argv[1:]))
