"""Sets the project's test command: test_command in .claude/gates.json, in the current folder (milestone 17b).

The user runs it, never Claude (a hook refuses Claude's call). Claude reads the repo for the command and gives the
user this one line; the script never guesses:

    python <plugin>/scripts/set_test_command.py "python -m pytest -q"

It keeps the file's other keys. A new file gets the checks' defaults and the command. What it did goes to the
project's .claude/state/gates.log. What it prints is its real output.
"""

import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "gates"))
import gate_core  # noqa: E402

USAGE = 'Type the test command in quotes, for example: python set_test_command.py "python -m pytest -q"'

logger = logging.getLogger("gates")


class SetupError(Exception):
    """Something the user can fix. The message says what to do."""


def in_git_repo(folder):
    try:
        return gate_core.git_strict(folder, "rev-parse", "--is-inside-work-tree").strip() == "true"
    except gate_core.GitError:
        return False


def read_settings(file):
    """The gates.json there now, or the defaults if there is none. Raises SetupError if it can't be used."""
    if not file.exists():
        return dict(gate_core.DEFAULTS)
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise SetupError(f"{file} can't be read ({err}). Fix it or delete it, then run this again.") from err
    if not isinstance(data, dict):
        raise SetupError(f"{file} must hold one JSON object. Fix it or delete it, then run this again.")
    return data


def set_test_command(folder, command):
    """Write the command into folder's .claude/gates.json. Returns the file. Raises SetupError saying what to do."""
    if not in_git_repo(folder):
        raise SetupError(f"{folder} is not in a Git repo. Go to the project's top folder (cd), then run this again.")
    file = Path(folder) / gate_core.GATES_FILE
    data = read_settings(file)
    data["test_command"] = command
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    except OSError as err:
        raise SetupError(f"Can't write {file}: it may be locked or read-only ({err}). Close any program that has "
                         "it open, then run this again.") from err
    return file


def log_failure(folder, err):
    """The reason goes to the project's gates.log when its .claude folder is there (a failed run makes no folder),
    else to the shared error log, as it does when gates.log can't be written."""
    if (Path(folder) / ".claude").is_dir():
        try:
            gate_core.log_problem(folder, "set_test_command.py: %s", err)
            return
        except OSError:
            pass
    gate_core.open_log(gate_core.ERROR_LOG)
    logger.error("set_test_command.py in %s: %s", folder, err)


def main(argv=None, folder=None):
    """Returns 0 when saved, 1 with a plain error on stderr."""
    args = sys.argv[1:] if argv is None else argv
    folder = Path(folder or Path.cwd())
    try:
        if len(args) != 1 or not args[0].strip():
            raise SetupError(USAGE)
        command = args[0].strip()
        file = set_test_command(folder, command)
    except SetupError as err:
        log_failure(folder, err)
        print(f"Not saved: {err}", file=sys.stderr)
        return 1
    gate_core.record(folder, "NOTED", "test-command", f"set by the user: {command}")
    print(f"Saved. Test command: {command}\n(in {file})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
