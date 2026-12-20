"""A repo's starter files and folders, and its folder in the second brain (redesign M5).

    python ticket_start.py "<repo folder>" --key DEMO-12
    python ticket_start.py "<repo folder>" --layout python        (or --layout cold_fusion)

The clear-ticket skill runs it at its Step 0 (--key), plan-milestones at its Step 5 (--layout), both through
ticket-flow/scripts/run_ticket_start.py; bring_in.py runs it (--key) after a folder came into work_repos.
Pure Python, no Flask.

What --key makes, each only when it is missing (it never overwrites):
  - in the repo: CLAUDE.md (its Notes line names the brain folder) and .gitignore, from the shapes in the
    clear-ticket skill's STARTER-FILES.md; the folders script/, queries/, data/; not in an old ticket (code in the top folder, or a
    `Layout: old` line in CLAUDE.md): plan-milestones offers that one a tidy instead. No notes file: the notes
    (requirements.md, plan.md, handoff.md, review-notes.md) are pages in the brain folder;
  - in the brain: projects/<KEY>/ with overview.md and its index line (brain_projects.new_project), and
    handoff.md, from the same shapes; meetings/ and drafts/ go there too, when there is something to put in.
    A folder that still holds an old handoff (handoffs/HANDOFF.md or tracking_log.md) gets no starter handoff.md:
    tools/move_to_brain.py makes the brain's handoff.md from the old one, and never writes over a page that is
    there. No brain_folder= in settings.ini: skipped, with one line. A brain that can't take the folder
    (no `## projects` heading, say): said in one line, the repo's files stay.
--layout, at the plan step, which knows the language (setup rethink M30), each only when it is missing:
  - python: script/src/ (main.py and its modules go here; job_kit.py copied in), script/standalone/ (glue.py writes
    the one glued file there), script/tests/ (test_job_kit.py copied in), script/pytest.ini (pythonpath = src);
  - cold_fusion: script/cold_fusion/ (the one CF file is worked on there, no glue).
  job_kit.py and test_job_kit.py come from tools/ in this folder: the one copy, never rewritten.
  A ticket with code straight in script/ (or an old ticket) stays as it is: refused, nothing made.
It prints one line per thing made. A second run makes nothing.
A file that can't be written (in the repo or the brain): what this run made goes again, exit 1 with the reason.
"""
import argparse
import logging
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

import brain_projects as bp
import notes
import second_brain as sb

log = logging.getLogger(__name__)

HOME = Path(__file__).resolve().parent                    # the Work Assistant folder: settings.ini sits here
PLUGIN = HOME / "ticket-flow"
STARTER = PLUGIN / "skills" / "clear-ticket" / "STARTER-FILES.md"   # the shapes, one copy
FILES = ("CLAUDE.md", ".gitignore")                     # in the repo
BRAIN_FILES = ("overview.md", "handoff.md")             # in the brain folder (requirements.md is Claude's to write)
FOLDERS = ("script", "queries", "data")                 # meetings/ and drafts/ are in the brain folder
CODE_SUFFIXES = (".py", ".sql", ".ipynb")                 # code in the top folder = an old ticket (plan-milestones TIDY.md)
LAYOUT_OLD = re.compile(r"^\s*layout:\s*old\b", re.I | re.M)
KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")          # the brain's page names allow these, and so do folders
NOTHING_MADE = "Nothing was made."
NOTHING_TO_MAKE = "Nothing to make: every starter file and folder is already there."
NO_BRAIN = "Second brain: no brain_folder= in settings.ini, so no project folder was made."
OLD_HANDOFFS = ("handoffs/HANDOFF.md", "tracking_log.md")    # what tools/move_to_brain.py turns into handoff.md
NO_STARTER_HANDOFF = ("Second brain: no starter handoff.md: the folder holds {}, and tools/move_to_brain.py makes "
                      "the brain's handoff.md from it (run it on this folder, with --dry-run first).")
