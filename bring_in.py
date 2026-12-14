"""Bring a folder from outside work_repos into it: one move of the whole folder, every file, committed or not.

Nothing else: no file in the folder is read, written or renamed. All or nothing (one rename, never a copy).
The ticket-flow skill bring-in-repo runs this through ticket-flow/scripts/run_bring_in.py. Pure Python, no Flask.
"""
import argparse
import os
import sys
from pathlib import Path

import notes
import prod_folder
import project_note

NOTHING_MOVED = "Nothing was moved."


class Stop(Exception):
    """The move was not done. The text is for the person: what is in the way and what to do."""


def taken(work_repos, name):
    """The thing in work_repos that already has this name (capitals don't count, as on Windows), or None."""
    for other in Path(work_repos).iterdir():
        if other.name.casefold() == name.casefold():
            return other
    return None


def on_completed_tab(projects_folder, name):
    """True when this name has a card on the Completed tab that stays there: no card on the dashboard, and the
    archived one was not put away because its folder left work_repos (that one comes back by itself).
    Raises Stop when that card's note.md can't be read."""
    if not str(projects_folder).strip() or notes.find_project(projects_folder, name):
        return False
    archived = project_note.newest_archived(projects_folder, name)
    if archived is None:
        return False
    note = archived / notes.NOTE_FILE
    try:
        return project_note.last_event(note) != project_note.MOVED_TO_PROD
    except UnicodeDecodeError as err:
        raise Stop(f"{note} isn't saved as UTF-8, so its card can't be checked. {NOTHING_MOVED} Open it in "
                   "Notepad, choose File > Save As, set Encoding to UTF-8, save, then try again.") from err
    except OSError as err:
        raise Stop(f"Could not read {note} ({err.strerror or err}), so its card can't be checked. "
                   f"{NOTHING_MOVED} Close it if it is open in another program, then try again.") from err


def check(folder, work_repos, projects_folder):
    """Raises Stop when this folder must not move. Both paths are whole (resolved)."""
    if not work_repos.is_dir():
        raise Stop(f"settings.ini work_repos_folder= is not a folder: {work_repos}. {NOTHING_MOVED} "
                   "Set it to the folder that holds your project folders, then try again.")
    if not folder.is_dir():
        raise Stop(f"No folder at {folder}. {NOTHING_MOVED} Give the whole path of the folder to bring in.")
    if prod_folder.inside(work_repos, folder):
        raise Stop(f"{folder} holds work_repos itself, so it can't move into it. {NOTHING_MOVED} "
                   "Name the one project folder to bring in.")
    if prod_folder.inside(folder, work_repos):
        raise Stop(f"{folder} is already in {work_repos}. {NOTHING_MOVED} There is nothing to bring in.")
    if folder.name.startswith(("_", ".")):
        raise Stop(f"The name {folder.name} starts with _ or . and work_repos skips such folders: it would "
                   f"never be a project there. {NOTHING_MOVED} Rename the folder, then try again.")
    if prod_folder.inside(Path.cwd().resolve(), folder):
        raise Stop(f"This session is standing in {folder}, and a folder can't move while a program stands in "
                   f"it. {NOTHING_MOVED} Open Claude in your work_repos folder and ask again.")
    there = taken(work_repos, folder.name)
    if there is not None:
        raise Stop(f"{there.name} is already in {work_repos}. {NOTHING_MOVED} "
                   "Rename one of the two folders, then try again.")
    if on_completed_tab(projects_folder, folder.name):
        raise Stop(f"{folder.name} has a card on the dashboard's Completed tab, and a card there does not come "
                   f"back by itself. {NOTHING_MOVED} Click Restore on that card first: it also brings the "
                   "folder back when Complete moved it. Then ask again if the folder is still outside work_repos.")


def bring_in(folder, work_repos, projects_folder=""):
    """Move folder into work_repos under its own name. Returns the new place. Raises Stop, with nothing moved.

    projects_folder: the dashboard's cards ("" = no check for a card on the Completed tab).
    """
    try:
        folder, work_repos = Path(folder).expanduser().resolve(), Path(work_repos).resolve()
        check(folder, work_repos, projects_folder)
    except OSError as err:                      # a folder that can't be listed, say: never a traceback
        raise Stop(f"Could not check {err.filename or folder} ({err.strerror or err}). {NOTHING_MOVED} "
                   "Make sure you can open that folder, then try again.") from err
    target = work_repos / folder.name
    try:
        os.rename(folder, target)
    except OSError as err:
        if prod_folder.other_drive(err):
            raise Stop(f"{folder} is on another drive than {work_repos}, and a move between drives is not "
                       f"all or nothing. {NOTHING_MOVED} Move the folder onto the same drive as work_repos "
                       "yourself, then try again.") from err
        if isinstance(err, PermissionError):
            raise Stop(f"Could not move {folder}: a file in it is open in another program, or a terminal or "
                       f"Claude session is standing in that folder. {NOTHING_MOVED} Close them, then try "
                       "again.") from err
        raise Stop(f"Could not move {folder} ({err.strerror or err}). {NOTHING_MOVED} "
                   "Check the folder, then try again.") from err
    return target


# ---------- command line ----------

def main(argv, settings_path=notes.SETTINGS_FILE):
    """Move the one folder named into work_repos (settings.ini says where that is). Returns 0, or 1 with the
    reason on stderr and nothing moved."""
    parser = argparse.ArgumentParser(prog="bring_in.py", description="Move a folder into work_repos, whole.")
    parser.add_argument("folder", help="the whole path of the folder to bring in, in quotes")
    args = parser.parse_args(argv)

    try:
        settings = notes.load_settings(settings_path)
    except SystemExit as err:
        return fail(str(err))
    work_repos = settings.get("work_repos_folder", "").strip()
    if not work_repos:
        return fail("settings.ini has no work_repos_folder=. Add it: the folder that holds your project folders.")
    try:
        new_place = bring_in(args.folder, work_repos, settings.get("projects_folder", "").strip())
    except Stop as stop:
        return fail(str(stop))
    print(f"Moved, every file with it. The folder is now at: {new_place}")
    return 0


def fail(message):
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main(sys.argv[1:]))
