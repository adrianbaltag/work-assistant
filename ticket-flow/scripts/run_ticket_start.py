"""Starter for the clear-ticket skill's Step 0: run_ticket_start.py "<ticket folder>" --key <KEY>

The work itself is not in this plugin. It is ticket_start.py in the Work Assistant folder, next to settings.ini
(which says where the second brain is). This script only finds that folder, the same way run_hook.py does, and
hands the arguments over to the app's own Python (.venv). What ticket_start.py says goes straight to Claude.

Returns the exit code of ticket_start.py (0 = set up), or 1 with the reason on stderr when it could not start.
"""
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))     # run_hook.py and run_bring_in.py sit next to this file

import run_hook  # noqa: E402
from run_bring_in import venv_python  # noqa: E402

START_FILE = "ticket_start.py"
NOTHING_MADE = "Nothing was made."
NOT_FOUND = ("ticket-flow cannot find the Work Assistant folder. Run check_setup.py in that folder, "
             f"then try again. {NOTHING_MADE}")
NO_PYTHON = ("ticket-flow found the Work Assistant folder ({home}) but not its own Python (.venv). "
             f"Do Step 2 of INSTALL.md in that folder, then try again. {NOTHING_MADE}")


def fail(message):
    sys.stderr.write(message + "\n")
    return 1


def main(argv, home=None, plugin_root=None, claude=None, run=None):
    """Returns the exit code of ticket_start.py, or 1 when it could not be started."""
    if home is None:
        plugin_root = plugin_root or Path(__file__).resolve().parent.parent
        home = run_hook.find_home(plugin_root, claude or run_hook.claude_folder(os.environ))
        if home is None:
            return fail(NOT_FOUND)
    python = venv_python(home)
    if python is None:
        return fail(NO_PYTHON.format(home=home))
    run = run or (lambda command: subprocess.run(command).returncode)
    try:
        return run([str(python), str(Path(home) / START_FILE), *argv])
    except OSError as err:
        return fail(f"ticket-flow could not start {START_FILE} ({err}). {NOTHING_MADE}")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
