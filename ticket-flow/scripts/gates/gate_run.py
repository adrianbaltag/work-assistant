"""Sends each hook event to its checks. gates.py calls this, and catches anything it lets through.

Each run returns the refusals block mode collected, as (rule, detail) pairs. gates.py turns them into the exit code.
"""

import json
import os
import sys
from pathlib import Path

import gate_core  # first: the broken-file test expects a crash here to be the one logged
import gate_chart
import gate_edit
import gate_git
import gate_hand
import gate_handoff
import gate_laptop
import gate_milestones
import gate_proof
import gate_review
import gate_ui
import gate_words
import gate_bring_in  # after gate_core: a broken gate_core must be the first import to fail

EDIT_TOOLS = ("Edit", "Write", "MultiEdit")
BRAIN_EDIT_TOOLS = (*EDIT_TOOLS, "NotebookEdit")
SHELL = "Bash"
HANDBACK = "SubagentHandback"
FIXES = {
    "test-first": "Write or change a test file for this first (test_globs in .claude/gates.json say which files count).",
    "skipped-skill": "Run the ui-standards skill first.",
    "no-milestones": "Add a milestone to requirements.md, and create handoffs/HANDOFF.md, first.",
    "one-milestone": "One milestone per session: write a progress note and stop. The next one is for a new session.",
    "git": "Make a branch for the open milestone first: git switch -c feat/<milestone>.",
    "list-change": "Ticked milestones never change. Leave the line as it was.",
    "tick-proof": "Make the named tests pass, or for a user check ask the user to type: tested ok.",
    "writing-for-agents": "Run the writing-for-agents skill, then make this edit again.",
    "brain-write": "Save the fact with brain_save.py (the second-brain skill says how), not with this tool.",
    "brain-shell": "Save the fact with brain_save.py (the second-brain skill says how), and read brain files with "
                   "the Read tool.",
    "handoff-shape": "Write the handoff in the shape the handoff skill shows: every heading in order, tick boxes "
                     "under ## Next up, each Last update line starting 'YYYY-MM-DD — ', no login.",
    "handoff-place": "The handoff is handoffs/HANDOFF.md (the next one: handoffs/HANDOFF-new.md); nothing else goes "
                     "in handoffs/.",
    "handoff-done": "Only swap_handoff.py moves a handoff to COMPLETED_HANDOFFS/ (the handoff skill says how).",
    "open-items-place": "OPEN ITEMS live in the second brain only (brain_save.py open-item add, after the user's "
                        "yes); a repo keeps its work in handoffs/HANDOFF.md.",
    "handoff-shell": "Change the handoff with the Write or Edit tool, read it with the Read tool, and move it only "
                     "with swap_handoff.py.",
    "unfinished-session": "Write one line under '## Now working on' in handoffs/HANDOFF.md about where this stands.",
    "bring-in-shell": "Bring the folder in with the bring-in-repo skill: its script moves all or nothing.",
    "bring-in-edit": "Open Claude in that folder to start work on it.",
    "commit-check": "Get the missing proofs first: tests green, a code-reviewer PASS on this exact code, a changed "
                    "test, and the user's tested ok for screen work.",
    **{gate_hand.rule_of(moment): gate_hand.FIX for moment, (how, _) in gate_hand.MOMENTS.items()
       if how == gate_hand.REFUSE},
    "force-push": "Never force-push. Push normally, or stop and tell the user why the push was rejected.",
    "add-all": "Name each file: git add a.py tests/test_a.py, then git commit -m \"...\" (no -a).",
    "git-push": "Don't push here: the user pushes. Only the user changes the Git: line in CLAUDE.md.",
    "git-line": "Ask the user to type the pick: main, no push   or   branch, push. Then write that line only.",
    "e2e": "Make the e2e tests in tests/e2e pass, then commit again.",
    "test-delete": "Keep the test. A wrong test is fixed, never deleted; if it truly must go, ask the user.",
    "test-command": "Give the user this command to type themselves; Claude never runs set_test_command.py.",
    "gates-file": "Leave .claude/gates.json as it is. Tell the user what should change; they edit it.",
    "hex-root": "Make each new colour a hex token in the one :root block, and use var(--name) where it is needed.",
    "mockup": "Follow the ui-standards mock-up flow (steps 4 to 6) for this page, or ask the user; only the user "
              "can type: no mock-up for this one.",
    "open-finding": "Settle every finding in review-notes.md first: the user picks it for repair or leaves it, and "
                    "a picked one leaves 'Open' when a repair check says FIXED. Then tick.",
    "third-round": "Two repair checks are done. Ask the user to pick one: another round (they type: another round), "
                   "split the milestone, or think the approach over.",
    "repair-count": "The repair count only goes up, and a block with a count keeps its number. Leave 'Repair checks so "
                    "far' as it was. A Tidy that must move a block with a count above 0: stop and ask the user.",
    "other-logging": "Use only the standard logging library (import logging) on this laptop.",
    "plugin-at-work": "At work the plugin is never edited: save the finding as one line in the brain's retro_issues/ "
                      "(the retro skill says how); it is built on the Mac.",
    "glossary": "Put the address or login in the brain (the second-brain skill), not in the glossary: it holds "
                "words and what they mean.",
    "chart": "Fix what the chart check names (the flowchart skill, step 3), then write the chart again.",
}


