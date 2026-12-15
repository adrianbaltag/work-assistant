"""The review guards (setup rethink M18a): no tick with an open finding, no third repair round, and the repair count
never goes down.

review-notes.md sits beside requirements.md, one "## M<n> (date)" block per milestone. Its shape is in
build-milestone SKILL.md, Step 5 ("Write it down first"); REPAIR-CHECK.md holds the stop rule after two rounds.

Skips: a project with no review-notes.md, or no block for that milestone; every file but requirements.md and
review-notes.md; agents that are not reviewers.

Each one refuses where gates.json has "new_guards": "on", else it logs WOULD-BLOCK (gate_core.guard).
"""

import re

import gate_core
import gate_milestones
import gate_proof

REVIEW_NOTES = "review-notes.md"
AGENT_TOOLS = ("Agent", "Task")  # the tool's name differs by Claude Code version
MAX_ROUNDS = 2  # repair checks before the user must type "another round"
ANOTHER_ROUND = "another-round"  # gate_proof.OK_WORDS
BLOCK = re.compile(r"^##\s+[Mm](\d+[A-Za-z]?)\b", re.M)
COUNT = re.compile(r"^\s*Repair checks so far:\s*(\d+)", re.M | re.I)
LIST_HEADING = re.compile(r"^([A-Za-z][^:(]*?)\s*(?:\(.*\))?\s*:\s*$")
OPEN_LISTS = ("no answer yet", "open")
EMPTY = "none"


# ---------- reading review-notes.md ----------

def blocks(text):
    """{"M3a": the block's text}, one per "## M<n>" heading. The ids look like gate_milestones' ones."""
    found = {}
    heads = list(BLOCK.finditer(text or ""))
    for number, head in enumerate(heads):
        end = heads[number + 1].start() if number + 1 < len(heads) else len(text)
        found["M" + head.group(1).lower()] = text[head.end():end]
    return found


def open_findings(block):
    """The lines under "No answer yet" and "Open" that are not `none`."""
    found, inside = [], False
    for line in block.splitlines():
        heading = LIST_HEADING.match(line.strip())
        if heading and not line.lstrip().startswith("-"):
            inside = heading.group(1).strip().lower() in OPEN_LISTS
        elif inside and line.strip() and line.strip().lstrip("-* ").strip().lower() != EMPTY:
            found.append(line.strip())
    return found


def notes_now(root):
    return gate_milestones.read_text(root, REVIEW_NOTES)


# ---------- the checks ----------

def before_tick(root, session_id, event):
    """An edit of requirements.md that ticks a milestone whose block still has a finding waiting or open."""
    notes = notes_now(root)
    after = gate_milestones.text_after(root, event)
    if notes is None or after is None:
        return
    found = blocks(notes)
    now = gate_milestones.milestones_of(root)
    for mid in gate_milestones.ticked_since(now, gate_milestones.read_milestones(after)):
        left = open_findings(found.get(mid, ""))
        if left:
            gate_core.guard(root, session_id, "open-finding",
                            f"{mid}: {len(left)} finding(s) in {REVIEW_NOTES} still under 'No answer yet' or 'Open'")


def highest_counts(text):
    """{"M3a": its repair count} for every "## M<n>" heading. A heading that shows up twice (for a moment, in the
    middle of a renumbering) keeps the higher count. A block with no count line counts 0."""
    heads = list(BLOCK.finditer(text or ""))
    found = {}
    for number, head in enumerate(heads):
        end = heads[number + 1].start() if number + 1 < len(heads) else len(text)
        match = COUNT.search(text[head.end():end])
        mid = "M" + head.group(1).lower()
        found[mid] = max(found.get(mid, 0), int(match.group(1)) if match else 0)
    return found


def before_notes_edit(root, session_id, event):
    """An edit of review-notes.md that lowers a block's repair count, or takes away (renames too) a block that has
    one. By number and strict (ruling d1). A block at 0 may move: a Tidy renumbers blocks (TIDY.md step 5), and
    stops to ask the user when a block it must move has a count above 0.
    """
    before = notes_now(root)
    after = gate_milestones.text_after(root, event, REVIEW_NOTES)
    if before is None or after is None:
        return
    now = highest_counts(after)
    for mid, count in highest_counts(before).items():
        if now.get(mid, 0) < count:
            gate_core.guard(root, session_id, "repair-count",
                            f"{mid}: 'Repair checks so far' would go from {count} to "
                            f"{now[mid] if mid in now else 'no block'}")


def another_round(root, session_id):
    """True once for each "another round" the user typed in this session: it allows one more reviewer."""
    gate_proof.settle_waiting(root)
    proof = gate_core.read_proof(root, ANOTHER_ROUND)
    if proof.get("session") != session_id or session_id is None:
        return False
    notes = gate_core.read_notes(root, session_id)
    used = notes.get("rounds_used", [])
    if proof.get("prompt") in used:
        return False
    notes["rounds_used"] = [*used, proof.get("prompt")]
    gate_core.save_notes(root, session_id, notes)
    gate_core.finding(root, session_id, "NOTED", "third-round", "one more repair round: the user typed another round")
    return True


def before_agent(root, session_id, event):
    """A reviewer start when the first open milestone has had MAX_ROUNDS repair checks, unless "another round"."""
    if (event.get("tool_input") or {}).get("subagent_type") not in gate_proof.REVIEWERS:
        return
    notes = notes_now(root)
    current = gate_milestones.first_open(gate_milestones.milestones_of(root))
    if notes is None or current is None:
        return
    count = highest_counts(notes).get(current)
    if count is None or count < MAX_ROUNDS or another_round(root, session_id):
        return
    gate_core.guard(root, session_id, "third-round", f"{current}: {count} repair checks so far")
