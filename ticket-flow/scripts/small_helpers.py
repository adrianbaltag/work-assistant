"""The door's third half: the small helpers' hooks (setup rethink M26). It runs in every folder, ticket folders too.

- SessionStart: the /doctor reminder (doctor_due.py, at most once a day) and the skill fixes still open.
- PostToolUse of the Skill tool, or a typed /<skill>: the run is logged (skills/retro/scripts/skill_runs.py).
- PostToolUse of a Write or Edit of a file named SKILL.md: the label check on it (check_labels.py), handed to Claude.
- Stop: the skill_runs gate. A new guard: it refuses unless the project the session started in says
  "new_guards": "off" in .claude/gates.json; there it blocks at most twice per run, whatever stop_hook_active says
  (its own cap is the loop guard). A project with the switch off: WOULD-BLOCK in its gates.log, nothing counted.
  A session started outside any project is guarded too (milestone 31, group 7 ruling d1): Claude's folder stands in.
Skipped: every other event and file. Prints at most one JSON answer. Returns the texts that block the stop.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN_SKILLS = HERE.parent / "skills"
for folder in (HERE, HERE / "gates", PLUGIN_SKILLS / "retro" / "scripts", PLUGIN_SKILLS / "writing-for-agents" / "scripts"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

import check_labels  # noqa: E402
import doctor_due  # noqa: E402
import skill_runs  # noqa: E402

EDIT_TOOLS = ("Write", "Edit", "MultiEdit")
RULE = "skill-runs"
DOCTOR_STEP = ("A setup checkup is due (the user sees the line). When the user has run /doctor and the reports are saved "
               "as doctor-reports/YYYY-MM-DD.md in Claude Code's folder, run: python3 \"{script}\" done. "
               "Report only: never suggest removing a safety rule, a deny rule or a gate.")


def answer(event_name, contexts=(), message=None):
    """Print one JSON answer, or nothing."""
    out = {}
    if contexts:
        out["hookSpecificOutput"] = {"hookEventName": event_name, "additionalContext": "\n\n".join(contexts)}
    if message:
        out["systemMessage"] = message
    if out:
        sys.stdout.write(json.dumps(out))


def on_start(claude):
    contexts = []
    reminder = doctor_due.session_start(claude)
    if reminder:
        contexts.append(DOCTOR_STEP.format(script=(HERE / "doctor_due.py").as_posix()))
    still_open = skill_runs.open_line(claude)
    if still_open:
        contexts.append(still_open)
    answer("SessionStart", contexts, reminder and reminder["systemMessage"])


def skill_of(event, claude):
    name = event.get("hook_event_name")
    if name == "PostToolUse" and event.get("tool_name") == "Skill":
        return (event.get("tool_input") or {}).get("skill")
    if name == "UserPromptSubmit":
        return skill_runs.typed_skill(event.get("prompt"), claude, event.get("cwd"), PLUGIN_SKILLS)
    return None


def label_check(event):
    path = (event.get("tool_input") or {}).get("file_path")
    if not path or Path(path).name != "SKILL.md" or not Path(path).is_file():
        return
    result = check_labels.check_one(path, [Path(path).parent.parent])
    fix = "" if not result.problems else " Fix the label (the writing-for-agents skill says how), then check again."
    answer("PostToolUse", [f"Skill label check: {result.line()}.{fix}"])


def on_stop(event, claude):
    """The skill_runs gate, under the switch. Returns the texts that block the stop."""
    import gate_core
    start = gate_core.start_folder(event)
    root = (gate_core.find_project(start) if start else None) or gate_core.stand_in()
    session = event.get("session_id")
    if gate_core.new_guards_on(root):
        message = skill_runs.gate(claude, session)
        return [message] if message else []
    waiting = skill_runs.waiting(claude, session)
    if waiting:
        gate_core.record(root, "WOULD-BLOCK", RULE, "skill runs with no record: " + ", ".join(run["skill"] for run in waiting))
    return []


def half(event, claude):
    """One hook event. Returns the texts that block a stop (Stop only), else []."""
    name = event.get("hook_event_name")
    if name == "SessionStart":
        on_start(claude)
        return []
    skill = skill_of(event, claude)
    if skill:
        skill_runs.log_run(claude, event.get("session_id"), event.get("cwd"), skill)
    if name == "PostToolUse" and event.get("tool_name") in EDIT_TOOLS:
        label_check(event)
    if name == "Stop":
        return on_stop(event, claude)
    return []
