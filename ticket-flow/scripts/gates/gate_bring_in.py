"""The two bring-in guards (milestone 25b). gate_run calls them before each Bash, Write or Edit.

(1) bring-in-shell: a shell move or copy of a folder from outside work_repos into it (mv, cp, Move-Item, Copy-Item,
    robocopy) is refused. The bring-in script moves all or nothing; a shell command stopped by one open file leaves
    half a folder in each place.
(2) bring-in-edit: once the bring-in script ran in a session, a Write or Edit inside the folder it brought in is
    refused for the rest of that session: Claude opens a new session in that folder for the work.
    The run is noted before it starts (PreToolUse), with the folder it moves from; it counts only once that folder is
    gone. The script moves all or nothing, so a refused run leaves it where it was and guards nothing.

Both go by the project the session started in (they refuse unless its gates.json says "new_guards": "off", there
WOULD-BLOCK is logged), as the brain guards do. A session started outside any project: Claude's folder stands in
(milestone 31, group 7 ruling d1). Where work_repos is: work_repos_folder= in the Work Assistant's settings.ini.

Skips:
- a session with no usable work_repos_folder= line;
- a command or an edit that names no path inside work_repos;
- the bring-in script's own run (run_bring_in.py, bring_in.py): it is what records the folder for guard (2);
- a move or copy whose source is a file, or a folder already inside work_repos, or whose destination is outside it;
- --list: it brings nothing in;
- another session: guard (2) holds only in the session that ran the bring-in;
- a run whose source folder is not there before it, or still there after it (the script refused, nothing moved).
"""

import shlex
from pathlib import Path

import gate_core
import gate_edit

SETTING = "work_repos_folder"
OLD_SETTING = "work_jira_folder"                       # notes.OLD_WORK_FOLDER_KEY: a settings.ini from before the rename
SCRIPTS = ("run_bring_in.py", "bring_in.py")
MOVERS = ("mv", "cp", "move-item", "copy-item", "robocopy")
POWERSHELL_MOVERS = ("move-item", "copy-item")
DESTINATION_FLAGS = ("-destination", "-dest")          # their named destination (cp -d means something else)
TAG = ".work-assistant-completed"                      # prod_folder.TAG: the PROD_SCRIPTS folder is no ticket
NOTES_KEY = "brought_in"
SHELL_RULE, EDIT_RULE = "bring-in-shell", "bring-in-edit"


def work_repos_folder(root):
    """work_repos_folder= (or the old work_jira_folder=) from the Work Assistant's settings.ini, or None.
    Standard library only, as brain_folder."""
    home = gate_edit.work_assistant_folder()
    if home is None:
        return None
    settings = home / "settings.ini"
    try:
        lines = settings.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        return None
    except (OSError, UnicodeDecodeError) as err:
        gate_core.log_problem(root, "bring-in guards off: %s not read (save it as UTF-8): %s", settings, err)
        return None
    found = {}
    for line in lines:
        key, _, value = line.partition("=")
        if key.strip() in (SETTING, OLD_SETTING) and value.strip():
            found.setdefault(key.strip(), value.strip())
    key = SETTING if SETTING in found else OLD_SETTING
    if key not in found:
        return None
    if Path(found[key]).is_absolute():
        return Path(found[key])
    gate_core.log_problem(root, "bring-in guards off: %s= in %s is not a full path", key, settings)
    return None


def choices(work_repos):
    """The folders bring_in.py --list numbers, in its order (bring_in.choices; a test keeps the two the same)."""
    folders = [folder for folder in Path(work_repos).iterdir()
               if folder.is_dir() and not folder.name.startswith(("_", ".")) and not (folder / TAG).is_file()]
    return sorted(folders, key=lambda folder: folder.name.casefold())


def words(part):
    """The words of one command, quotes taken off. Not POSIX mode, so a Windows backslash stays a backslash."""
    try:
        return [word.strip("\"'") for word in shlex.split(part, posix=False)]
    except ValueError:                                  # an unclosed quote: judged by spaces
        return [word.strip("\"'") for word in part.split()]


def place(word, cwd):
    path = Path(word).expanduser()
    return (path if path.is_absolute() else Path(cwd) / path).resolve()


def inside(path, folder):
    """Is path folder itself or below it? Capitals don't count, as on Windows."""
    try:
        Path(str(path).casefold()).relative_to(Path(str(folder).casefold()))
        return True
    except ValueError:
        return False


