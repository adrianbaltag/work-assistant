"""Read the log of a `claude -p` live try in a few lines, instead of opening the whole JSON file.

    claude -p "<ask>" --output-format stream-json --verbose > try.jsonl      # make the log
    .venv/bin/python tools/live_try_log.py try.jsonl                          # read it

Prints, in order: every tool call (and which helper agent made it), every tool error, and Claude's
replies. Paths are never cut short, so a refused write shows where it went.
"""

import json
import sys
from pathlib import Path

SHOWN = ("file_path", "command", "subagent_type", "skill", "pattern")   # the input fields worth a line
ERROR_CHARS = 300                                                      # an error message is cut after this


def lines(log_file):
    """The log as short readable lines (a list of str)."""
    agents = {}                                  # tool-use id of an Agent call -> the agent's name
    said = []
    for raw in Path(log_file).read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(raw)
        except ValueError:
            continue                             # a line that is not JSON (rare): skip it
        who = agents.get(event.get("parent_tool_use_id"), "")
        who = f"  [{who}] " if who else ""
        message = event.get("message")
        content = message.get("content", []) if isinstance(message, dict) else []   # some events carry plain text
        if event.get("type") == "assistant":
            for part in content:
                if part.get("type") == "tool_use":
                    if part["name"] == "Agent":
                        agents[part["id"]] = part["input"].get("subagent_type", "agent")
                    shown = {key: value for key, value in part["input"].items() if key in SHOWN}
                    said.append(f"{who}TOOL {part['name']} {json.dumps(shown)}")
        elif event.get("type") == "user" and isinstance(content, list):
            for part in content:
                if isinstance(part, dict) and part.get("type") == "tool_result" and part.get("is_error"):
                    said.append(f"{who}ERROR {str(part.get('content'))[:ERROR_CHARS]}")
        elif event.get("type") == "result":
            said.append(f"REPLY ({event.get('num_turns')} turns): {event.get('result', '')}")
    return said


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Give one log file: .venv/bin/python tools/live_try_log.py try.jsonl", file=sys.stderr)
        sys.exit(1)
    try:
        print("\n".join(lines(sys.argv[1])))
    except OSError as err:
        print(f"Couldn't read {sys.argv[1]} ({err.strerror or err}): check the path.", file=sys.stderr)
        sys.exit(1)
