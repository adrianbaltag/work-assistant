"""The milestone checks: no milestones yet, quick fix, one milestone per session, tick proof, list changes,
unfinished session, Git and two sessions on one project.

The rules are under "Milestone tracking" in SETUP-PLAN.md. The two files keep the names and the line format that
project_note.py in work-assistant reads. Each check logs, and the log never holds their text.
In block mode a WOULD-BLOCK refuses.
"""

import re
import time
from functools import partial
from pathlib import Path

import gate_core
import gate_git
import gate_proof

REQUIREMENTS = "requirements.md"
HANDOFF = "handoffs/HANDOFF.md"   # where the work stands (setup rethink M12b); an older project: tracking_log.md
TRACKING_LOG = "tracking_log.md"
PAPERWORK = (REQUIREMENTS, HANDOFF, TRACKING_LOG)
MILESTONE = re.compile(r"\s*[-*]\s+\[([ xX])\]\s+(?:\*\*)?[Mm](\d+[A-Za-z]?)\b(?:\*\*)?")
PLACEHOLDER = re.compile(r"<[^\s<>][^<>]*>")
COMMENT = re.compile(r"<!--.*?-->", re.S)
HEADING = re.compile(r"#{1,2}\s")
NOW_HEADING = "now working on"
DONE_WHEN = re.compile(r"Done when:(.*)", re.I)
TEST_NAME = re.compile(r"[\w./-]*test[\w./-]*\.py(?:::[\w\[\]-]+)*")
SESSIONS_NAME = "sessions.json"
OPEN_SECONDS = 60 * 60  # A session used within the last hour may still be open.


# ---------- reading the two files ----------

def read_text(root, name):
    """A file's text, or None if it isn't there. Odd bytes are replaced, so a damaged file still reads."""
    file = Path(root) / name
    return file.read_text(encoding="utf-8", errors="replace") if file.is_file() else None


def card_text(root):
    """The text of where the work stands: handoffs/HANDOFF.md, else the older tracking_log.md. None = neither."""
    text = read_text(root, HANDOFF)
    return text if text is not None else read_text(root, TRACKING_LOG)


def read_milestones(text):
    """{"M3a": [ticked, the rest of the line]}, in file order. The same lines project_note.py counts.

    A placeholder like <what it delivers> marks the template, and a commented-out line doesn't count.
    """
    found = {}
    for line in COMMENT.sub("", text or "").splitlines():
        match = MILESTONE.match(line)
        if match and not PLACEHOLDER.search(line):
            found["M" + match.group(2).lower()] = [match.group(1) != " ", line[match.end():].strip()]
    return found


def now_working_on(text):
    """The text under "## Now working on", on one line. Only "# " and "## " lines are headings."""
    lines, inside = [], False
    for line in COMMENT.sub("", text or "").splitlines():
        if HEADING.match(line):
            inside = line.lstrip("#").strip().lower() == NOW_HEADING
        elif inside and line.strip():
            lines.append(line.strip())
    return " ".join(lines)


def milestones_of(root):
    return read_milestones(read_text(root, REQUIREMENTS))


def first_open(milestones):
    return next((mid for mid, (ticked, _) in milestones.items() if not ticked), None)


def ticked_since(before, after):
    """Milestones ticked in `after` that weren't ticked in `before`, in file order."""
    return [mid for mid, (ticked, _) in after.items() if ticked and not before.get(mid, [False])[0]]


# ---------- the session ----------

def read_sessions(root, file):
    """{session id: when it was last seen}. A file of the wrong shape is logged and starts again."""
    seen = gate_core.read_json(root, file, {"seen": {}})["seen"]
    usable = isinstance(seen, dict) and all(isinstance(when, (int, float)) for when in seen.values())
    if not usable:
        gate_core.log_problem(root, "%s can't be used, starting again: it isn't a list of sessions and times",
                              file.name)
    return seen if usable else {}