def project_of(event):
    """The project an event belongs to. A file tool goes by its file, anything else by the session's folder.

    SessionEnd goes by the folder the session started in, as that's the project whose list it's on.
    """
    if event.get("hook_event_name") == "SessionEnd":
        start = gate_core.start_folder(event)
    else:
        start = (event.get("tool_input") or {}).get("file_path") or event.get("cwd")
    return gate_core.find_project(start) if start else None


def write_brief(root, config, minutes, session_id=None):
    """Plain facts about the project, its current milestone, and any second session. Claude sees this at the start."""
    mode = "blocking" if config["mode"] == "block" else "watch-only"
    brief = (f"Project checks are in {mode} mode. Branch: {gate_core.branch(root) or 'unknown'}. "
             f"Test command: {config['test_command'] or 'none set'}. {gate_milestones.brief(root, minutes)}")
    brief = "\n\n".join([brief, *gate_git.start_texts(root, session_id)])
    gate_core.add_text(brief)


def write_texts(event):
    """Every text this event collected, as ONE JSON answer: the door reads one object from each half."""
    texts = gate_core.take_texts()
    if texts:
        sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": event.get("hook_event_name"),
                                                            "additionalContext": "\n\n".join(texts)}}))


def typed_skill(prompt):
    """The skill name if the message is a slash command, else None."""
    words = gate_proof.typed_text(prompt).split()
    return words[0][1:] if words and words[0].startswith("/") else None


def skill_of(event):
    """The skill this event ran, or None. A skill belongs to the session, whichever folder it ran from."""
    if event.get("hook_event_name") == "UserPromptSubmit":
        return typed_skill(event.get("prompt") or "")
    if event.get("hook_event_name") == "PostToolUse" and event.get("tool_name") == "Skill":
        return event["tool_input"].get("skill")
    return None


def on_edit(root, config, event):
    session = event.get("session_id")
    path = gate_core.relative(root, event["tool_input"]["file_path"])
    if path is None:
        return
    if event["hook_event_name"] == "PreToolUse":
        gate_milestones.before_edit(root, config, session, path, event)
        if path == gate_milestones.REQUIREMENTS:
            gate_review.before_tick(root, session, event)
        elif path == gate_review.REVIEW_NOTES:
            gate_review.before_notes_edit(root, session, event)
        gate_edit.check_test_first(root, config, session, path)
        gate_edit.check_skill(root, config, session, path)
        gate_edit.check_agent_text(root, config, session, path)
        gate_handoff.check_edit(root, session, path, event)
        gate_git.check_claude_md(root, session, path, event)
        gate_edit.check_gates_file(root, session, path)
        gate_ui.before_edit(root, config, session, path, event)
        gate_laptop.before_python_edit(root, config, session, path, event)
        gate_words.before_edit(root, session, path, event)
        gate_chart.before_edit(root, session, path, event)
    else:
        gate_edit.check_ruff(root, config, session, path)
        gate_edit.check_colours(root, config, session, path)
        gate_milestones.after_edit(root, config, session, path)
        gate_laptop.after_python_edit(root, config, session, path)
        gate_words.after_edit(root, session, path)


def can_refuse(event):
    """Only these events can be refused. Stop only once per turn: the second try has stop_hook_active set."""
    name = event.get("hook_event_name")
    return name == "PreToolUse" or (name == "Stop" and not event.get("stop_hook_active"))


