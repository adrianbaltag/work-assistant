"""Bring a folder from outside work_repos into it: one move of the whole folder, every file, committed or not.

Two ways, both all or nothing:
- the plain move: the folder comes in under its own name (one rename, never a copy);
- the join, when the project already has a ticket folder in work_repos (he picks its number from --list): the
  ticket folder steps aside as a backup next to work_repos, the repo moves in under the ticket's name (one rename),
  and the ticket's notes are copied in. A name both have stays the repo's; the notes' one is only in the backup.
  He deletes the backup himself.
No file in the moved folder is read, written or renamed. The ticket-flow skill bring-in-repo runs this through
ticket-flow/scripts/run_bring_in.py. Pure Python, no Flask.
"""
import argparse
import logging
import os
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import notes
import prod_folder
import project_note

log = logging.getLogger(__name__)

NOTHING_MOVED = "Nothing was moved."
BACKUP_END = "_notes_backup"
NONE_OF_THESE = '"none of these"'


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
    """Raises Stop when this folder must not move in under its own name. Both paths are whole (resolved)."""
    check_folder(folder, work_repos)
    there = taken(work_repos, folder.name)
    if there is not None:
        raise Stop(f"{there.name} is already in {work_repos}. {NOTHING_MOVED} "
                   "Rename one of the two folders, then try again.")
    if on_completed_tab(projects_folder, folder.name):
        raise Stop(f"{folder.name} has a card on the dashboard's Completed tab, and a card there does not come "
                   f"back by itself. {NOTHING_MOVED} Click Restore on that card first: it also brings the "
                   "folder back when Complete moved it. Then ask again if the folder is still outside work_repos.")


def check_folder(folder, work_repos):
    """Raises Stop when this folder must not move into work_repos at all, under any name."""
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
    not_standing_in(folder)


def not_standing_in(folder):
    if prod_folder.inside(Path.cwd().resolve(), folder):
        raise Stop(f"This session is standing in {folder}, and a folder can't move while a program stands in "
                   f"it. {NOTHING_MOVED} Open Claude in your work_repos folder and ask again.")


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
        raise move_stop(err, folder, work_repos) from err
    return target


def move_stop(err, folder, work_repos):
    """The Stop for a rename of folder that failed: what is in the way and what to do."""
    if prod_folder.other_drive(err):
        return Stop(f"{folder} is on another drive than {work_repos}, and a move between drives is not "
                    f"all or nothing. {NOTHING_MOVED} Move the folder onto the same drive as work_repos "
                    "yourself, then try again.")
    if isinstance(err, PermissionError):
        return Stop(f"Could not move {folder}: a file in it is open in another program, or a terminal or "
                    f"Claude session is standing in that folder. {NOTHING_MOVED} Close them, then try again.")
    return Stop(f"Could not move {folder} ({err.strerror or err}). {NOTHING_MOVED} "
                "Check the folder, then try again.")


# ---------- the numbered list and the join ----------

def choices(work_repos):
    """The project folders in work_repos, in list order: no _ or . names, no files, not the PROD_SCRIPTS folder."""
    return [folder for folder in sorted(Path(work_repos).iterdir(), key=notes.by_name)
            if project_note.is_project_folder(folder) and not prod_folder.has_tag(folder)]


def numbered_list(work_repos):
    """The text he picks a number from."""
    folders = choices(work_repos)
    if not folders:
        return f"{work_repos} has no project folders yet, so the folder comes in under its own name."
    lines = [f"Folders in {work_repos}:"]
    lines += [f"{number}. {folder.name}" for number, folder in enumerate(folders, start=1)]
    lines.append(f"Pick the number of this project's folder, or say {NONE_OF_THESE} to bring the folder in "
                 "under its own name.")
    return "\n".join(lines)


@dataclass
class Joined:
    folder: Path                    # the one folder now: the repo, under the ticket's name, notes copied in
    backup: Path                    # the whole notes folder, outside work_repos
    kept_in_backup: list = field(default_factory=list)   # names both had: only the repo's is in the folder


