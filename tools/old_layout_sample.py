"""A made-up copy of the work laptop's old layout (plugin 0.2.10), for the rehearsal of M9 on another laptop.

    python tools/old_layout_sample.py FOLDER        makes FOLDER and the sample in it; a FOLDER already there: refused

What it makes (every name and fact made up: this repo is public):
    FOLDER/work_jira/                 the old work folder (work_jira_folder= in settings.ini)
        _2nd_brain/                   the brain in the 0.2.10 shape: its index (7 categories, the old Team words line)
            index.md                  and 2 made-up pages with their index lines
        GLOSSARY.md                   the team words, at the top of the work folder (the old place)
        DEMO-OLD-1/                   one old ticket, a git repo: tracking_log.md, ticket.md, requirements.md (M1 of 2
                                      ticked), one .py; handoffs/__pycache__/ left by Python, not committed
    FOLDER/projects/                  the old cards folder (projects_folder=)
        DEMO-OLD-1/note.md            the ticket's card
        _archive/DEMO-OLD-0 (...)/    one finished card
        todos.md, ideas.md

At the end it prints the settings.ini lines that point at it the way work has them (no brain_folder=).
"""
import argparse
import logging
import subprocess
import sys
from pathlib import Path

log = logging.getLogger("old_layout_sample")
log.addHandler(logging.NullHandler())       # the plain errors are printed by main(); the log is for whoever sets it up

TICKET = "DEMO-OLD-1"
FINISHED = "DEMO-OLD-0"
GIT_SECONDS = 60

OLD_INDEX = """# Second brain: index

Team words: see [GLOSSARY.md](../GLOSSARY.md), the word list for all of work_jira.

## apis
Holds: how to call each service: address, login steps, quirks (never the login itself).

## servers
Holds: where things run and where files live.
- [Report box | report box](servers/report-box.md): where the nightly sample report runs

## paths
Holds: folders and shares: what is in each one.

## people
Holds: who knows or owns what, and how to reach them.
- [Sam Example | sam](people/sam-example.md): owns the sample orders feed

## libraries
Holds: notes on libraries and tools, read from their official docs: version, key facts, gotchas.

## utils
Holds: setup steps for your own laptop: installs, settings, fixes that worked.

## completed_projects
Holds: a summary of each finished project.
"""

BRAIN_PAGES = {
    "servers/report-box.md": "# Report box\n\n- 11/02/2026 09:00 EST: the nightly sample report runs here at 02:00.\n",
    "people/sam-example.md": "# Sam Example\n\n- 11/03/2026 10:00 EST: owns the sample orders feed.\n",
}

GLOSSARY = "# Team words\n\n- **Late order**: an order past its due day.\n"

TRACKING = """# Tracking log

## Now working on
M2 — email the late orders report

## Next up
M2, step 1: the email text

## Last update
- 2026-11-12 — M1 ticked, 4 tests pass
- 2026-11-10 — plan approved
"""

REQUIREMENTS = """# DEMO-OLD-1 — requirements

**Status:** CONFIRMED BY CREATOR (2026-11-09)

## Milestones
Plan approved by Alex Example (2026-11-10)
- [x] M1 — read the orders file · Done when: 4 tests pass
- [ ] M2 — email the late orders report · Done when: 3 tests pass
"""

TICKET_TEXT = "# DEMO-OLD-1\n\nSend the late orders report every Monday.\n"

CODE = 'def late(orders):\n    return [order for order in orders if order["days"] > 7]\n'

CARD = """---
title: Late orders report
status: active
priority: medium
working_on: M2 of 2 · email
next:
blocked_by:
jira: {key}
folder: {folder}
tags: report
my_blocker:
source: work_jira
---

## Goal
{goal}

## History
- 2026-11-11 · you · asked Sam about the file format
"""

TODOS = "# To do\n\n- [ ] renew the sample certificate\n- [x] send the October report\n"
IDEAS = "# Ideas\n\n- [ ] a weekly summary of the late orders\n"


class SampleError(Exception):
    """A plain-English reason nothing was made."""


def put(folder, files):
    for name, text in files.items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))      # \n line ends on every laptop, as the old plugin wrote them


def git(repo, *args):
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, timeout=GIT_SECONDS)


def make(folder):
    """Make the sample in folder (not there yet). Returns (work folder, cards folder)."""
    folder = Path(folder)
    if folder.exists():
        raise SampleError(f"{folder} is already there: name a new folder, or move that one to the Recycle Bin first.")
    if not folder.parent.is_dir():
        raise SampleError(f"The folder {folder.parent} is not there: make it first, or name another place.")
    work, cards = folder / "work_jira", folder / "projects"
    put(work / "_2nd_brain", {"index.md": OLD_INDEX, **BRAIN_PAGES})
    put(work, {"GLOSSARY.md": GLOSSARY})
    ticket = work / TICKET
    put(ticket, {"tracking_log.md": TRACKING, "ticket.md": TICKET_TEXT, "requirements.md": REQUIREMENTS,
                 "late_orders.py": CODE})
    git(ticket, "init", "-q")
    for key, value in (("user.email", "alex@example.com"), ("user.name", "Alex Example"), ("commit.gpgsign", "false")):
        git(ticket, "config", key, value)
    git(ticket, "add", "tracking_log.md", "ticket.md", "requirements.md", "late_orders.py")
    git(ticket, "commit", "-q", "-m", "first")
    put(ticket / "handoffs" / "__pycache__", {"late_orders.cpython-310.pyc": "made-up bytes\n"})
    put(cards, {f"{TICKET}/note.md": CARD.format(key=TICKET, folder=ticket, goal="Send the late orders every Monday."),
                f"_archive/{FINISHED} (2026-10-30 16-00)/note.md": CARD.format(
                    key=FINISHED, folder="", goal="Count last month's orders.").replace("status: active", "status: done"),
                "todos.md": TODOS, "ideas.md": IDEAS})
    return work, cards


def main(argv=None):
    """Exit code 0 = made, 1 = nothing made, with a plain message."""
    parser = argparse.ArgumentParser(prog="old_layout_sample.py", description="A made-up copy of the old layout.")
    parser.add_argument("folder", help="a new folder for the sample, for example %%USERPROFILE%%\\Desktop\\wa_rehearsal")
    args = parser.parse_args(argv)
    try:
        work, cards = make(Path(args.folder).expanduser())
    except (SampleError, OSError, subprocess.SubprocessError) as err:
        log.error("Sample not made in %s: %s", args.folder, err)
        print(err if isinstance(err, SampleError) else
              f"The sample could not be made ({err}): move {args.folder} to the Recycle Bin, then try again.",
              file=sys.stderr)
        return 1
    print(f"Made the old layout sample in {Path(args.folder).expanduser()}.\n"
          "settings.ini lines that point at it the way work has them (no brain_folder=):\n"
          f"work_jira_folder={work}\nprojects_folder={cards}")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main(sys.argv[1:]))
