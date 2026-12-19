"""Make a made-up ticket folder (and its brain folder, which the dashboard shows) for a live try, and remove it after.

    .venv/bin/python tools/demo_ticket.py closed            # makes work_repos/DEMO-9001 (next free number)
    .venv/bin/python tools/demo_ticket.py --remove DEMO-9001

States: the 8 of brain_projects.state_of_text. Folders come from settings.ini (work_repos_folder=, brain_folder=).
The repo work_repos/DEMO-9001 holds code only (CLAUDE.md, .gitignore, script/), committed with git. Its notes are
pages in the brain folder projects/DEMO-9001/: overview.md (and its index line), requirements.md, handoff.md.
Only names like DEMO-9001 can be removed, so a real ticket folder is never touched.
Made-up content only: this repo is public.
"""

import argparse
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))     # run as a script: find notes.py etc.

import brain_projects           # noqa: E402
import notes                    # noqa: E402
import second_brain             # noqa: E402

STATES = ("new", "old", "waiting", "plan", "build", "done", "reopened", "closed")
NAME = re.compile(r"DEMO-\d+")
FIRST_NUMBER = 9001
CREATOR = "Sam Example"
ENGINEER = "Alex Example"
WHAT = "List the files in one folder that are older than 7 days, in a short daily report."


class DemoError(Exception):
    """A plain-English reason the tool did nothing."""


# ---------- the files of each state ----------

def demo_files(name, state, today):
    """({path inside the repo: text}, {page in the brain folder: text}) for a made-up ticket in this state.
    today = "YYYY-MM-DD"."""
    ticket = f"{brain_projects.TICKET_HEADING}\nCreated by: {CREATOR}\n{WHAT}\n"
    if state == "new":                     # what + New project makes: clear-ticket Step 0 writes the rest
        return {}, {brain_projects.REQUIREMENTS: f"# {name}\n\n{ticket}"}
    repo = {"CLAUDE.md": (f"# {name}\n\nNotes: second brain, projects/{name}/ (requirements.md, plan.md, "
                          "handoff.md, review-notes.md).\n\nGit: main, no push\n"),
            ".gitignore": "__pycache__/\n.pytest_cache/\n.claude/\n.env\n*.csv\ndata/\n"}
    if state in ("old", "build"):                    # M1 ticked: the folder lister and its two tests
        repo["script/x.py"] = SCRIPT.format(report="")
        repo["script/test_x.py"] = TESTS.format(more="", report_test="")
    if state in ("done", "reopened", "closed"):      # M2 ticked too: the report writer and its test
        repo["script/x.py"] = SCRIPT.format(report=REPORT)
        repo["script/test_x.py"] = TESTS.format(more=", write_report", report_test=REPORT_TEST)
    pages = {brain_projects.REQUIREMENTS: requirements(name, state, today) + f"\n{ticket}",
             brain_projects.HANDOFF: handoff(name, state, today)}
    return repo, pages


SCRIPT = '''"""Made-up demo script: list the files in a folder older than 7 days."""

import sys
import time
from pathlib import Path

WEEK = 7 * 24 * 3600


def old_files(folder, now):
    """The names of the files in folder last changed more than 7 days before now, sorted."""
    return sorted(p.name for p in Path(folder).iterdir() if p.is_file() and now - p.stat().st_mtime > WEEK)
{report}

if __name__ == "__main__":
    print("\\n".join(old_files(sys.argv[1], time.time())))
'''

REPORT = '''

def write_report(folder, report, now):
    """Write the daily report (one old file name per line) and return how many files it lists."""
    names = old_files(folder, now)
    Path(report).write_text("".join(name + "\\n" for name in names), encoding="utf-8")
    return len(names)
'''

# The tests the milestone lines name (test_demo_ticket.py checks they are there and pass)
TESTS = '''"""Made-up demo tests for x.py."""

import os
import time

from x import old_files{more}

DAY = 24 * 3600


def made(folder, name, days_old):
    """A file in folder last changed days_old days ago."""
    file = folder / name
    file.write_text("demo", encoding="utf-8")
    then = time.time() - days_old * DAY
    os.utime(file, (then, then))


def test_lists_old_files(tmp_path):
    made(tmp_path, "b.txt", 10)
    made(tmp_path, "a.txt", 8)
    assert old_files(tmp_path, time.time()) == ["a.txt", "b.txt"]


def test_skips_new_files(tmp_path):
    made(tmp_path, "new.txt", 1)
    assert old_files(tmp_path, time.time()) == []
{report_test}'''

REPORT_TEST = '''

def test_writes_report(tmp_path):
    share = tmp_path / "share"
    share.mkdir()
    made(share, "a.txt", 8)
    made(share, "new.txt", 1)
    report = tmp_path / "report.txt"
    assert write_report(share, report, time.time()) == 1
    assert report.read_text(encoding="utf-8") == "a.txt\\n"
'''


