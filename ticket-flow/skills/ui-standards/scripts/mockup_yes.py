"""Ask the engineer's yes to a mock-up (setup rethink M23d, ui-standards step 5).

    python3 mockup_yes.py ask design-system/mockup-<page>.html

The ask waits in the project's .claude/state/yes.json (his_yes.py). The engineer's next yes, typed by them,
approves the mock-up exactly as it is now: the project checks then let the new page through. A change to the
mock-up after the yes needs a new ask.
"""
import argparse
import sys
from pathlib import Path

PLUGIN_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts"
sys.path.insert(0, str(PLUGIN_SCRIPTS))
sys.path.insert(0, str(PLUGIN_SCRIPTS / "gates"))
import gate_ui  # noqa: E402


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ask the engineer's yes to a mock-up.")
    parser.add_argument("action", choices=["ask"])
    parser.add_argument("mockup", help="the mock-up file, design-system/mockup-<page>.html")
    args = parser.parse_args(argv)
    mockup = Path(args.mockup)
    if not mockup.is_file():
        print(f"Not found: {mockup}. Make the mock-up first (ui-standards, step 4), then ask again.")
        return 1
    gate_ui.ask_yes(gate_ui.project_root(mockup), mockup.resolve())
    print(f"Asked. Tell the engineer to open {mockup} and type yes, or say what to change.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