def refusal_message(refusals):
    """What Claude reads when a check refuses (block mode, or a new guard): each reason, its fix, what to do if wrong."""
    lines = ["The project checks refused this (.claude/gates.json):"]
    for rule, detail in refusals:
        lines.append(f"- {rule}: {detail}")
        lines.append(f"  Fix: {FIXES.get(rule, 'Ask the user.')}")
    lines.append("If a check is wrong, stop and tell the user. Don't work around it.")
    return "\n".join(dict.fromkeys(lines)) + "\n"


def handle(root, event):
    """Send one event to its checks."""
    name, tool = event.get("hook_event_name"), event.get("tool_name")
    if name == "SessionEnd":  # Claude Code gives this event very little time, so it does only this.
        gate_milestones.end_session(root, event.get("session_id"))
        return
    config = gate_core.load_config(root)
    if can_refuse(event):
        gate_core.start_refusing(old_checks=config["mode"] == "block")
    is_tool_event = name in ("PreToolUse", "PostToolUse")
    minutes = gate_milestones.on_event(root, config, event)
    if name == "SessionStart":
        write_brief(root, config, minutes, event.get("session_id"))
    elif name == "UserPromptSubmit":
        gate_proof.note_typed(root, config, event)
        gate_words.on_prompt(root, event)
    elif name == "Stop":
        gate_milestones.on_stop(root, config, event)
        gate_proof.on_stop(root, config, event)
    elif is_tool_event and tool in EDIT_TOOLS:
        on_edit(root, config, event)
    elif name == "PreToolUse" and tool in gate_review.AGENT_TOOLS:
        gate_review.before_agent(root, event.get("session_id"), event)
    elif gate_proof.is_reviewer(event):
        if name == "SubagentStart":
            gate_proof.on_reviewer_start(root, config, event)
        elif name == "SubagentStop":
            gate_proof.on_reviewer_stop(root, event)
        elif is_tool_event and tool == HANDBACK:
            gate_proof.on_reviewer_handback(root, event)
    gate_ui.on_event(root, event)
    gate_hand.on_event(root, config, event)


def run(event):
    """Run one event (Claude Code's JSON, already read), and return its refusals. A failure is logged, in the
    project's own log when it's known.

    A failure refuses nothing, even if a check had refused before it: a bug must never block a session.
    """
    root, where = None, "gates"
    gate_core.take_texts()
    gate_core.lent.clear()
    try:
        where = str(event.get("hook_event_name"))
        skill = skill_of(event)
        if skill:
            gate_edit.note_skill(event.get("session_id"), skill)
        root = project_of(event)
        if root and where != "SessionEnd":
            gate_ui.keep_mockup_yes(root)     # before anything can ask again (a shell command too)
        if root and event.get("tool_name") != SHELL:  # a shell command meets the shell guards only (7b, 17a)
            handle(root, event)
        elif root and event.get("hook_event_name") == "PreToolUse":
            gate_core.start_refusing(old_checks=False)
            gate_handoff.check_shell(root, event.get("session_id"), event)
        elif root is None:
            if where == "SessionStart":
                write_outside_text(event)
            root = outside(event)
        refused = (gate_core.stop_refusing() + shell_guards(root, event) + brain_guards(event)
                   + bring_in_guards(event) + plugin_guards(event) + outside_glossary_guards(event))
        write_texts(event)
        return set_test_command_guard(root, event) + refused
    except Exception:
        gate_core.stop_refusing()
        gate_core.take_texts()
        gate_core.record_failure(root, where)
        return []


def write_outside_text(event):
    """Session start in a folder with no gates.json: a git repo gets the Git: line ask (none in its CLAUDE.md) and
    the test command text (GUARDS_EVERYWHERE, on from milestone 31). Any other folder: nothing."""
    for text in gate_git.start_texts_outside(gate_core.start_folder(event)):
        gate_core.add_text(text)


def set_test_command_guard(root, event):
    """Claude running set_test_command.py is refused in every folder, switch or not: the user runs it (17b).

    Not switched: the script is new, so nothing that works today stops working.
    """
    if event.get("hook_event_name") != "PreToolUse" or event.get("tool_name") != SHELL:
        return []
    if not gate_git.runs_set_test_command((event.get("tool_input") or {}).get("command") or ""):
        return []
    rule, detail = "test-command", "Claude ran set_test_command.py: the user runs it"
    if root is not None:
        gate_core.record(root, "BLOCKED", rule, detail)
    return [(rule, detail)]