JOB_KIT = HOME / "tools"                                  # job_kit.py + test_job_kit.py: copied, never rewritten
PYTEST_INI = "[pytest]\npythonpath = src\ntestpaths = tests\n"
LAYOUTS = {                                               # kind: (folders, {file: where its text comes from})
    "python": (("script", "script/src", "script/standalone", "script/tests"),
               {"script/src/job_kit.py": JOB_KIT / "job_kit.py",
                "script/tests/test_job_kit.py": JOB_KIT / "test_job_kit.py",
                "script/pytest.ini": PYTEST_INI}),
    "cold_fusion": (("script", "script/cold_fusion"), {}),
}
NO_STEP = ("Give --key <ticket key> (a new ticket folder) or --layout python / cold_fusion (the plan step). "
           + NOTHING_MADE)


class Stop(Exception):
    """Nothing was made. The text is for the person: what is in the way and what to do."""


# ---------- the starter files ----------

SHAPE = re.compile(r"^`([\w.]+)`[^\n]*:\s*```[a-z]*\n(.*?)```", re.S | re.M)   # `NAME`: then a fenced block


def shapes():
    """{file: its shape} from STARTER-FILES.md, the one copy (the skill shows the same file)."""
    found = dict(SHAPE.findall(STARTER.read_text(encoding="utf-8")))
    missing = [name for name in FILES + BRAIN_FILES if name not in found]
    if missing:
        raise Stop(f"{STARTER} has no shape for {', '.join(missing)}. {NOTHING_MADE} Put the plugin's own copy of "
                   "that file back, then run this again.")
    return found


def filled(shape, key, now):
    """A shape with the ticket key, the New York time and today's date put in."""
    return (shape.replace("<TICKET-KEY>", key)
                 .replace("<MM/DD/YYYY HH:MM> EST", sb.stamp(now))
                 .replace("YYYY-MM-DD", f"{now:%Y-%m-%d}"))


def goal_of(overview):
    """The goal in the overview shape: the lines under ## Goal."""
    return overview.split(bp.GOAL_HEADING, 1)[-1].strip() if bp.GOAL_HEADING in overview else ""


def is_old_ticket(work):
    """Code in the top folder (.py, .sql, .ipynb, a tests/ folder), or `Layout: old` in its CLAUDE.md."""
    if (work / "tests").is_dir():
        return True
    if any(path.is_file() and path.suffix.casefold() in CODE_SUFFIXES for path in work.iterdir()):
        return True
    claude = work / "CLAUDE.md"
    return claude.is_file() and bool(LAYOUT_OLD.search(claude.read_text(encoding="utf-8", errors="replace")))


def write_new(path, text):
    """Write a file that is not there yet. "x" = never over a file that appeared in the meantime.
    Bytes are written as they are (a copied file stays byte for byte the same)."""
    if isinstance(text, bytes):
        with open(path, "xb") as file:
            file.write(text)
        return
    with open(path, "x", encoding="utf-8", newline="\n") as file:
        file.write(text)


def take_back(made):
    """Remove what this run made, newest first. Something that won't go is logged: the person is told anyway."""
    for path in reversed(made):
        try:
            path.rmdir() if path.is_dir() else path.unlink()
        except OSError as err:
            log.warning("Starter files: could not take back %s: %s", path, err)


def make_all(work, files, folders, made=None):
    """Make folders ([name]) then files ([(name, text)]), all or nothing. Returns the lines to print.

    made: the list this run's new paths go on (newest last), so a later step can take them back too."""
    made = [] if made is None else made
    start, lines, path = len(made), [], work
    try:
        for name in folders:
            path = work / name
            path.mkdir()
            made.append(path)
            lines.append(f"Made the folder {name}/")
        for name, text in files:
            path = work / name
            if not path.parent.exists():
                path.parent.mkdir()
                made.append(path.parent)
            write_new(path, text)
            made.append(path)
            lines.append(f"Made {name}")
    except OSError as err:
        take_back(made[start:])
        del made[start:]
        raise write_stop(work, path, err) from err
    return lines


