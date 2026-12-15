"""The one script that moves a handoff (setup rethink M10). Claude runs it from the project folder (or below it).

    swap_handoff.py ask swap      before his yes: records the ask, says what to show him
    swap_handoff.py ask finish    before his yes to "Is <name> finished?" (nothing left for a new handoff)
    swap_handoff.py swap          after his yes: handoffs/HANDOFF.md -> COMPLETED_HANDOFFS/handoff-YYYYMMDD-HHMM.md,
                                  then handoffs/HANDOFF-new.md -> handoffs/HANDOFF.md
    swap_handoff.py finish        after his yes: handoffs/HANDOFF.md -> COMPLETED_HANDOFFS/, no new one

Before the move, the project's dashboard card syncs from the old handoff (setup rethink M12a), so its Last update
lines reach the card's history. No dashboard card = nothing to sync; a card that can't be written = nothing moved,
and his yes is kept (the sync runs before his yes is used up, so a rerun after closing note.md still counts it).

A handoff moves only when every box under ## Next up is ticked, and only after his yes (his_yes.py: typed by him,
after the ask, counted once). It works in every project unless its .claude/gates.json says "new_guards": "off"
(milestone 31; a gates.json that can't be used = off). A refusal = one sentence on stderr, exit 1, nothing moved. Success = one line on stdout, exit 0.
Problems are logged in the project's .claude/state/gates.log (no new log file).
"""
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))                  # run_hook.py and his_yes.py sit next to this file
sys.path.insert(0, str(HERE / "gates"))

import gate_core  # noqa: E402
import his_yes  # noqa: E402
import run_hook  # noqa: E402

log = logging.getLogger("swap_handoff")
log.addHandler(logging.NullHandler())          # no log file yet = say nothing on the screen

USAGE = "Nothing was done: use swap_handoff.py ask swap, ask finish, swap or finish."
NOT_FOUND = ("Nothing was done: ticket-flow cannot find the Work Assistant folder; run check_setup.py in that "
             "folder, then try again.")


class Refusal(Exception):
    """One sentence for Claude and the user: what is wrong and what to do. Nothing has been moved."""


def find_home():
    """The Work Assistant folder, found the way the hooks find it; put on sys.path so its modules import."""
    home = run_hook.find_home(HERE.parent, run_hook.claude_folder(os.environ))
    if home is None:
        raise Refusal(NOT_FOUND)
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    return Path(home)


def load_handoff():
    """handoff.py from the Work Assistant folder."""
    find_home()
    import handoff
    return handoff


def sync_card(repo, settings_file, now):
    """Sync the repo's dashboard card from the old handoff, before it moves (setup rethink M12a).

    After the move the card reads the new handoff, which carries only the newest Last update line: the older ones
    reach the card now or never. Nothing to sync (no settings.ini, the repo not in work_repos, no card) = return.
    """
    import notes
    import project_note as pn
    if not Path(settings_file).is_file():
        return
    try:
        settings = notes.load_settings(settings_file)
    except SystemExit as err:                   # unreadable: same as no dashboard, but say so in the log
        log.warning("Handoff swap: card not synced, %s", err)
        return
    projects = settings.get("projects_folder", "").strip()
    work = pn.work_project(settings.get("work_repos_folder", "").strip(), repo)
    if not projects or work is None or not Path(projects).is_dir():
        return
    try:
        pn.sync(projects, work, now)
    except pn.NoCard:
        return
    except Exception as err:                    # a locked note.md, a bad handoff, anything: nothing has moved yet
        log.warning("Handoff swap refused: card of %s not synced: %s: %s", work.name, type(err).__name__, err)
        raise Refusal(f"Nothing was moved: the dashboard card of {work.name} could not be updated ({err}); close "
                      "its note.md in other programs, then run this again.") from None


def find_repo(cwd, handoff):
    """The folder at or above cwd that holds handoffs/HANDOFF.md."""
    here = Path(cwd)
    for folder in [here, *here.parents]:
        if (folder / handoff.FOLDER / handoff.NAME).is_file():
            return folder
    raise Refusal(f"Nothing was done: there is no {handoff.FOLDER}/{handoff.NAME} in {here} or a folder above it; "
                  "run this from the project folder.")


def read(file, shown):
    try:
        return file.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Handoff swap refused: %s can't be read: %s", file, err)
        raise Refusal(f"Nothing was moved: {shown} can't be read (close it in other programs, save it as UTF-8), "
                      "then try again.") from None


def ready(repo, what, handoff):
    """Check everything but his yes. Returns the old handoff's text."""
    old_shown = f"{handoff.FOLDER}/{handoff.NAME}"
    old = read(repo / handoff.FOLDER / handoff.NAME, old_shown)
    still_open = handoff.boxes(old)[0]
    if still_open:
        raise Refusal(f"Nothing was moved: {len(still_open)} box(es) under ## Next up in {old_shown} are still open; "
                      "the handoff moves only when every box is ticked.")
    if what == "swap":
        new_shown = f"{handoff.FOLDER}/{handoff.NEW_NAME}"
        new_file = repo / handoff.FOLDER / handoff.NEW_NAME
        if not new_file.is_file():
            raise Refusal(f"Nothing was moved: write {new_shown} first (what is left + new boxes), or run "
                          "ask finish if nothing is left.")
        problems = handoff.problems(read(new_file, new_shown))
        if problems:
            raise Refusal(f"Nothing was moved: {new_shown} is not in the agreed shape: {' '.join(problems)}")
    return old