def runs_script(part_words):
    """The words after the bring-in script, or None when this command does not run it."""
    for number, word in enumerate(part_words):
        if Path(word.replace("\\", "/")).name in SCRIPTS:
            return part_words[number + 1:]
    return None


def mover(part_words):
    """The paths of a move or copy, split into (sources, destination). None when it is no move or copy."""
    if not part_words or Path(part_words[0].replace("\\", "/")).name.casefold() not in MOVERS:
        return None
    verb = Path(part_words[0].replace("\\", "/")).name.casefold()
    plain, destination, after_flag = [], None, False
    for word in part_words[1:]:
        if after_flag:
            destination, after_flag = word, False
        elif verb in POWERSHELL_MOVERS and word.casefold() in DESTINATION_FLAGS:
            after_flag = True
        elif not word.startswith("-") and not (verb == "robocopy" and word.startswith("/") and len(word) <= 4):
            plain.append(word)
    if destination is None:
        if verb == "robocopy":                          # robocopy <source> <destination> [files]
            if len(plain) < 2:
                return None
            return plain[:1], plain[1]
        if len(plain) < 2:
            return None
        return plain[:-1], plain[-1]
    return plain, destination


def check_shell(root, session_id, event, work_repos):
    """Guard (1), and the record guard (2) reads: the folder a bring-in run brings in."""
    command = (event.get("tool_input") or {}).get("command") or ""
    cwd = event.get("cwd") or root
    for part in gate_edit.split_commands(command):
        part_words = words(part)
        after = runs_script(part_words)
        if after is not None:
            remember(root, session_id, brought_in(after, work_repos, cwd), source_of(after, cwd))
            continue
        found = mover(part_words)
        if found is None:
            continue
        sources, destination = found
        if not inside(place(destination, cwd), work_repos):
            continue
        for source in sources:
            path = place(source, cwd)
            if path.is_dir() and not inside(path, work_repos):
                gate_core.guard(root, session_id, SHELL_RULE,
                                f"a shell move or copy of the folder {path} into work_repos: only the bring-in "
                                "script moves a folder in, all or nothing")
                return


def brought_in(after, work_repos, cwd):
    """The folder in work_repos this bring-in run brings in, or None (--list, or a number not in the list)."""
    if not after or after[0] == "--list":
        return None
    if len(after) >= 3 and after[1] == "--into" and after[2].isdigit():
        folders = choices(work_repos)
        number = int(after[2])
        return folders[number - 1] if 1 <= number <= len(folders) else None
    return Path(work_repos) / place(after[0], cwd).name


def source_of(after, cwd):
    """The folder this bring-in run moves from, or None (--list)."""
    return place(after[0], cwd) if after and after[0] != "--list" else None


def remember(root, session_id, folder, source):
    """Note the run, with the folder it moves from: it counts only once that folder is gone (check_edit)."""
    if folder is None or source is None or not source.is_dir():
        return
    notes = gate_core.read_notes(root, session_id)
    kept = notes.get(NOTES_KEY, [])
    entry = {"folder": str(folder), "source": str(source)}
    if entry not in kept:
        notes[NOTES_KEY] = [*kept, entry]
        gate_core.save_notes(root, session_id, notes)


def moved_in(entry):
    """The folder a noted run brought in, or None while its source is still there (refused, or not run yet)."""
    if isinstance(entry, str):                          # a note from before the source was kept
        return entry
    if not isinstance(entry, dict) or not entry.get("folder") or Path(entry.get("source") or "").exists():
        return None
    return entry["folder"]


def check_edit(root, session_id, event):
    """Guard (2): a Write or Edit inside a folder this session brought in."""
    tool_input = event.get("tool_input") or {}
    file = tool_input.get("file_path") or tool_input.get("notebook_path")
    if not file:
        return
    for folder in filter(None, map(moved_in, gate_core.read_notes(root, session_id).get(NOTES_KEY, []))):
        if inside(Path(file).resolve(), Path(folder).resolve()):
            gate_core.guard(root, session_id, EDIT_RULE,
                            f"{Path(folder).name} was brought in this session: Open Claude in that folder to start "
                            "work on it")
            return


def guard_event(root, session_id, event, edit_tools):
    """Run the guard that fits this PreToolUse event. gate_run collects the refusals."""
    work_repos = work_repos_folder(root)
    if work_repos is None:
        return
    if event.get("tool_name") == "Bash":
        check_shell(root, session_id, event, Path(work_repos).resolve())
    elif event.get("tool_name") in edit_tools:
        check_edit(root, session_id, event)