def write_stop(work, path, err):
    log.warning("Starter files for %s not made: %s could not be written: %s", work, path, err)
    return Stop(f"Could not write {path} ({err.strerror or err}). {NOTHING_MADE} Close it if it is open in "
                "another program, and check you can write in that folder, then run this again.")


def make_starter(work, key, now, made):
    """Make the repo's missing starter files and folders. Returns the lines to print. Raises Stop with nothing made."""
    found = shapes()
    files = [(name, filled(found[name], key, now)) for name in FILES if not (work / name).exists()]
    folders = [] if is_old_ticket(work) else [name for name in FOLDERS if not (work / name).exists()]
    return make_all(work, files, folders, made)


# ---------- the script layout, at the plan step ----------

def code_straight_in_script(work):
    script = work / "script"
    return script.is_dir() and any(path.is_file() and path.suffix.casefold() in CODE_SUFFIXES
                                   for path in script.iterdir())


def make_layout(work, kind):
    """Make the missing folders and files of one script layout. Returns the lines. Raises Stop with nothing made."""
    work = Path(work).expanduser()
    if not work.is_dir():
        raise Stop(f"No ticket folder at {work}. {NOTHING_MADE} Give the whole path of the ticket folder.")
    if is_old_ticket(work) or code_straight_in_script(work):
        raise Stop(f"{work.name} keeps its code straight in script/ (or in the top folder), so it stays as it is. "
                   f"{NOTHING_MADE} Build in the folder the code is in now.")
    folders, sources = LAYOUTS[kind]
    files = []
    for name, source in sources.items():
        if (work / name).exists():
            continue
        try:
            files.append((name, source.read_bytes() if isinstance(source, Path) else source))
        except OSError as err:
            log.warning("Script layout for %s not made: %s could not be read: %s", work, source, err)
            raise Stop(f"Could not read {source} ({err.strerror or err}). {NOTHING_MADE} Pull the Work Assistant "
                       "folder again so the file is back, then run this again.") from err
    lines = make_all(work, files, [name for name in folders if not (work / name).exists()])
    return lines or [NOTHING_TO_MAKE]


# ---------- the brain folder ----------

def find_brain(home):
    """(the brain folder, the work_repos_folder= text, "") from settings.ini, or (None, "", the line to print) when
    there is no brain to write to."""
    try:
        settings = notes.load_settings(Path(home) / "settings.ini")
    except SystemExit as err:
        log.warning("Second brain folder skipped: %s", err)
        return None, "", f"Second brain: no project folder made: {err}"
    if not (settings.get(sb.SETTING) or "").strip():
        return None, "", NO_BRAIN
    folder, why = sb.brain_folder(settings)
    if folder is None:
        log.warning("Second brain folder skipped: %s", why)
        return None, "", f"Second brain: no project folder made: {why}"
    return folder, (settings.get("work_repos_folder") or "").strip(), ""


def repo_line(work, key, work_repos):
    """The overview's repo: value. Empty = work_repos/<KEY>, the usual place; else the repo's whole path."""
    usual = Path(work_repos).expanduser() / key if work_repos else None
    if usual is not None and bp.same(usual) == bp.same(work):
        return ""
    return str(work)


def old_handoff(work):
    """The old handoff this folder still holds, as its path inside the folder (spelled as on disk), or None.
    Capitals don't count."""
    for name in OLD_HANDOFFS:
        place = Path(work)
        for part in name.split("/"):
            try:
                place = next((inside for inside in place.iterdir() if inside.name.casefold() == part.casefold()), None)
            except OSError:
                place = None
            if place is None:
                break
        if place is not None and place.is_file():
            return place.relative_to(work).as_posix()
    return None