def requirements(name, state, today):
    """requirements.md written so brain_projects.state_of_text reads it as this state."""
    head = f"# {name} — requirements\n\n"
    body = (f"## What the ticket says\n{WHAT}\n\n## What exists today\nNothing yet\n\n"
            f"## What we know\n- [Known] The folder is on a shared drive ({CREATOR}, {today})\n")
    if state == "old":                      # before ticket-flow: no Status line, milestones, one ticked
        return head + body + "\n## Milestones\n" + milestone_lines(ticked=1) + "\n"
    if state == "waiting":
        return (head + f"**Status:** WAITING FOR CREATOR (since {today})\n\n" + body
                + f"\n## Questions for the creator ({CREATOR})\n1. Should the report count folders too, "
                "or only files?\n")
    text = (head + f"**Status:** CONFIRMED BY CREATOR ({today})\n\n## The creator's yes\n"
            f"Told by {ENGINEER}: yes, files only, one report a day.\n"
            f'Asked about a "but": none ({ENGINEER}, {today})\n\n' + body)
    if state == "plan":
        return text
    ticked = {"build": 1, "done": 3, "reopened": 3, "closed": 3}[state]
    text += (f"\n## Milestones\nPlan approved by {ENGINEER} ({today})\n" + milestone_lines(ticked))
    if state in ("reopened", "closed"):
        text += f"\n## Closed\nTold by {ENGINEER}: {CREATOR} says the report works.\n"
    if state == "reopened":
        text += f"\n## Reopened ({today}): the report skips files with a space in the name\n"
    return text


def milestone_lines(ticked):
    """The 3 made-up milestone lines, the first `ticked` of them ticked."""
    lines = ["M1 — read the folder · Done when: test_lists_old_files, test_skips_new_files pass",
             "M2 — write the daily report · Done when: test_writes_report pass",
             f"M3 — run it on a real folder · Done when: user check — {ENGINEER} runs it and checks three files"]
    return "".join(f"- [{'x' if i < ticked else ' '}] {line}\n" for i, line in enumerate(lines))


def handoff(name, state, today):
    """handoff.md with the 3 headings the dashboard reads, filled to match the state."""
    now, after, last = {
        "old": ("M2 — write the daily report", "M3 — run it on a real folder", "M1 done"),
        "waiting": ("Wait for the creator's reply", "Get the creator's yes on the real issue", "questions sent"),
        "plan": ("Plan the milestones", "Build M1", "creator said yes"),
        "build": ("M2 — write the daily report", "M3 — run it on a real folder", "M1 done"),
        "done": ("Close the ticket with the creator", "Nothing", "M3 done, every milestone ticked"),
        "reopened": ("Add the fix milestone", "Build the fix", "reopened: files with a space are skipped"),
        "closed": ("Nothing: the ticket is closed", "Nothing", "ticket closed"),
    }[state]
    headings = brain_projects.HEADINGS
    return (f"# {name}: handoff\n\n{headings['now']}\n{now}\n\n{headings['next']}\n{after}\n\n"
            f"{headings['last']}\n- {today} — {last}\n")


# ---------- make and remove ----------

def brain_places(brain, name):
    """Where a demo ticket can be in the brain: projects/NAME and completed_projects/NAME."""
    return [Path(brain) / brain_projects.PROJECTS / name, Path(brain) / brain_projects.COMPLETED / name]


def taken(work_repos, brain, name):
    """True when this name is a work folder, or a brain folder (open or completed) already."""
    return (Path(work_repos) / name).exists() or any(path.exists() for path in brain_places(brain, name))


def next_name(work_repos, brain):
    """The first free DEMO-<number>, from DEMO-9001 up."""
    number = FIRST_NUMBER
    while taken(work_repos, brain, f"DEMO-{number}"):
        number += 1
    return f"DEMO-{number}"


def make(work_repos, brain, state, now):
    """Make a made-up ticket folder in this state and its brain folder. Returns (folder, brain folder)."""
    if state not in STATES:
        raise DemoError(f"Unknown state {state!r}. Pick one of: {', '.join(STATES)}.")
    name = next_name(work_repos, brain)
    folder = Path(work_repos) / name
    if folder.exists():
        raise DemoError(f"{folder} already exists: nothing was changed. Remove it first, or pick another name.")
    ours = []
    repo_files, pages = demo_files(name, state, now.strftime("%Y-%m-%d"))
    try:
        folder.mkdir()
        ours.append(folder)
        for inside, text in repo_files.items():
            file = folder / inside
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")
        commit(folder)
        card = brain_projects.new_project(brain, name, f"Demo ticket ({state})", WHAT)
        ours.append(card)
        for page, text in pages.items():
            notes.safe_write(card / page, text)
    except (OSError, second_brain.BrainError, subprocess.CalledProcessError) as err:   # not half made: take away
        # what this run made, nothing else (the index line goes with the brain folder: see remove)
        why = f"Could not make {name} ({getattr(err, 'strerror', None) or err})."
        stayed = []
        for path in ours:
            try:
                if path.exists():
                    shutil.rmtree(path)
            except OSError:
                stayed.append(f"Still there: {path}")
        if len(ours) > 1:
            drop_index_line(brain, name)
        if stayed:
            raise DemoError("\n".join([why] + stayed + [f"Remove it with: tools/demo_ticket.py --remove {name}"
                                                       ])) from None
        raise DemoError(f"{why} Nothing was made. Check that both folders in settings.ini exist and can be "
                        "written to, then run this again.") from None
    return folder, card


