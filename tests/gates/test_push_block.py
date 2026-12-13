"""The push block in ~/.claude must keep working: that folder holds the private setup and is never pushed.

The block is a Git hook on the Mac only, so these tests skip wherever it is missing.
A global core.hooksPath would silently turn it off.
"""

import subprocess
import sys
from pathlib import Path

import pytest

SETUP_REPO = Path.home() / ".claude"
PRE_PUSH = SETUP_REPO / ".git" / "hooks" / "pre-push"

pytestmark = pytest.mark.skipif(sys.platform == "win32" or not PRE_PUSH.is_file(),
                                reason="no push block on this machine")


def test_no_hooks_path_is_set_for_the_setup_repo():
    done = subprocess.run(["git", "-C", str(SETUP_REPO), "config", "--get", "core.hooksPath"],
                          capture_output=True, text=True)

    assert done.stdout == ""


def test_push_block_refuses():
    done = subprocess.run([str(PRE_PUSH)], capture_output=True, text=True)

    assert done.returncode == 1
    assert "never pushed" in done.stderr
