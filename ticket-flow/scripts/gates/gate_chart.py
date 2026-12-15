"""The chart guard (setup rethink M24b). See skills/flowchart/SKILL.md, step 3.

Before a Write, Edit or MultiEdit of a chart, any .html file under docs/diagrams/, it runs the flowchart skill's 7
checks (skills/flowchart/scripts/check_chart.py) on the text the edit would leave. Each failure is one finding,
named by its box or arrow. It refuses where gates.json has "new_guards": "on", else logs WOULD-BLOCK.

Skips: every other file (an .html outside docs/diagrams/, any non-.html file in it), and an Edit whose change can't
be applied to the file (the edit tool itself fails then).
"""

import importlib.util
from pathlib import Path, PurePosixPath

import gate_core
import gate_milestones

DIAGRAMS = "docs/diagrams/"
CHECK_SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "flowchart" / "scripts" / "check_chart.py"
_check_chart = None


def check_chart():
    """check_chart.py, loaded once from the flowchart skill's folder."""
    global _check_chart
    if _check_chart is None:
        spec = importlib.util.spec_from_file_location("check_chart", CHECK_SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _check_chart = module
    return _check_chart


def is_chart(path):
    return path.startswith(DIAGRAMS) and PurePosixPath(path).suffix.lower() == ".html"


def before_edit(root, session, path, event):
    """gate_run's PreToolUse Write/Edit/MultiEdit: the 7 checks on the chart this edit would leave."""
    if not is_chart(path):
        return
    after = gate_milestones.text_after(root, event, path)
    if after is None:
        return
    for problem in check_chart().problems(after):
        gate_core.guard(root, session, "chart", f"{path}: {problem}")