def moved_name(repo, now, handoff):
    """COMPLETED_HANDOFFS/handoff-YYYYMMDD-HHMM.md, with -2, -3 ... when that name is taken."""
    folder = repo / handoff.DONE_FOLDER
    base = f"handoff-{now:%Y%m%d-%H%M}"
    target, count = folder / f"{base}.md", 1
    while target.exists():
        count += 1
        target = folder / f"{base}-{count}.md"
    return target


def move(repo, what, now, handoff):
    """Move the old handoff away and, for a swap, the new one into its place. Returns where the old one went."""
    old = repo / handoff.FOLDER / handoff.NAME
    target = moved_name(repo, now, handoff)
    locked = ("Nothing was moved: {file} is open in another program or locked; close it, then run ask {what} and "
              "ask him again.")
    try:
        target.parent.mkdir(exist_ok=True)
        os.replace(old, target)
    except OSError as err:
        log.warning("Handoff swap refused: %s not moved: %s", old, err)
        raise Refusal(locked.format(file=f"{handoff.FOLDER}/{handoff.NAME}", what=what)) from None
    if what == "swap":
        try:
            os.replace(repo / handoff.FOLDER / handoff.NEW_NAME, old)
        except OSError as err:
            log.warning("Handoff swap refused: %s not renamed: %s", handoff.NEW_NAME, err)
            os.replace(target, old)            # put the old one back: nothing moved
            raise Refusal(locked.format(file=f"{handoff.FOLDER}/{handoff.NEW_NAME}", what=what)) from None
    return target


def ask_text(repo, what, old, handoff):
    if what == "swap":
        return (f"Asked. Show him 'This session' and the boxes of {handoff.FOLDER}/{handoff.NEW_NAME}, and ask him "
                f"to reply yes. After his yes run swap_handoff.py swap: {handoff.FOLDER}/{handoff.NAME} moves to "
                f"{handoff.DONE_FOLDER}/ and {handoff.NEW_NAME} becomes {handoff.NAME}.")
    return (f"Asked. Ask him, word for word: Is {handoff.name_of(old) or 'this project'} finished? After his yes run "
            f"swap_handoff.py finish: {handoff.FOLDER}/{handoff.NAME} moves to {handoff.DONE_FOLDER}/, no new one.")


def main(argv, cwd=None, now=None, log_to_file=False, settings_file=None):
    """Returns 0 when done, 1 when refused. cwd, now and settings_file: tests pass their own
    (settings_file None = settings.ini in the Work Assistant folder)."""
    try:
        if argv not in (["ask", "swap"], ["ask", "finish"], ["swap"], ["finish"]):
            raise Refusal(USAGE)
        handoff = load_handoff()
        repo = find_repo(cwd or Path.cwd(), handoff)
        if log_to_file:
            gate_core.open_log(gate_core.project_log(repo))
        if not gate_core.new_guards_on(repo):
            raise Refusal('Nothing was done: the new handoff flow is off in this project (its .claude/gates.json has '
                          '"new_guards": "off", or it can\'t be read); tell the user.')
        what = argv[-1]
        old = ready(repo, what, handoff)
        if argv[0] == "ask":
            his_yes.ask(repo, what)
            sys.stdout.write(ask_text(repo, what, old, handoff) + "\n")
            return 0
        now = now or datetime.now()
        sync_card(repo, settings_file or find_home() / "settings.ini", now)    # before his yes is used up: a
        if not his_yes.given(repo, what):                                       # refused sync keeps it for the rerun
            raise Refusal(f"Nothing was moved: his yes is missing; run swap_handoff.py ask {what}, ask him, and run "
                          f"{what} again after he replies yes.")
        target = move(repo, what, now, handoff)
    except Refusal as refusal:
        log.warning("Handoff swap refused: %s", refusal)
        sys.stderr.write(f"{refusal}\n")
        return 1
    except Exception as err:                    # a folder with no access, a failed put-back: one sentence, logged
        log.warning("Handoff swap failed: %s: %s", type(err).__name__, err)
        sys.stderr.write(f"Something went wrong while moving the handoff ({err}); check the handoffs and "
                         "COMPLETED_HANDOFFS folders, then tell the user.\n")
        return 1
    done = f"{target.parent.name}/{target.name}"
    if what == "swap":
        sys.stdout.write(f"Swapped: the old handoff is {done}; {handoff.FOLDER}/{handoff.NAME} is the new one.\n")
    else:
        sys.stdout.write(f"Finished: the handoff is {done}; no new one.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:], log_to_file=True))
