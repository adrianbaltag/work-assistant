"""Words and files (setup rethink M18c): "I don't understand" or `?`, the glossary guard, the decisions guard.

1. A typed message that holds "don't understand" (loosely spelled) or is only `?` or `??`: the wait-what steps are
   handed, every time. They are the body of skills/wait-what/SKILL.md: a hook can't run a skill, only hand text.
2. A Write or Edit of a file named GLOSSARY.md whose text after it holds a login (second_brain.find_secret) or a
   web address is refused: those go in the brain.
3. A Write that makes a new file in docs/decisions/: a text says to add its brain line, after the user's yes.
   Once per file.

Skips: wait-what = nothing (every typed message is read); glossary = every file not named GLOSSARY.md, Bash;
decisions = a file that exists already, files outside docs/decisions/, Bash.

Refusals go through gate_core.guard and texts through gate_late, so both follow the new_guards switch.
"""

import re
import sys
from pathlib import Path

import gate_core
import gate_edit
import gate_late
import gate_milestones
import gate_proof

WAIT_WHAT = gate_edit.PLUGIN_ROOT / "skills" / "wait-what" / "SKILL.md"
QUESTION = re.compile(r"\?{1,2}")
NOT_WORD = re.compile(r"\b(?:dont|do\s+not)\s+([a-z]+)")
UNDERSTAND = "understand"
APOSTROPHES = ("'", "’")
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
COMMENT = re.compile(r"<!--.*?-->", re.S)
GLOSSARY = "glossary.md"
ADDRESS = re.compile(r"https?://|\bwww\.", re.I)
DECISIONS = "docs/decisions/"
DECISION_TEXT = ("A new decision record: add its brain line with the ticket-flow:second-brain skill, after the "
                 "user's yes.")
NEW_KEY = "new_decisions"


# ---------- "I don't understand" or ? ----------

def one_off(word, target):
    """Is word the target with at most one letter missing, added, changed, or two side by side swapped?"""
    if word == target:
        return True
    if abs(len(word) - len(target)) > 1:
        return False
    if len(word) != len(target):
        short, long_ = sorted((word, target), key=len)
        return any(long_[:i] + long_[i + 1:] == short for i in range(len(long_)))
    diffs = [i for i, (a, b) in enumerate(zip(word, target)) if a != b]
    if len(diffs) == 1:
        return True
    first, second = (diffs + [None, None])[:2]
    return len(diffs) == 2 and second == first + 1 and word[first] == target[second] and word[second] == target[first]


def asks_again(text):
    """Does this typed message say the last answer did not land?"""
    text = text.strip()
    if QUESTION.fullmatch(text):
        return True
    plain = text.lower()
    for mark in APOSTROPHES:
        plain = plain.replace(mark, "")
    return any(one_off(word, UNDERSTAND) for word in NOT_WORD.findall(plain))


def skill_body(text):
    """A SKILL.md without its front matter and comments: the steps alone."""
    return COMMENT.sub("", FRONT_MATTER.sub("", text)).strip()


def on_prompt(root, event):
    """Hand the wait-what steps when the message asks again. Every time, not once per session."""
    if not asks_again(gate_proof.typed_text(event.get("prompt") or "")):
        return
    session = event.get("session_id")
    text = gate_late.read(root, session, WAIT_WHAT, limit=10 * gate_late.MAX_TEXT)
    gate_late.hand(root, session, "wait-what", skill_body(text) if text else None, once=False)


# ---------- the glossary guard ----------

def secret_finder(root, session_id):
    """second_brain.find_secret from the Work Assistant folder, or None (logged: the address check still runs)."""
    home = gate_edit.work_assistant_folder()
    if home is None or not (home / "second_brain.py").is_file():
        gate_core.finding(root, session_id, "FLAG", "glossary",
                          "login check skipped: the Work Assistant's second_brain.py was not found")
        return None
    if str(home) not in sys.path:
        sys.path.insert(0, str(home))
    import second_brain
    return second_brain.find_secret


def check_glossary(root, session_id, path, event):
    """A GLOSSARY.md that would hold a login or a web address is refused."""
    if Path(path).name.casefold() != GLOSSARY:
        return
    text = gate_milestones.text_after(root, event, path) or ""
    find_secret = secret_finder(root, session_id)
    kind = find_secret(text) if find_secret else ""
    if kind:
        gate_core.guard(root, session_id, "glossary", f"{path}: it would hold {kind}")
    elif ADDRESS.search(text):
        gate_core.guard(root, session_id, "glossary", f"{path}: it would hold a web address")


# ---------- the decisions guard ----------

def is_decision(path):
    return path.startswith(DECISIONS) and len(path) > len(DECISIONS)


def before_edit(root, session_id, path, event):
    """The glossary guard, and remember a Write that is about to make a new decision record."""
    check_glossary(root, session_id, path, event)
    if event.get("tool_name") == "Write" and is_decision(path) and not (Path(root) / path).exists():
        notes = gate_core.read_notes(root, session_id)
        notes[NEW_KEY] = [*notes.get(NEW_KEY, []), path]
        gate_core.save_notes(root, session_id, notes)


def after_edit(root, session_id, path):
    """A new decision record landed: hand the brain text, once for this file."""
    notes = gate_core.read_notes(root, session_id)
    waiting = notes.get(NEW_KEY, [])
    if path not in waiting or not (Path(root) / path).is_file():
        return
    notes[NEW_KEY] = [item for item in waiting if item != path]
    gate_core.save_notes(root, session_id, notes)
    gate_late.hand(root, session_id, f"decision {path}", DECISION_TEXT)
