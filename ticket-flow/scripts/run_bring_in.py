"""Starter for the bring-in-repo skill. Claude runs it one of three ways:
    run_bring_in.py --list                          the work_repos folders, numbered
    run_bring_in.py "<whole path>"                  the plain move, under the folder's own name
    run_bring_in.py "<whole path>" --into <number>  the join with that ticket folder

The move itself is not in this plugin. It is bring_in.py in the Work Assistant folder, next to settings.ini
(which says where work_repos is). This script only finds that folder, the same way run_hook.py does, and
hands the path over to the app's own Python (.venv). What bring_in.py says goes straight to Claude.

Returns 0 when it worked. Anything else: 1, the reason on stderr, nothing moved.
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))     # run_hook.py sits next to this file

import run_hook  # noqa: E402

MOVE_FILE = "bring_in.py"
NOTHING_MOVED = "Nothing was moved."
USAGE = ('Give --list, or exactly one folder, its whole path in quotes: run_bring_in.py "<whole path>", '
         f'with --into <number> to join it with that folder of the list. {NOTHING_MOVED}')
NOT_FOUND = ("ticket-flow cannot find the Work Assistant folder. Run check_setup.py in that folder, "
             f"then try again. {NOTHING_MOVED}")
NO_PYTHON = ("ticket-flow found the Work Assistant folder ({home}) but not its own Python (.venv). "
             f"Do Step 2 of INSTALL.md in that folder, then try again. {NOTHING_MOVED}")


def venv_python(home):
    """The app's own Python: .venv\\Scripts\\python.exe on Windows, .venv/bin/python on a Mac. None = no .venv."""
    for inside in ("Scripts/python.exe", "bin/python"):
        python = Path(home) / ".venv" / inside
        if python.is_file():
            return python
    return None


def fail(message):
    sys.stderr.write(message + "\n")
    return 1


def known_shape(argv):
    """--list alone, one folder, or one folder then --into and a number."""
    if argv == ["--list"]:
        return True
    if len(argv) == 1:
        return not argv[0].startswith("-")
    return len(argv) == 3 and not argv[0].startswith("-") and argv[1] == "--into" and argv[2].isdigit()


def main(argv, plugin_root=None, claude=None, run=None):
    """Returns the exit code of bring_in.py, or 1 when it could not be started."""
    if not known_shape(argv):
        return fail(USAGE)
    plugin_root = plugin_root or Path(__file__).resolve().parent.parent
    home = run_hook.find_home(plugin_root, claude or run_hook.claude_folder(os.environ))
    if home is None:
        return fail(NOT_FOUND)
    python = venv_python(home)
    if python is None:
        return fail(NO_PYTHON.format(home=home))
    run = run or (lambda command: subprocess.run(command).returncode)
    try:
        return run([str(python), str(home / MOVE_FILE), *argv])
    except OSError as err:
        return fail(f"ticket-flow could not start the move ({err}). {NOTHING_MOVED}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
