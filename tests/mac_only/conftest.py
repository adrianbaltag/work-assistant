"""The Mac-only helpers (mac-only/ at the repo's top) are plain scripts, not a package: put their folders on the path."""
import sys
from pathlib import Path

MAC_ONLY = Path(__file__).resolve().parents[2] / "mac-only"
for folder in (MAC_ONLY / "PYTHON_UTILS", MAC_ONLY / "skills" / "decide" / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))