def brain_folder(work, key, home, now, made):
    """Make projects/<KEY>/ (overview.md + index line) and its handoff.md, each when missing. Returns the lines.
    No starter handoff.md for a folder that holds an old handoff (see old_handoff): one line says so.

    Raises Stop when a file can't be written: what this step made is taken back first (the folder, its index line).
    A brain that can't take the folder (no projects heading, a bad index): one line, nothing made there."""
    brain, work_repos, why = find_brain(home)
    if brain is None:
        return [why]
    folder = brain / bp.PROJECTS / key
    handoff = folder / bp.HANDOFF
    old = old_handoff(work)             # the move makes handoff.md from it: a starter would be in its way
    made_here, index_before = [], None
    try:
        if not folder.exists():
            index_before = (brain / sb.INDEX).read_bytes()
            overview = filled(shapes()["overview.md"], key, now)
            fields = notes.parse_note(overview)[0]
            bp.new_project(brain, key, fields.get("title") or key, goal_of(overview),
                           repo=repo_line(work, key, work_repos),
                           jira=key if notes.TICKET_ID.fullmatch(key) else "")    # old-scripts: no Jira
            made_here.append(bp.OVERVIEW)
        if not handoff.exists() and old is None:
            write_new(handoff, filled(shapes()["handoff.md"], key, now))
            made_here.append(bp.HANDOFF)
    except (ValueError, FileExistsError, sb.BrainError) as err:
        log.warning("Second brain folder for %s not made: %s", key, err)
        return [f"Second brain: no project folder made: {err}"]
    except OSError as err:
        if index_before is not None and folder.exists():
            shutil.rmtree(folder, ignore_errors=True)               # only the folder this run made
            try:
                notes.safe_write(brain / sb.INDEX, index_before.decode("utf-8"))
            except (OSError, ValueError) as back:
                log.warning("Second brain: the index line of %s could not be taken back: %s", key, back)
        raise write_stop(folder, getattr(err, "filename", None) or handoff, err) from err
    lines = [f"Second brain: made {bp.PROJECTS}/{key}/ ({', '.join(made_here)})"] if made_here else []
    if old is not None and not handoff.exists():
        lines.append(NO_STARTER_HANDOFF.format(old))
    return lines


# ---------- command line ----------

def start(work, key, home=HOME, now=None):
    """Make what a repo and its brain folder are missing. Returns the lines to print. Raises Stop with nothing made."""
    now = now or datetime.now()
    if not KEY.match(key or ""):
        raise Stop(f"{key!r} is not a ticket key. {NOTHING_MADE} Give the key as it is in the ticket, letters, "
                   "digits and - only, like DEMO-12.")
    work = Path(work).expanduser()
    if not work.is_dir():
        raise Stop(f"No ticket folder at {work}. {NOTHING_MADE} Give the whole path of the ticket folder.")
    made = []
    lines = make_starter(work, key, now, made)
    try:
        lines += brain_folder(work, key, home, now, made)
    except Stop:
        take_back(made)                 # the repo's files of this run go too: all or nothing
        raise
    return lines or [NOTHING_TO_MAKE]


def main(argv, home=HOME, now=None):
    """Returns 0 when the folder is set up, 1 with the reason on stderr and nothing made."""
    parser = argparse.ArgumentParser(prog="ticket_start.py", description="Set up a ticket folder.")
    parser.add_argument("folder", help="the whole path of the ticket folder, in quotes")
    parser.add_argument("--key", help="the ticket key, like DEMO-12 (a new ticket folder)")
    parser.add_argument("--layout", choices=sorted(LAYOUTS), help="the script folders, at the plan step")
    args = parser.parse_args(argv)
    if not args.layout and args.key is None:
        print(NO_STEP, file=sys.stderr)
        return 1
    try:
        lines = make_layout(args.folder, args.layout) if args.layout else start(args.folder, args.key, home, now)
    except Stop as stop:
        print(stop, file=sys.stderr)
        return 1
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main(sys.argv[1:]))
