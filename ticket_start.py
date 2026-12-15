"""A ticket folder's starter files and folders, and its project page in the second brain (setup rethink M27).

    python ticket_start.py "<ticket folder>" --key DEMO-12
    python ticket_start.py "<ticket folder>" --layout python        (or --layout cold_fusion)

The clear-ticket skill runs it at its Step 0 (--key), plan-milestones at its Step 5 (--layout), both through
ticket-flow/scripts/run_ticket_start.py. Pure Python, no Flask.

What it makes, each only when it is missing (it never overwrites):
  - CLAUDE.md, handoffs/HANDOFF.md, .gitignore, from the shapes in the clear-ticket skill's STARTER-FILES.md;
  - the folders script/, queries/, meetings/, drafts/, data/; not in an old ticket (code in the top folder, or a
    `Layout: old` line in CLAUDE.md): plan-milestones offers that one a tidy instead;
  - the project's page in the brain, projects/<key in small letters>.md, through brain_save.py (dated fact lines:
    where it is, what it is for). No brain_folder= in settings.ini: skipped, with one line.
--layout, at the plan step, which knows the language (setup rethink M30), each only when it is missing:
  - python: script/src/ (main.py and its modules go here; job_kit.py copied in), script/standalone/ (glue.py writes
    the one glued file there), script/tests/ (test_job_kit.py copied in), script/pytest.ini (pythonpath = src);
  - cold_fusion: script/cold_fusion/ (the one CF file is worked on there, no glue).
  job_kit.py and test_job_kit.py come from tools/ in this folder: the one copy, never rewritten.
  A ticket with code straight in script/ (or an old ticket) stays as it is: refused, nothing made.
It prints one line per thing made. A second run makes nothing.
A file that can't be written: what this run made goes again, nothing reaches the brain, exit 1 with the reason.
"""
import argparse
import contextlib
import importlib.util
import io
import logging
import re
import sys
from datetime import datetime
from pathlib import Path

import notes
import project_note as pn
import second_brain as sb

log = logging.getLogger(__name__)

HOME = Path(__file__).resolve().parent                    # the Work Assistant folder: settings.ini sits here
PLUGIN = HOME / "ticket-flow"
STARTER = PLUGIN / "skills" / "clear-ticket" / "STARTER-FILES.md"
BRAIN_SAVE = PLUGIN / "scripts" / "brain_save.py"
FILES = ("CLAUDE.md", "handoffs/HANDOFF.md", ".gitignore")
FOLDERS = ("script", "queries", "meetings", "drafts", "data")
CODE_SUFFIXES = (".py", ".sql", ".ipynb")                 # code in the top folder = an old ticket (plan-milestones TIDY.md)
LAYOUT_OLD = re.compile(r"^\s*layout:\s*old\b", re.I | re.M)
KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")          # the brain's page names allow these, and so do folders
SHAPE = re.compile(r"`(CLAUDE\.md|handoffs/HANDOFF\.md|\.gitignore)`:\s*```[a-z]*\n(.*?)```", re.S)
INDEX_CHARS = 120                                         # the brain's index line: one short line
PAGES = "projects"
NOTHING_MADE = "Nothing was made."
NOTHING_TO_MAKE = "Nothing to make: every starter file and folder is already there."
NO_BRAIN = "Second brain: no brain_folder= in settings.ini, so no project page was made."
NO_GOAL = "a ticket, its goal not written yet"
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

def shapes():
    """{file: its shape} from STARTER-FILES.md, the one copy (the skill shows the same file)."""
    found = dict(SHAPE.findall(STARTER.read_text(encoding="utf-8")))
    missing = [name for name in FILES if name not in found]
    if missing:
        raise Stop(f"{STARTER} has no shape for {', '.join(missing)}. {NOTHING_MADE} Put the plugin's own copy of "
                   "that file back, then run this again.")
    return found


def filled(shape, key, now):
    """A shape with the ticket key, the New York time and today's date put in."""
    return (shape.replace("<TICKET-KEY>", key)
                 .replace("<MM/DD/YYYY HH:MM> EST", sb.stamp(now))
                 .replace("YYYY-MM-DD", f"{now:%Y-%m-%d}"))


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


def make_all(work, files, folders):
    """Make files ([(name, text)]) then folders ([name]), all or nothing. Returns the lines to print."""
    made, lines, path = [], [], work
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
        take_back(made)
        log.warning("Starter files for %s not made: %s could not be written: %s", work, path, err)
        raise Stop(f"Could not write {path} ({err.strerror or err}). {NOTHING_MADE} Close it if it is open in "
                   "another program, and check you can write in that folder, then run this again.") from err
    return lines


def make_starter(work, key, now):
    """Make the missing starter files and folders. Returns the lines to print. Raises Stop with nothing made."""
    files = [(name, filled(shape, key, now)) for name, shape in shapes().items() if not (work / name).exists()]
    folders = [] if is_old_ticket(work) else [name for name in FOLDERS if not (work / name).exists()]
    return make_all(work, files, folders)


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


# ---------- the brain page ----------

def load_brain_save():
    spec = importlib.util.spec_from_file_location("brain_save", BRAIN_SAVE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def brain_page(work, key, home, now):
    """Make the project's brain page when it is missing. Returns the lines to print ([] = nothing to do)."""
    try:
        settings = notes.load_settings(Path(home) / "settings.ini")
    except SystemExit as err:
        log.warning("Second brain page for %s skipped: %s", key, err)
        return [f"Second brain: no project page made: {err}"]
    if not (settings.get(sb.SETTING) or "").strip():
        return [NO_BRAIN]
    folder, why = sb.brain_folder(settings)
    if folder is None:
        log.warning("Second brain page for %s skipped: %s", key, why)
        return [f"Second brain: no project page made: {why}"]
    page = f"{PAGES}/{key.lower()}"
    if (folder / f"{page}.md").exists():
        return []
    goal = pn.ticket_goal(work)
    summary = goal if len(goal) <= INDEX_CHARS else goal[:INDEX_CHARS].rsplit(" ", 1)[0] + " …"
    steps = [["new-page", page, key, summary or NO_GOAL], ["add", page, f"where it is: {work}"]]
    if goal:
        steps.append(["add", page, f"what it is for: {goal}"])
    brain_save, lines = load_brain_save(), []
    for argv in steps:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = brain_save.main(argv, home=Path(home), now=now)
        if code != 0:
            log.warning("Second brain page for %s: %s refused: %s", key, argv[0], err.getvalue().strip())
            return lines + [f"Second brain: no project page made: {err.getvalue().strip()}"]
        if argv[0] == "new-page":
            lines.extend(out.getvalue().splitlines())
    return lines


# ---------- command line ----------

def start(work, key, home=HOME, now=None):
    """Make what a ticket folder is missing. Returns the lines to print. Raises Stop with nothing made."""
    now = now or datetime.now()
    if not KEY.match(key or ""):
        raise Stop(f"{key!r} is not a ticket key. {NOTHING_MADE} Give the key as it is in the ticket, letters, "
                   "digits and - only, like DEMO-12.")
    work = Path(work).expanduser()
    if not work.is_dir():
        raise Stop(f"No ticket folder at {work}. {NOTHING_MADE} Give the whole path of the ticket folder.")
    lines = make_starter(work, key, now)
    lines += brain_page(work, key, home, now)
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