def shell_guards(root, event):
    """Before Claude's shell command: the git guards (17a). Returns the refusals. root: the project, or the folder
    outside() judged (milestone 31, ruling d1). None (no folder known): nothing.

    They are new guards: gates.json's new_guards says whether they refuse or only log (a judged folder: its owner's).
    """
    if root is None or event.get("hook_event_name") != "PreToolUse" or event.get("tool_name") != SHELL:
        return []
    try:
        gate_core.start_refusing(old_checks=False)
        gate_git.check_shell(root, event.get("session_id"), event)
        return gate_core.stop_refusing()
    except Exception:
        gate_core.stop_refusing()
        gate_core.record_failure(root, "shell guard")
        return []


def bring_in_guards(event):
    """Before a file tool or a shell command: the two bring-in guards (gate_bring_in). Returns the refusals.

    They go by the project the session started in, as the brain guards do. A session started outside any project is
    guarded too (milestone 31, ruling d1): Claude's folder stands in.
    """
    if event.get("hook_event_name") != "PreToolUse" or event.get("tool_name") not in (*BRAIN_EDIT_TOOLS, SHELL):
        return []
    start = gate_core.start_folder(event)
    root = (gate_core.find_project(start) if start else None) or gate_core.stand_in()
    try:
        gate_core.start_refusing(old_checks=False)
        gate_bring_in.guard_event(root, event.get("session_id"), event, BRAIN_EDIT_TOOLS)
        return gate_core.stop_refusing()
    except Exception:
        gate_core.stop_refusing()
        gate_core.record_failure(root, "bring-in guard")
        return []


def outside(event):
    """An event in no project (no gates.json at or above its file, or its folder): every new guard runs there too
    (milestone 31; group 7 ruling d1). Returns the folder it judged, for the shell guards, else None.

    The folder: the git top of the file (a file tool) or of the event's folder, else that folder itself. It is lent
    (gate_core.lend): the defaults, and the switch and log of the project the session started in, else Claude's
    folder stands in (ruling d2). What runs: the edit guards (writing-for-agents, ui-standards, handoff, Git: line,
    gates.json, page guards, review, chart, logging, decisions), the reviewer-start guard, the wait-what text, the
    logging and decision texts after an edit, the handoff shell guard, the rule-text hands and the page hands;
    gate_run.run adds the git, brain, bring-in, plugin and glossary guards. A typed word is noted, so a typed Git:
    pick counts here too.
    Skips: SessionEnd (it only closes the milestone list, an old check); an event with no file to edit whose folder
    is in a project (a Read of an outside file names it, but the event is that project's); a file in the brain folder (the brain
    guards judge it); a file outside the judged folder; a page (front-end file) in no git repo: an explain page,
    which the page guards and the page hand skip (gate_ui's skip list: "outside the project"); the old checks (test
    first, proof, mode, ruff, colours on save, milestones): they need a gates.json's test command.
    """
    name, tool = event.get("hook_event_name"), event.get("tool_name")
    if name == "SessionEnd":
        return None
    tool_input = event.get("tool_input") or {}
    file = tool_input.get("file_path") if tool in EDIT_TOOLS else None
    if not file and event.get("cwd") and gate_core.find_project(event["cwd"]):
        return None                                 # a Read of an outside file: the session's project's event
    folder, in_git = judged_folder(file or event.get("cwd"))
    if folder is None:
        return None
    start = gate_core.start_folder(event)
    owner = (gate_core.find_project(start) if start else None) or gate_core.stand_in()
    if file:
        brain = gate_edit.brain_folder(owner)
        if brain is not None and gate_edit.is_brain_file(Path(brain).resolve(), Path(file).resolve()):
            return None
    gate_core.lend(folder, owner)
    gate_ui.keep_mockup_yes(folder)
    if can_refuse(event):
        gate_core.start_refusing(old_checks=False)
    if tool == SHELL:
        if name == "PreToolUse":
            gate_handoff.check_shell(folder, event.get("session_id"), event)
        return folder
    config = gate_core.load_config(folder)
    explain_page = bool(file) and not in_git and Path(file).suffix.lower() in gate_edit.FRONT_END_FILES
    if name == "UserPromptSubmit":
        gate_proof.note_typed(folder, config, event)
        gate_words.on_prompt(folder, event)
    elif name == "PreToolUse" and file:
        outside_edit(folder, config, event, file, explain_page)
    elif name == "PostToolUse" and file:
        outside_after_edit(folder, config, event, file)
    elif name == "PreToolUse" and tool in gate_review.AGENT_TOOLS:
        gate_review.before_agent(folder, event.get("session_id"), event)
    gate_ui.on_event(folder, event)
    if not explain_page:
        gate_hand.on_event(folder, config, event)
    return folder