def commit(folder):
    """git init, and one commit of the repo's files (a made-up author), so `git status` starts clean."""
    git = ["git", "-c", "user.name=Demo Example", "-c", "user.email=demo@example.invalid"]
    subprocess.run([*git, "init", "-q"], cwd=folder, check=True, capture_output=True)
    if any(path.name != ".git" for path in folder.iterdir()):
        subprocess.run([*git, "add", "--", "."], cwd=folder, check=True, capture_output=True)
        subprocess.run([*git, "commit", "-q", "-m", "demo ticket"], cwd=folder, check=True, capture_output=True)


def drop_index_line(brain, name):
    index = Path(brain) / second_brain.INDEX
    if index.is_file():
        lines = index.read_text(encoding="utf-8").splitlines(keepends=True)
        kept = [line for line in lines if f"/{name}/{brain_projects.OVERVIEW})" not in line]
        if kept != lines:
            notes.safe_write(index, "".join(kept))


def remove(work_repos, brain, name):
    """Delete a demo ticket: its work folder, its brain folder (open or completed) and its index line.
    Returns what went."""
    if not NAME.fullmatch(name or ""):
        raise DemoError(f"Only a demo ticket can be removed: a name like DEMO-9001, not {name!r}. "
                        "Nothing was deleted.")
    found = [p for p in [Path(work_repos) / name, *brain_places(brain, name)] if p.exists()]
    gone, stuck = [], []
    for path in found:
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            gone.append(path)
        except OSError as err:          # a file open in another program (Windows), or no right to delete
            stuck.append(f"Could not delete {path} ({err.strerror or err}).")
    drop_index_line(brain, name)
    if stuck:
        raise DemoError("\n".join([f"Deleted {p}" for p in gone] + stuck
                                   + ["Close any program or Claude session using it, then run this again."]))
    return gone


# ---------- command line ----------

PLUGIN = Path(__file__).resolve().parent.parent / "ticket-flow"


def try_command(folder, work_repos, brain=None):
    """How to talk to Claude in the new ticket. --add-dir lets it read the plugin's side files, the folder
    above (GLOSSARY.md) and the second brain (its own place since 0.2.16, brain_folder= in settings.ini);
    the -- keeps the message from being read as one more --add-dir folder."""
    brain_dir = f' --add-dir "{brain}"' if brain else ""
    return (f"Try it, from the ticket folder ({folder}):\n"
            f'  claude -p --permission-mode acceptEdits --add-dir "{PLUGIN}" --add-dir "{work_repos}"{brain_dir}'
            ' -- "<your message>"\n'
            "  Next turns: the same command with --continue after -p.")

def main(argv=None, settings=notes.SETTINGS_FILE, now=None):
    """Make or remove one demo ticket. Returns the exit code (0 = done, 1 = nothing done)."""
    parser = argparse.ArgumentParser(description="Made-up ticket folders for ticket-flow live tries.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("state", nargs="?", choices=STATES, help="the state of the new demo ticket")
    group.add_argument("--remove", metavar="DEMO-NUMBER", help="delete this demo ticket and its brain folder")
    args = parser.parse_args(argv)

    folders = notes.load_settings(settings)
    brain = folders.get("brain_folder", "").strip()
    work_repos = folders.get("work_repos_folder", "").strip()
    if not brain or not work_repos or not Path(brain).is_dir() or not Path(work_repos).is_dir():
        print(f"Set brain_folder= and work_repos_folder= in {settings} to folders that exist, then run "
              "this again.")
        return 1
    try:
        if args.remove is not None:
            gone = remove(work_repos, brain, args.remove)
            print("\n".join(f"Deleted {p}" for p in gone) or f"Nothing named {args.remove} to remove.")
        else:
            folder, card = make(work_repos, brain, args.state, now or datetime.now())
            print(f"Made {folder.name} ({args.state})\n  ticket folder: {folder}\n  brain folder: {card}\n"
                  f"{try_command(folder, work_repos, brain)}\n"
                  f"Remove it after: tools/demo_ticket.py --remove {folder.name}")
    except DemoError as err:
        print(err)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
