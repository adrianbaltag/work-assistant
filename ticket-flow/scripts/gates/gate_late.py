"""Late texts for the M18 guards: a rule text handed to Claude with an event, not at every session start.

Handed only where gates.json has "new_guards": "on"; anywhere else a "would-hand" line is logged. A text is handed
once per session unless the caller says every time; a /compact hands them again. A text file that is missing or
longer than MAX_TEXT hands nothing and logs one FLAG line.

This is the small stand-in for M16's gate_hand.py while that milestone waits: its table can take these rows later.
"""

import gate_core

MAX_TEXT = 2000  # Several texts on one event stay under Claude Code's 10,000-character cap.
NOTES_KEY = "late_handed"


def read(root, session_id, file, limit=MAX_TEXT):
    """The text in this file, or None (missing or too long, with one FLAG line)."""
    try:
        text = file.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as err:
        gate_core.finding(root, session_id, "FLAG", "rules-text", f"{file.name} not handed, it can't be read: {err}")
        return None
    if not text or len(text) > limit:
        gate_core.finding(root, session_id, "FLAG", "rules-text",
                          f"{file.name} not handed: {len(text)} characters, it must hold 1 to {limit}")
        return None
    return text


def hand(root, session_id, key, text, once=True):
    """Hand this text with the event (key names it in the session notes and the log). None = nothing to hand."""
    notes = gate_core.read_notes(root, session_id)
    done = notes.get(NOTES_KEY, [])
    if text is None or (once and key in done):
        return
    if once:
        notes[NOTES_KEY] = [*done, key]
        gate_core.save_notes(root, session_id, notes)
    if gate_core.new_guards_on(root):
        gate_core.add_text(text)
        gate_core.finding(root, session_id, "NOTED", "handed", key)
    else:
        gate_core.finding(root, session_id, "NOTED", "would-hand", key)


def forget(root, session_id):
    """After a /compact the texts are gone from Claude's context: hand them again."""
    notes = gate_core.read_notes(root, session_id)
    if notes.get(NOTES_KEY):
        notes[NOTES_KEY] = []
        gate_core.save_notes(root, session_id, notes)