def join(folder, work_repos, number):
    """Join folder with the ticket folder that has this number in numbered_list. Returns Joined.

    Raises Stop with everything as it was, or, if putting it back failed too, saying where each folder is now.
    """
    try:
        folder, work_repos = Path(folder).expanduser().resolve(), Path(work_repos).resolve()
        check_folder(folder, work_repos)
        folders = choices(work_repos)
    except OSError as err:
        raise Stop(f"Could not check {err.filename or folder} ({err.strerror or err}). {NOTHING_MOVED} "
                   "Make sure you can open that folder, then try again.") from err
    if not 1 <= number <= len(folders):
        raise Stop(f"No number {number} in the list of {work_repos}. {NOTHING_MOVED} "
                   "Ask for the list again and pick one of its numbers.")
    ticket = folders[number - 1]
    not_standing_in(ticket)
    backup = work_repos.parent / f"{ticket.name}{BACKUP_END}"
    if os.path.lexists(backup):
        raise Stop(f"{backup} is already there, from an earlier join. {NOTHING_MOVED} "
                   "Delete it or rename it once nothing in it is missing, then try again.")
    try:
        os.rename(ticket, backup)                     # 1. the notes folder steps aside
    except OSError as err:
        raise move_stop(err, ticket, work_repos) from err
    try:
        os.rename(folder, ticket)                     # 2. the repo moves in under the ticket's name
    except OSError as err:
        stop = move_stop(err, folder, work_repos)
        put_back([(backup, ticket)], stop)
        raise stop from err
    kept, copied = [], []
    try:
        repo_names = {path.name.casefold() for path in ticket.iterdir()}
        for item in sorted(backup.iterdir(), key=notes.by_name):    # 3. the notes are copied in
            if item.name.casefold() in repo_names:
                kept.append(item.name)
                continue
            copied.append(ticket / item.name)
            copy(item, ticket / item.name)
    except OSError as err:
        stop = Stop(f"Could not copy the notes into {ticket} ({reason(err)}). Everything was put back as it was. "
                    f"{NOTHING_MOVED} Close any program that has a file of either folder open, then try again.")
        remove(copied)
        put_back([(ticket, folder), (backup, ticket)], stop)
        raise stop from err
    return Joined(ticket, backup, kept)


def copy(source, target):
    if source.is_dir() and not source.is_symlink():
        shutil.copytree(source, target, symlinks=True, copy_function=shutil.copy2)
    else:
        shutil.copy2(source, target, follow_symlinks=False)


def reason(err):
    """Plain words for a failed copy. shutil.Error holds a list of (source, target, why), one per file."""
    if isinstance(err, shutil.Error) and err.args and isinstance(err.args[0], list) and err.args[0]:
        source, _target, why = err.args[0][0]
        return f"{source}: {why}"
    return f"{err.filename}: {err.strerror}" if err.filename and err.strerror else str(err)


def remove(paths):
    """Remove what the join copied in. A copy that can't be removed is left for put_back's rename to carry."""
    for path in paths:
        try:
            if path.is_dir() and not path.is_symlink():
                shutil.rmtree(path)
            elif os.path.lexists(path):
                path.unlink()
        except OSError as err:
            log.warning("Could not remove the copy %s after a failed join (%s)", path, err)


def put_back(renames, stop):
    """Undo the renames, in order. If one fails, stop's text is replaced: where each folder is now, what to do."""
    for done, (source, target) in enumerate(renames):
        try:
            os.rename(source, target)
        except OSError as err:
            left = [source for source, _target in renames[done:]]
            stop.args = (f"The join failed and could not be put back ({err.strerror or err}). The folders are now "
                         f"at: {', '.join(str(path) for path in left)}. Close every program that has a file of "
                         "these folders open, then move them back by hand or ask for help. Nothing was deleted.",)
            return


# ---------- command line ----------

def main(argv, settings_path=notes.SETTINGS_FILE):
    """--list: print the numbered work_repos folders. A folder: move it into work_repos (settings.ini says where
    that is). A folder and --into N: join it with folder N of the list. Returns 0, or 1 with the reason on stderr
    and nothing moved."""
    parser = argparse.ArgumentParser(prog="bring_in.py", description="Move a folder into work_repos, whole.")
    parser.add_argument("folder", nargs="?", help="the whole path of the folder to bring in, in quotes")
    parser.add_argument("--list", action="store_true", help="print the work_repos folders, numbered")
    parser.add_argument("--into", type=int, metavar="N", help="join the folder with folder N of --list")
    args = parser.parse_args(argv)
    if args.list == bool(args.folder) or (args.list and args.into is not None):
        parser.error('give --list, or a folder, or a folder and --into N')

    try:
        settings = notes.load_settings(settings_path)
    except SystemExit as err:
        return fail(str(err))
    work_repos = settings.get("work_repos_folder", "").strip()
    if not work_repos:
        return fail("settings.ini has no work_repos_folder=. Add it: the folder that holds your project folders.")
    try:
        if args.list:
            print(numbered_list(work_repos))
        elif args.into is not None:
            say_joined(join(args.folder, work_repos, args.into))
        else:
            new_place = bring_in(args.folder, work_repos, settings.get("projects_folder", "").strip())
            print(f"Moved, every file with it. The folder is now at: {new_place}")
    except Stop as stop:
        return fail(str(stop))
    except OSError as err:          # --list on a work_repos that can't be listed
        return fail(f"Could not list {work_repos} ({err.strerror or err}). Check settings.ini "
                    "work_repos_folder=, then try again.")
    return 0


def say_joined(joined):
    print(f"Joined, every file with it. The folder is now at: {joined.folder}")
    if joined.kept_in_backup:
        print(f"Both had these, so the repo's stayed and the notes' are only in the backup: "
              f"{', '.join(joined.kept_in_backup)}")
    print(f"The notes folder as it was: {joined.backup}. Delete it yourself once nothing in it is missing.")


def fail(message):
    print(message, file=sys.stderr)
    return 1


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main(sys.argv[1:]))