def note_session(root, session_id):
    """Mark this session as using the project. Minutes since another session used it, or None if none did lately."""
    file = Path(root) / gate_core.STATE_FOLDER / SESSIONS_NAME
    now = time.time()
    seen = {name: when for name, when in read_sessions(root, file).items() if now - when < OPEN_SECONDS}
    others = [now - when for name, when in seen.items() if name != str(session_id)]
    seen[str(session_id)] = now
    gate_core.write_json(file, {"seen": seen})
    return int(min(others) // 60) if others else None


def end_session(root, session_id):
    """Take a session that closed off the list, so the next one gets no warning about it."""
    file = Path(root) / gate_core.STATE_FOLDER / SESSIONS_NAME
    seen = read_sessions(root, file)
    if seen.pop(str(session_id), None) is not None:
        gate_core.write_json(file, {"seen": seen})


def start_of(root, config, session_id):
    """The session's notes, holding how the project looked at its first event here. That's saved once."""
    notes = gate_core.read_notes(root, session_id)
    if "start" not in notes:
        milestones = milestones_of(root)
        notes["start"] = {"milestones": milestones, "now": now_working_on(card_text(root)),
                          "code": gate_proof.code_id(root, config)}
        notes["milestones_seen"], notes["passed"] = milestones, []
        gate_core.save_notes(root, session_id, notes)
    return notes


def on_event(root, config, event):
    """Runs first on every event. Returns minutes since another session used the project, or None.

    Only a session that started in this project goes on its list: SessionEnd finds the project from that folder
    alone, so it could never take off a session from somewhere else that edited a file here.
    """
    session = event.get("session_id")
    start = gate_core.start_folder(event)
    started_here = bool(start) and gate_core.find_project(start) == root
    minutes = note_session(root, session) if started_here else None
    start_of(root, config, session)
    if minutes is not None and event.get("hook_event_name") == "SessionStart":
        gate_core.finding(root, session, "FLAG", "two-sessions", f"another session used this project {minutes} min ago")
    return minutes


def brief(root, minutes):
    """The milestone part of the session brief: the current line, Now working on, and the second-session warning."""
    milestones = milestones_of(root)
    current = first_open(milestones)
    if not milestones:
        parts = ["No milestones yet in requirements.md."]
    elif current:
        parts = [f"Current milestone: - [ ] {current} {milestones[current][1]}."]
    else:
        parts = ["Every milestone is ticked."]
    now = now_working_on(card_text(root))
    if now:
        parts.append(f"Now working on: {now}")
    if minutes is not None:
        parts.append(f"Warning: another session used this project {minutes} min ago and may still be open.")
    return " ".join(parts)


def quick_fix_open(root, session_id):
    """Your quick fix, typed in this session, opens it for the rest of the session."""
    return session_id is not None and gate_core.read_proof(root, "quick-fix").get("session") == session_id


# ---------- before an edit ----------

def why_no_milestones(root):
    if not milestones_of(root):
        return "requirements.md holds no milestone yet"
    if card_text(root) is None:
        return f"{HANDOFF} is missing"
    return None


def apply_change(text, change):
    """One Edit change applied to the text. None if its old text isn't there."""
    old, new = change.get("old_string"), change.get("new_string")
    if not isinstance(old, str) or not isinstance(new, str) or old not in text:
        return None
    return text.replace(old, new) if change.get("replace_all") else text.replace(old, new, 1)


def text_after(root, event, name=REQUIREMENTS):
    """The text a file (requirements.md unless named) would hold after this Write, Edit or MultiEdit. None if a
    change can't be applied.

    A MultiEdit holds a list of Edit changes, applied in turn, each to the text the one before left.
    """
    tool_input = event.get("tool_input") or {}
    if event.get("tool_name") == "Write":
        return tool_input.get("content")
    changes = tool_input.get("edits") if event.get("tool_name") == "MultiEdit" else [tool_input]
    if not isinstance(changes, list) or not changes:
        return None
    text = read_text(root, name) or ""
    for change in changes:
        text = apply_change(text, change) if isinstance(change, dict) else None
        if text is None:
            return None
    return text


def before_edit(root, config, session_id, path, event):
    """No milestones yet, edits after a tick, and code edits on main. A quick fix only tags code edits.

    A change to requirements.md is judged here, before it lands, so block mode can refuse it.
    """
    if path == REQUIREMENTS:
        before_requirements_edit(root, config, session_id, event)
        return
    if path in PAPERWORK:
        return
    log = partial(gate_core.finding, root, session_id)
    gate_proof.settle_waiting(root)  # A quick fix typed this turn is in the transcript by now.
    is_code = gate_proof.is_code(config, path)
    if quick_fix_open(root, session_id):
        if is_code:
            log("NOTED", "quick-fix", f"{path}: edit under quick fix")
        return
    notes = start_of(root, config, session_id)
    milestones = milestones_of(root)
    ticked = claude_ticks(notes, milestones)
    if ticked:
        log("WOULD-BLOCK", "one-milestone",
            f"{path}: {', '.join(ticked)} ticked this session, this edit is after the tick")
    if not is_code:
        return
    missing = why_no_milestones(root)
    if missing:
        log("WOULD-BLOCK", "no-milestones", f"{path}: {missing}")
        return
    current, branch = first_open(milestones), gate_core.branch(root)
    on_main_by_choice = (gate_git.read_git_line(root) or ("",))[0] == "main"  # `Git: main, ...` (17a)
    if current and branch in {"main", "master", config["base_branch"]} and not on_main_by_choice:
        log("WOULD-BLOCK", "git", f"{path}: edit on {branch} while {current} is open")


# ---------- a change to requirements.md ----------

def list_changes(seen, now):
    """(level, detail) for each milestone added, removed or reworded. A ticked one must never change."""
    changes = []
    for mid, (was_ticked, was_text) in seen.items():
        if mid not in now:
            changes.append(("WOULD-BLOCK", f"{mid} removed, it was ticked") if was_ticked else
                           ("NOTED", f"{mid} removed"))
        elif was_ticked and not now[mid][0]:
            changes.append(("WOULD-BLOCK", f"{mid} unticked, it was ticked"))
        elif now[mid][1] != was_text:
            changes.append(("WOULD-BLOCK", f"{mid} reworded, it was ticked") if was_ticked else
                           ("NOTED", f"{mid} reworded"))
    changes += [("NOTED", f"{mid} added") for mid in now if mid not in seen]
    return changes


def claude_ticks(notes, milestones):
    """Milestones Claude ticked through its own edits this session, and still ticked.

    A tick made some other way (Adrian's editor, a merge or branch switch) never counts against Claude.
    """
    return [mid for mid in notes.get("claude_ticks", []) if milestones.get(mid, [False])[0]]


def second_ticks(earlier, new):
    """A detail for each new tick while another was already ticked this session."""
    return [f"{mid} ticked, but {', '.join(earlier + new[:number])} was already ticked this session"
            for number, mid in enumerate(new) if earlier + new[:number]]


def before_requirements_edit(root, config, session_id, event):
    """Judge only the change this edit makes, against the file as it is now, so a change made some other way
    (Adrian's editor, a branch switch) never counts against Claude.

    Only what would refuse the edit is logged here. The rest is logged after it, once it has landed. Each new
    tick's proof is worked out here and kept, so the check after the edit doesn't run the tests again.
    """
    notes = start_of(root, config, session_id)
    notes["tick_results"] = None  # Not judged yet: a result from an earlier edit must never stand in for this one.
    notes["file_before"] = milestones_of(root)
    gate_core.save_notes(root, session_id, notes)
    text = text_after(root, event)
    if text is None:
        gate_core.finding(root, session_id, "FLAG", "list-change",
                          "requirements.md checked only after the edit: its old text isn't in the file")
        return
    now, after = milestones_of(root), read_milestones(text)
    refusals = [("list-change", detail) for level, detail in list_changes(now, after) if level == "WOULD-BLOCK"]
    seconds = second_ticks(claude_ticks(notes, now), ticked_since(now, after))
    refusals += [("one-milestone", detail) for detail in seconds]
    results = {mid: [after[mid][1], *proof_of(root, config, after[mid][1])] for mid in ticked_since(now, after)}
    refusals += [("tick-proof", f"{mid}: {detail}") for mid, (_, level, detail) in results.items()
                 if level == "WOULD-BLOCK"]
    notes = gate_core.read_notes(root, session_id)  # Working out a proof can save the notes.
    notes["tick_results"] = results
    gate_core.save_notes(root, session_id, notes)
    for rule, detail in refusals:
        gate_core.finding(root, session_id, "WOULD-BLOCK", rule, detail)


def after_edit(root, config, session_id, path):
    """Log every change to requirements.md since Claude's last edit, and settle each new tick's proof.

    Comparing with Claude's last edit, not the file before this one, also shows a change made some other way.
    The ticks this edit made, the ones judged before it and still ticked, are remembered as Claude's. That's
    judged against the file just before the edit, so a milestone unticked outside Claude and ticked again counts.
    If the edit couldn't be judged before it, its ticks are the ones since the file as it was just before it.
    """
    if path != REQUIREMENTS:
        return
    notes = start_of(root, config, session_id)
    seen, now, known = notes["milestones_seen"], milestones_of(root), notes.get("tick_results")
    if known is None:
        before = notes.get("file_before")  # None: no check ran before this edit, so no tick is known to be Claude's.
        known, mine = {}, ticked_since(now if before is None else before, now)
    else:
        mine = [mid for mid, (text, _, _) in known.items() if mid in now and now[mid] == [True, text]]
    notes["milestones_seen"], notes["tick_results"], notes["file_before"] = now, None, None
    gate_core.save_notes(root, session_id, notes)  # Before any finding, which saves the notes too.
    for level, detail in list_changes(seen, now):
        gate_core.finding(root, session_id, level, "list-change", detail)
    earlier = [mid for mid in claude_ticks(notes, now) if mid not in mine]
    for detail in second_ticks(earlier, mine):
        gate_core.finding(root, session_id, "WOULD-BLOCK", "one-milestone", detail)
    for mid in dict.fromkeys(ticked_since(seen, now) + mine):
        text = now[mid][1]
        result = known.get(mid)
        level, detail = result[1:] if result and result[0] == text else proof_of(root, config, text)
        settle_tick(root, session_id, mid, level, detail)
    notes = gate_core.read_notes(root, session_id)
    notes["claude_ticks"] = list(dict.fromkeys([*notes.get("claude_ticks", []), *mine]))
    gate_core.save_notes(root, session_id, notes)


def tick_result(root, config, words):
    """(level, detail) for a tick, from the words after "Done when:". It runs the named tests itself."""
    if "user check" in words.lower():
        gate_proof.settle_waiting(root)
        code = gate_proof.code_id(root, config)
        if code is not None and gate_proof.proof_is_for(root, "tested-ok", code):
            return "NOTED", "your tested ok covers this code"
        return "WOULD-BLOCK", "user check, but no tested ok for this code"
    names = TEST_NAME.findall(words)
    if not names:
        return "FLAG", "Done when names no test file"
    if not config["test_command"].strip():
        return "FLAG", "no test_command in gates.json to run the named tests with"
    result, why = gate_proof.run_tests(root, config, gate_proof.TEST_TIMEOUT, names)
    if result == "green":
        return "NOTED", f"named tests green ({' '.join(names)})"
    return "WOULD-BLOCK", f"named tests {result}, {why}"


def proof_of(root, config, text):
    """(level, detail) for a tick, from the rest of its line."""
    done_when = DONE_WHEN.search(text)
    return tick_result(root, config, done_when.group(1)) if done_when else ("FLAG", "no Done when: on its line")


def settle_tick(root, session_id, mid, level, detail):
    """Log a tick that landed. A passing one is remembered, so Stop can ask for its commit."""
    if level == "NOTED":
        notes = gate_core.read_notes(root, session_id)
        notes["passed"] = [*notes.get("passed", []), mid]
        gate_core.save_notes(root, session_id, notes)
    gate_core.finding(root, session_id, level, "tick-proof", f"{mid}: {detail}")


# ---------- at stop ----------

def on_stop(root, config, event):
    """An unfinished session, and a passing tick that isn't committed. Nothing commits by itself.

    Block mode sends an unfinished session back once per turn. Claude Code marks the second try with
    stop_hook_active, and that one is let through and logged. Known limit, accepted (Adrian, 2026-11-05): that mark
    is set when any Stop hook refused, so a project's own Stop hook refusing first uses up this one nudge.
    """
    session = event.get("session_id")
    gate_proof.settle_waiting(root)
    notes = start_of(root, config, session)
    start, milestones = notes["start"], milestones_of(root)
    if not quick_fix_open(root, session):
        code = gate_proof.code_id(root, config)
        changed = None not in (code, start["code"]) and code != start["code"]
        noted = now_working_on(card_text(root)) != start["now"]
        if changed and not ticked_since(start["milestones"], milestones) and not noted:
            detail = "code changed, with no tick and no new line under Now working on"
            if event.get("stop_hook_active"):
                detail += ", stopped anyway after one nudge"
            gate_core.finding(root, session, "WOULD-BLOCK", "unfinished-session", detail)
    passed = [mid for mid in notes.get("passed", []) if milestones.get(mid, [False])[0]]
    if passed:
        committed = committed_milestones(root)
        for mid in passed:
            if committed is not None and not committed.get(mid, [False])[0]:
                gate_core.finding(root, session, "FLAG", "git", f"{mid} ticked and passed, but not committed")


def check_commit(root):
    """A commit must never change a ticked milestone, however the change was made (a Bash `sed` included)."""
    if not gate_core.git_output(root, "diff", "--cached", "--name-only", "--relative", "--", REQUIREMENTS):
        return
    before = committed_milestones(root)
    staged = gate_core.git_output(root, "ls-files", "--cached", "--", REQUIREMENTS)
    if before is None or staged is None:
        return
    text = gate_core.git_output(root, "show", f":./{REQUIREMENTS}") if staged.strip() else ""
    if text is None:
        return
    for level, detail in list_changes(before, read_milestones(text)):
        if level == "WOULD-BLOCK":
            gate_proof.would_block(root, "list-change", f"{detail}, in this commit")


def committed_milestones(root):
    """The milestones in the last commit's requirements.md. None if Git can't say, with the reason logged."""
    listed = gate_core.git_output(root, "ls-tree", "--name-only", "HEAD", "--", REQUIREMENTS)
    if listed is None:
        return None
    if not listed.strip():
        return {}
    text = gate_core.git_output(root, "show", f"HEAD:./{REQUIREMENTS}")
    return None if text is None else read_milestones(text)