def judged_folder(path):
    """(the git top folder of path, True), else (its ticket folder, False). (None, False): no path.

    Outside git (a new ticket folder has no git yet) the nearest folder that exists is walked up to its ticket
    folder (ticket_folder, else marked_folder), so <ticket>/handoffs/HANDOFF.md is judged as handoffs/HANDOFF.md."""
    if not path:
        return None, False
    folder = Path(path)
    while not folder.is_dir() and folder != folder.parent:
        folder = folder.parent
    try:
        return Path(gate_core.git_strict(folder, "rev-parse", "--show-toplevel").strip()), True
    except gate_core.GitError:
        return ticket_folder(folder) or marked_folder(folder), False


PROJECT_MARKS = ("requirements.md", "handoffs", ".claude")   # what a project folder holds (ticket_start, clear-ticket)


def ticket_folder(folder):
    """The folder right under work_repos (settings.ini's work_repos_folder=) that folder is in, or None. The same
    rule as project_note.work_project: capitals don't count; _templates, hidden folders and PROD_SCRIPTS (its tag
    file) are no tickets."""
    work_repos = gate_bring_in.work_repos_folder(gate_core.stand_in())
    if work_repos is None:
        return None
    root, here = Path(work_repos).resolve(), Path(folder).resolve()
    deep = len(root.parts)
    if len(here.parts) <= deep or [p.casefold() for p in here.parts[:deep]] != [p.casefold() for p in root.parts]:
        return None
    ticket = Path(*here.parts[:deep + 1])
    if ticket.name.startswith(("_", ".")) or (ticket / gate_bring_in.TAG).is_file():
        return None
    return ticket


def marked_folder(folder):
    """A folder outside work_repos: the nearest folder at or above it that holds a PROJECT_MARKS item, never the home
    folder or above (home holds ~/.claude). None found = folder itself."""
    home = Path.home().resolve()
    for place in [folder, *Path(folder).parents]:
        resolved = place.resolve()
        if resolved == home or resolved in home.parents:
            break
        if any((place / mark).exists() for mark in PROJECT_MARKS):
            return place
    return folder


def outside_edit(folder, config, event, file, explain_page):
    """The new edit guards on a file in no project. writing-for-agents sees the whole path, as before (a ~/.claude
    text is agent text wherever the judged folder is). An explain page skips the page guards (outside's skips)."""
    session = event.get("session_id")
    gate_edit.check_agent_text(folder, config, session, Path(file).as_posix())
    path = gate_core.relative(folder, file)
    if path is None:
        return
    if path == gate_milestones.REQUIREMENTS:
        gate_review.before_tick(folder, session, event)
    elif path == gate_review.REVIEW_NOTES:
        gate_review.before_notes_edit(folder, session, event)
    gate_handoff.check_edit(folder, session, path, event)
    gate_git.check_claude_md(folder, session, path, event)
    gate_edit.check_gates_file(folder, session, path)
    gate_laptop.before_python_edit(folder, config, session, path, event)
    gate_words.note_new_decision(folder, session, path, event)   # the glossary: outside_glossary_guards
    gate_chart.before_edit(folder, session, path, event)
    if not explain_page:
        gate_edit.check_skill(folder, config, session, path)
        gate_ui.before_edit(folder, config, session, path, event)


def outside_after_edit(folder, config, event, file):
    """After a file tool on a file in no project: the logging text (a .py file) and a new decision record's text."""
    path = gate_core.relative(folder, file)
    if path is None:
        return
    session = event.get("session_id")
    gate_laptop.after_python_edit(folder, config, session, path)
    gate_words.after_edit(folder, session, path)


def brain_guards(event):
    """Before a file tool or a shell command: Claude writes the brain only through brain_save.py. Returns the
    refusals.

    A brain file sits in no project, so these go by the project the session started in: its gates.json says whether
    they refuse (new_guards) or only log. A session started outside any project is guarded too (milestone 31):
    Claude's folder stands in, its log gets the line.
    """
    name, tool = event.get("hook_event_name"), event.get("tool_name")
    if name != "PreToolUse" or tool not in (*BRAIN_EDIT_TOOLS, SHELL):
        return []
    start = gate_core.start_folder(event)
    root = (gate_core.find_project(start) if start else None) or gate_core.stand_in()
    brain = gate_edit.brain_folder(root)
    if brain is None:
        return []
    try:
        gate_core.start_refusing(old_checks=False)
        session = event.get("session_id")
        if tool == SHELL:
            gate_edit.check_brain_shell(root, session, event, brain)
        else:
            gate_edit.check_brain_edit(root, session, event, brain)
        return gate_core.stop_refusing()
    except Exception:
        gate_core.stop_refusing()
        gate_core.record_failure(root, "brain guard")
        return []


def plugin_guards(event):
    """Before a file tool: no ticket-flow plugin edits on the work laptop (gate_laptop). Returns the refusals.

    A plugin file sits in no project, so this goes by the project the session started in, as brain_guards does. A
    session started outside any project is guarded too: Claude's folder stands in (final review must-fix 5).
    """
    if event.get("hook_event_name") != "PreToolUse" or event.get("tool_name") not in BRAIN_EDIT_TOOLS:
        return []
    start = gate_core.start_folder(event)
    root = (gate_core.find_project(start) if start else None) or gate_core.stand_in()
    try:
        gate_core.start_refusing(old_checks=False)
        gate_laptop.check_plugin_edit(root, event.get("session_id"), event)
        return gate_core.stop_refusing()
    except Exception:
        gate_core.stop_refusing()
        gate_core.record_failure(root, "plugin guard")
        return []



def outside_glossary_guards(event):
    """Before a Write or Edit of a GLOSSARY.md in no project: the glossary guard (gate_words). Returns the refusals.

    The work folder's one glossary sits at its top, outside the ticket folders, so this goes by the project the
    session started in, as brain_guards does. A GLOSSARY.md inside a project is checked by that project (on_edit).
    A session started outside any project is guarded too: Claude's folder stands in (final review must-fix 5).
    """
    if event.get("hook_event_name") != "PreToolUse" or event.get("tool_name") not in EDIT_TOOLS:
        return []
    path = (event.get("tool_input") or {}).get("file_path") or ""
    if Path(path).name.casefold() != gate_words.GLOSSARY or project_of(event) is not None:
        return []
    start = gate_core.start_folder(event)
    root = (gate_core.find_project(start) if start else None) or gate_core.stand_in()
    try:
        gate_core.start_refusing(old_checks=False)
        gate_words.check_glossary(root, event.get("session_id"), path, event)
        return gate_core.stop_refusing()
    except Exception:
        gate_core.stop_refusing()
        gate_core.record_failure(root, "glossary guard")
        return []

def projects_in_commit(top, top_project):
    """The top folder's project, and each project the staged files belong to, once.

    A project can sit in a subfolder of the repo, and Git runs pre-commit only in the top folder.
    """
    staged = gate_core.git_strict(top, "diff", "--cached", "--name-only", "-z").split("\0")
    found = {top_project} | {gate_core.find_project(top / path) for path in staged if path}
    return sorted(found - {None})


def run_commit():
    """Git's pre-commit runs this in the top folder of the repo. Returns the refusals, as run() does.

    Block mode refuses only Claude's commits. Claude Code sets CLAUDECODE=1 in Claude's shell (seen, not documented),
    and a commit Adrian types by hand goes through with its WOULD-BLOCK lines logged.
    """
    root, refused = None, []
    try:
        top = Path.cwd()
        root = gate_core.find_project(top)
        for root in projects_in_commit(top, root):
            if os.environ.get("CLAUDECODE") == "1" and gate_core.load_config(root)["mode"] == "block":
                gate_core.start_refusing()
            gate_proof.commit_check(root)
            gate_milestones.check_commit(root)
            gate_git.log_staged_test_deletes(root)
            refused += gate_core.stop_refusing()
        return refused
    except Exception:
        gate_core.stop_refusing()
        gate_core.record_failure(root, "pre-commit")
        return []
