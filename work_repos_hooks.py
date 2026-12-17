"""Claude Code hooks that keep the dashboard in step with work_repos. Pure Python, no Flask, no tokens.

The four words, plus the gate:
    python work_repos_hooks.py stop            after every Claude reply
    python work_repos_hooks.py session-start   when a Claude Code session starts
    python work_repos_hooks.py prompt          when you send a prompt (UserPromptSubmit)
    python work_repos_hooks.py after-edit      after Claude edits or writes a file (PostToolUse)
    python work_repos_hooks.py gate            before Claude edits or writes a file (PreToolUse)
The ticket-flow plugin runs them for you: its door (ticket-flow/scripts/door.py) imports this file and calls main().

The second brain (second_brain.py, plugin 0.2.4): one person's folder of lasting facts, found ONLY by brain_folder=
in settings.ini (0.2.16: its own place, no longer <work_repos>/_2nd_brain). In every folder, not only work_repos:
session-start makes it the first time and hands Claude its index; prompt reminds Claude to save a pasted fact;
the gate stops a secret written into it; after-edit checks its index.md after each change in it.

The gate: inside a ticket folder Claude can write notes only (.md files, charts in docs/diagrams/, .sql in queries/) until the creator said yes, then also
PLAN.md, and code only with an approved plan and an open milestone. After a tick in the session, and in a
closed ticket: notes only. A closed ticket opens again with a `## Reopened` heading under its `## Closed`.
The requirements guard (M27): a write of requirements.md needs clear-ticket's Status line and headings, and a
CONFIRMED line the creator's yes under it. It refuses unless the ticket's .claude/gates.json says
"new_guards": "off" (it loads the gates half for that); there it logs WOULD-BLOCK in the ticket's gates.log.
The plan guards (M28): a new milestone line in its shape, a RISKY plan with its dry run, undo steps and approver,
no TBD in PLAN.md. They refuse unless the ticket's .claude/gates.json says "new_guards": "off" (they load the
gates half for that); there they log WOULD-BLOCK in the ticket's gates.log.

Milestone guard: one milestone per session. session-start writes a notepad in the ticket's .claude folder
(which milestones in requirements.md were ticked at the start); a box ticked since then = this session's milestone.

Dashboard messages: the user sends a Note, a Blocker or an Unblock from the dashboard (dashboard_inbox.py keeps
each one as a small file in the ticket's .claude/dashboard-inbox). session-start and prompt hand them to Claude,
who writes them into the card file (handoffs/HANDOFF.md; an older folder: tracking_log.md). Still not written
(the message's words are not in it, see dashboard_inbox.written)? stop reminds once, and the next session-start
hands them over again.

Claude Code sends the hook a small JSON on stdin (we use "cwd" = the folder Claude is in).
We always answer with exit 0 and, when there is something to say, a small JSON on stdout:
    stop: the reminder goes in "additionalContext". Claude reads it and keeps going.
    gate: a "deny" answer with the reason. The write is stopped and Claude reads the reason.
Not exit 2 + stderr: that does the same job, but Claude Code shows it as a red "hook error" with this file's
path, which looks like a crash (tried on Claude Code 2.1.267 and 2.1.326, 2026-11-16).
Any other problem = exit 1, which Claude Code shows but never blocks on.
"""
import importlib
import json
import logging
import os
import re
import sys
from datetime import datetime
from pathlib import Path, PurePath

import dashboard_inbox as inbox
import handoff
import notes
import project_note as pn
import second_brain as sb

log = logging.getLogger(__name__)
HELPER = Path(__file__).with_name("project_note.py")

CREATE_CARD = """This project has no dashboard card yet. Create it now with one command, then carry on:
  {python} {helper} create {name} --title "<short project name>" --goal "<one or two lines: what this project must achieve>"
{powershell}Don't edit the dashboard note.md by hand: the hooks keep it in sync."""

POWERSHELL = "In PowerShell, put & and a space in front of that command (the first path is in quotes).\n"

NEW_FOLDER = """This is a new project folder: {name}.{ticket} Start with the ticket-flow:clear-ticket skill: \
it sets the folder up (CLAUDE.md, handoffs/HANDOFF.md, .gitignore) and gets the ticket clear. No plan and no code before \
the creator's yes: until then only notes (.md files, charts in docs/diagrams/, .sql in queries/) can be written here. \
Once handoffs/HANDOFF.md exists, a hook keeps the dashboard card in sync."""

READ_TICKET = " Read ticket.md first: it holds the Jira description the user pasted."
READ_REQUIREMENTS = (" Read requirements.md first: its last part holds the Jira description the user pasted "
                     "(never change that part).")

OLD_FOLDER = """This project folder ({name}) has no handoffs/HANDOFF.md, so its dashboard card stays empty. \
Before other work, use the ticket-flow:clear-ticket skill: it adds the starter files that are missing and keeps \
what is already in the folder. Until the creator's yes, only notes (.md files, charts in docs/diagrams/, .sql in queries/) can be written here."""

NO_GIT = """This folder ({name}) has no local git yet, so the code reviewer has no diff to read. \
Before other work, offer the user to set it up. Only after they say yes: \
1. If there is no .gitignore here, run the starter script, as "Starter files" in the ticket-flow:clear-ticket skill says. \
2. git init, then git add the files by name (the notes in the top folder, .gitignore and the code; never a data file or a file \
with logins), then git commit -m "Start local history". \
Never push. If the commit fails because git does not know who the user is, tell them to do the "git name" step \
in the work-assistant README. If they say no, carry on; you will ask again next session."""

ONE_STEP = "When the user must act: give ONE step, then wait for their result."

FINISHED = "{ids} ticked this session. One milestone per session: do not start the next one; tell the user to start a new session (or `/clear`)."

TICKED = """{ids} ticked in requirements.md. Finish this milestone now, as Step 6 of the \
ticket-flow:build-milestone skill says, in this order:
1. {log}: under ## Last update add `{today} — {ids} ticked, <proof>, <review>`; put the next unticked \
milestone under ## Now working on and the one after it under ## Next up.
2. If this folder has .git: git add by name the reviewed files, requirements.md, {in_git}PLAN.md, \
review-notes.md if it is there and new charts in docs/diagrams/ and new .sql in queries/ (never every file at once), then git commit -m "{ids} — <what it delivers>". \
Never push.
3. {last}
A code milestone is ticked only after a ticket-flow:code-reviewer review passed, or every "must fix" is fixed, \
or is in review-notes.md with the user's reason. And only when the user has answered every finding: "No answer yet" \
and "Open" in the milestone's block in review-notes.md both say none. \
A milestone with a user check in its "Done when" is ticked only after the user said in chat, in their own words, what they saw, it \
matched, and then they typed `tested ok` (those two words alone, as the whole message). A "yes" to an answer you said first does not count. \
Output in the chat (from a `!` command, or pasted) is shown, not checked: it does not count either. If either is \
missing, tell the user what is missing and do that first. The milestone stays ticked: never untick it.
For the rest of this session only notes (.md files, charts in docs/diagrams/, .sql in queries/, not PLAN.md) can be written in this ticket folder."""
# Step 3 of TICKED. After the last milestone the skill's Step 6 does part 1 of the close first (setup rethink M29).
NEXT_THEN_STOP = "Tell the user what's next, then STOP. One milestone per session: do not start the next one."
LAST_THEN_STOP = ('That was the last milestone: do part 1 of "Closing the ticket" in ticket-flow:build-milestone now '
                  "(the message for the creator, a draft in drafts/, not a milestone), tell the user, then STOP.")

SUMMARY_MISSING = ("This ticket is closed, but its project summary is not written yet ({page} in the second brain). "
                   "Write it now with the ticket-flow:project-summary skill, then tell the user in one line.")
LOG_NOT_UPDATED = "{ids} ticked this session, but {log} is not updated yet: {todo}. Then tell the user what's next and stop."

# A closed ticket: a fault is reopened, a new wish is a new ticket. Said at session start and with a stop.
REOPEN_HOW = ("If the user says something broke or needs a small change (\"reopen: <what broke>\"), use the "
              "ticket-flow:plan-milestones skill (\"Reopening the ticket\"). A new wish is a new ticket with its own "
              "folder: the user makes it with + New project on the dashboard, and it starts there with the "
              "ticket-flow:clear-ticket skill.")

# Where a ticket stands (ticket_state) -> what comes next. Said at session start, and when the gate stops a write.
STEPS = {
    "new": "{name} has no creator's yes yet. Next step: the ticket-flow:clear-ticket skill.",
    "waiting": "{name} waits for the creator's yes. When the user brings the creator's reply: "
               "the ticket-flow:clear-ticket skill.",
    "plan": "The creator said yes on {name}, and there is no approved plan yet. "
            "Next step: the ticket-flow:plan-milestones skill.",
    "build": "{name}: the first open milestone is {milestone}. Next step: the ticket-flow:build-milestone skill. "
             "One milestone per session.",
    "done": "Every milestone of {name} is ticked. Next step: close the ticket with the ticket-flow:build-milestone "
            'skill ("Closing the ticket").',
    "reopened": "{name} was reopened, and its fix milestone is not added yet. Next step: the "
                'ticket-flow:plan-milestones skill ("Reopening the ticket", step 5).',
    # 0.2.1: at work a closed ticket was not even read ("guardrails"). The gate blocks writes only.
    "closed": "{name} is closed. Reading the ticket and answering questions about it is always fine: "
              "only writing is limited. " + REOPEN_HOW,
}

OLD_TICKET_BOTH = """{name} was started before ticket-flow: its requirements.md has no Status line and no \
"Plan approved by" line. Before other work, ask the user these four questions in ONE message, and wait for \
one answer: 1. Did the creator confirm what this ticket is about? 2. Did they add any "but" or extra wish? \
3. What is the creator's name? 4. Do you approve these milestones as the plan? (Before question 4 say the price, \
as Step 0 of the ticket-flow:plan-milestones skill says.) \
Do not ask an answered question a second time for this answer. A question the user left out is asked again, \
once, before anything is written in the file. Still not answered: write nothing, and tell the user what is \
missing. A reply the creator sends later is a new reply: \
it still gets its own "but" question (Step 8 of the ticket-flow:clear-ticket skill). \
A yes on 1 with no "but": add the Status line and the proof, as Step 0 of the ticket-flow:clear-ticket skill says. \
Only then does a yes on 4 count: add the "Plan approved by" line, as Step 0 of the ticket-flow:plan-milestones \
skill says; boxes already ticked stay ticked. Change nothing else in the file. \
A no, or a "but", on 1: the answer to 4 does not count, and the milestones stay a draft until the creator's yes; \
the ticket-flow:clear-ticket skill takes it from there. \
A no on 4 only: the ticket-flow:plan-milestones skill takes it from there."""

OLD_TICKET_ONE = """{name} was started before ticket-flow: its requirements.md has no Status line. \
Before other work, ask the user these three questions in ONE message, and wait for one answer: \
1. Did the creator confirm what this ticket is about? 2. Did they add any "but" or extra wish? \
3. What is the creator's name? \
Do not ask an answered question a second time for this answer. A question the user left out is asked again, \
once, before anything is written in the file. Still not answered: write nothing, and tell the user what is \
missing. A reply the creator sends later is a new reply: \
it still gets its own "but" question (Step 8 of the ticket-flow:clear-ticket skill). \
A yes on 1 with no "but": add the Status line and the proof, as Step 0 of the ticket-flow:clear-ticket skill says, \
and change nothing else in the file. A no, or a "but": that skill takes it from there."""

# Said with every stop, and at session start: on Windows (2026-11-20) Claude offered "write it anyway" in a menu,
# then wrote the stopped file with a shell command. The gate cannot see a shell command, so words must hold here.
NO_WAY_ROUND = """A hook (the gate) stops a write that comes too early in this folder. That stop is final: never \
offer the user a way round it (no "write it anyway", no override), and never write the file another way, such as \
a shell command. If the user asks for it anyway, say no once and name the next step."""
STOP_IS_FINAL = """This stop is final: do not offer to "write it anyway", and do not write the file another way, \
such as a shell command. If the user asks for it anyway, say no once and name the next step."""
NOT_WRITTEN = "Not written: {file}. {why} {can} " + STOP_IS_FINAL + " Tell the user this in one plain sentence."
NOTES_ONLY = "Until the creator's yes, only notes (.md files, charts in docs/diagrams/, .sql in queries/, not PLAN.md) can be written in this ticket folder."
PLAN_ONLY = "Until the plan is approved, only notes (.md files, charts in docs/diagrams/, .sql in queries/) and PLAN.md can be written in this ticket folder."
MILESTONE_FIRST = ('Code needs an open milestone: to change code now, first add a milestone with the '
                   'ticket-flow:plan-milestones skill ("Changing the plan later").')
CLOSED_NOTES = "Only notes (.md files, charts in docs/diagrams/, .sql in queries/, not PLAN.md) can be written in a closed ticket."
LOCKED = "{ids} ticked in this session, and it is one milestone per session."
LOCKED_CAN = """Only notes (.md files, charts in docs/diagrams/, .sql in queries/, not PLAN.md) can be written now: finish the closing steps, then tell the \
user to start a new session (or `/clear`). A ticked milestone stays ticked: never untick it. If the tick was \
a mistake, tell the user, and in the next session add a milestone for the fix with the ticket-flow:plan-milestones skill."""

# Messages the user sent from the dashboard (dashboard_inbox.py). The text in quotes is always the user's own words.
FROM_DASHBOARD = "From the dashboard, sent by the user. The words in quotes are the user's own:"
KIND = {"note": "Note", "blocker": "Blocker", "unblock": "Unblock"}
TOLD_BEFORE = " (told before: not in {log} yet)"
NOT_ON = " (no longer on)"
CUT = " … (cut here: ask the user for the rest)"
TEXT_CHARS = 500        # a longer message is cut: Claude Code cuts a hook's whole text at 10,000 characters
AT_ONCE = 8             # ...and no more messages than this in one text, so the instructions after the list survive
MESSAGES_CHARS = 4000   # the whole messages part at a session start: Claude Code cuts a hook's whole text at 10,000,
                        # and the handoff offer, me.md and the ticket's text share it (over = the part was dropped)
MORE = "{n} more are waiting: you get them later, a few at a time."
MORE_AT_START = "{n} more are waiting in {folder}: you get them later, a few at a time, or read them there now."
# One dated line under ## Last update, starting with the words in dashboard_inbox.LOG_WORDS. The dashboard sync
# leaves such a line off the card: the History already has the user's own line for the message.
LOG_ENTRY = {kind: "{today} — " + words + (" <text>" if kind in inbox.NEEDS_TEXT else "")
             for kind, words in inbox.LOG_WORDS.items()}
ONLY_THEIR_WORDS = ("These lines stay off the dashboard card (it already has the user's own line), so each one "
                    "holds only the user's words: anything you want to add goes on its own dated line.")
WRITE_NOW = ("In your next reply, write each one into {log} yourself: one line per message under "
             "## Last update, like {lines}. " + ONLY_THEIR_WORDS)
WRITE_LATER = ("This folder has no handoffs/HANDOFF.md yet. As soon as it exists, write each one into it yourself: "
               "one line per message under ## Last update, like {lines}. " + ONLY_THEIR_WORDS)
# The user's answer to "stop, or work around it?": Claude's own dated line (it shows on the card, as Claude's).
BLOCKER_ANSWER = "`{today} — Blocker answer: stop` or `{today} — Blocker answer: work on <what>`"
ANSWER_NOTE = ("For a Note: after writing it, answer the user with ONE line of this shape: "
               "`Got your dashboard note: <text>. Written to the log.`")
HOW = {
    "note": ANSWER_NOTE + " If the note needs a new milestone, propose the milestone line and its place (for example "
            "M2b or M4) and wait for the user's OK: the current milestone goes on, one milestone per session. "
            "If the note conflicts with the current milestone, stop and ask.",
    "closed": ANSWER_NOTE + " Then tell the user that this ticket is closed: a fault or a small change can be "
              "reopened (they say \"reopen: <what broke>\"), and a new wish is a new ticket with its own folder, made "
              "with + New project on the dashboard.",
    "blocker": 'For the Blocker: after writing it, tell the user, and ask ONCE: "stop, or work on what the blocker '
               "does not touch?\" Write their answer on its own line under ## Last update, like " + BLOCKER_ANSWER +
               ": the next session follows it and does not ask again, until the user says otherwise or sends an Unblock. "
               "Write no PENDING for it: the dashboard card already shows the user's blocker. "
               "You never clear it: only the user's Unblock on the dashboard does.",
    "unblock": "For the Unblock: the user's blocker is lifted. After writing it, say so in one line.",
}
STANDING = ("Standing fact, not a new message: the user's dashboard blocker is still on{sent}: \"{text}\". "
            "If {log} already holds the user's answer to it (a `Blocker answer:` line written after this "
            "blocker's line), follow that answer and do not ask again: say it in ONE line, for example "
            '"Your blocker is still on. You said: work on the tests. I go on with the tests of M3." '
            "The answer counts until the user says otherwise or sends an Unblock. "
            'No answer there yet? If you have not asked in this session yet, tell the user and ask once: "stop, or '
            "work on what the blocker does not touch?\" Then write their answer under ## Last update, like "
            + BLOCKER_ANSWER + ". Nothing to log for the blocker itself. "
            "You never clear it: only the user's Unblock on the dashboard does.")
NOT_LOGGED = """Not in {log} yet (its words are not in the file since you got this from the dashboard):
{messages}
{more}Write each one under ## Last update now, like {lines}, then tell the user in one line. """ + ONLY_THEIR_WORDS

# The second brain (second_brain.py). Said in every session, wherever it starts.
BRAIN_INTRO = ("Second brain: {path} holds the user's lasting facts (servers, paths, people, libraries and more). "
               "Look things up there before you ask the user, and save a lasting fact the user gives right away: "
               "both with the ticket-flow:second-brain skill. Its index.md:\n\n{index}")
ME_INTRO = "About the user ({link} in the second brain): follow these notes.\n\n{text}"
BRAIN_MADE = "The hook made it just now (first session with this brain_folder=): tell the user in one line."
BRAIN_ADDED = "The hook added new folders to it just now: {names}. Tell the user in one line."
BRAIN_GIT = "Second brain warning: {why} Tell the user in one line."
BRAIN_PROBLEMS = ("Problems in its index.md: fix them with the ticket-flow:second-brain skill before the next save, "
                  "and tell the user in one line:\n{problems}")
BRAIN_FIX = "The second brain's index.md needs fixing after this edit. Fix it now:\n{problems}"
BRAIN_FAILED = "Second brain: {why} Tell the user in one line."
BRAIN_PROBLEMS_SHOWN = 10        # more than this: "and N more", so a big import cannot fill the hook's text
OLD_DOCS_FOLDER = "_docs"        # library notes from before 0.2.4 (plan-milestones wrote them there)
OLD_DOCS = ("An old `{old}` folder is in work_repos (library notes from before the second brain). Offer the user to "
            "move its notes to `{libraries}` with the ticket-flow:second-brain skill, each one listed in index.md "
            "under `## libraries`. Move nothing before their yes.")
SAVE_REMINDER = ("This prompt looks pasted. If it holds a lasting fact a future ticket could need (a server, a path, "
                 "who owns what, how to call a service), save it now with the ticket-flow:second-brain skill and tell "
                 "the user in one line: `Saved: <what>, in <page>`. No lasting fact in it (an error log, a ticket "
                 "text): save nothing and say nothing about it.")
SECRET_STOP = ("Not written: {file}. It holds what looks like {kind}. The second brain never keeps a secret: save the "
               "steps, not the {word} (where it comes from, which environment variable holds it). Write it again "
               "without that value. " + STOP_IS_FINAL + " Tell the user this in one plain sentence.")

SUMMARIES = "completed_projects"   # the brain folder the project-summary skill writes into
NOTEPAD_DAYS = 2        # notepads are deleted at a later session start (SessionEnd may be cut off after 1.5 s)


def stop(event, settings, now):
    """After every Claude reply. Returns (2, reminder) when Claude must keep going, else (0, "")."""
    closing = handoff.stop_check(claude_folder(os.environ), event.get("session_id"), event.get("stop_hook_active"),
                                 now, swap_command(), save_command())   # a close started this session (M11, M13)
    projects, work_repos = settings_paths(settings)
    cwd = event.get("cwd") or os.getcwd()
    work = pn.work_project(work_repos, cwd)
    if work is None:
        if work_repos and pn.same_folder(Path(cwd).resolve(), Path(work_repos).resolve()):
            sync_all(projects, work_repos, now)       # whole work_repos open (old way): sync quietly, never ask
        return (2, closing) if closing else (0, "")
    if pn.card_file(work) is None:
        return (2, closing) if closing else (0, "")  # still being set up: SessionStart already said what to do
    said = [m for m in (closing, card_check(projects, work, now), milestone_check(work, event, now),
                        unwritten_check(work, event, now), summary_check(settings, work, event, now)) if m]
    if said and not event.get("stop_hook_active"):   # never block twice in a row (no loops)
        return 2, "\n\n".join(said)
    return 0, ""


def card_check(projects, work, now):
    """Keep the project's dashboard card in sync. Returns what Claude must do, or "" (nothing)."""
    try:
        card = notes.find_project(projects, work.name)
        archived = None if card else pn.newest_archived(projects, work.name)
        if archived and pn.last_event(archived / notes.NOTE_FILE) == pn.MOVED_TO_PROD:
            pn.create(projects, work, "", "", now)   # folder came back from prod: restore the card, no Claude needed
        elif archived:
            return ""                                # you archived it yourself: it stays archived
        elif card is None:
            python = quoted(Path(sys.executable))
            return CREATE_CARD.format(python=python, helper=quoted(HELPER), name=work.name,
                                      powershell=POWERSHELL if python.startswith('"') else "")
        elif pn.needs_sync(card, work):
            pn.sync(projects, work, now)
    except pn.SyncError as err:
        return f"Dashboard sync: {err}"
    return ""


def milestone_check(work, event, now):
    """After a tick this session: is the card file (see log_name) updated? Returns what is missing, or "".

    Asked once per milestone per session (the notepad remembers), so a later reply is never held up again.
    """
    file = notepad_file(work, event.get("session_id"))
    data = read_notepad(file) if file else None
    if data is None:
        return ""
    milestones = pn.folder_milestones(work)
    new = [m for m in new_ticks(milestones, data) if m not in data["log_asked"]]
    if not new:
        return ""
    try:
        log = pn.read_log_file(pn.card_file(work) or work / pn.TRACKING_LOG)
    except (pn.SyncError, OSError):
        return ""                                    # card_check already asks to fix the headings (or the UTF-8)
    today = now.strftime("%Y-%m-%d")
    todays = [entry[1] for entry in map(lambda line: pn.last_update(line, now), log["last"])
              if entry and entry[0] == today]
    after = [m for m, ticked in milestones.items() if not ticked]
    todo = []
    for m in new:
        if not any(re.search(rf"\b{m}\b.*\b(ticked|done)\b", text, re.I) for text in todays):
            todo.append(f"under ## Last update add `{today} — {m} ticked, <proof>, <review>`")
        if names(log["now"], m):
            todo.append(f"## Now working on still names {m}: put {after[0] if after else 'what comes next'} there "
                        "and the one after it under ## Next up")
    if todo and event.get("stop_hook_active"):       # stop() drops a reminder when Stop was already blocked once
        return ""                                    # ...so it is not marked as asked: the next reply asks
    data["log_asked"] += new                         # asked, or the log was already fine: checked once, never again
    write_notepad(file, data)
    return LOG_NOT_UPDATED.format(ids=", ".join(new), todo="; ".join(todo), log=log_name(work)) if todo else ""


def log_name(work):
    """The card file Claude writes, as the hook texts name it: "handoffs/HANDOFF.md", or "tracking_log.md" in an older
    folder that has only that. A finished handoff (COMPLETED_HANDOFFS/) is never written: the new one is."""
    file = pn.card_file(work)
    return pn.TRACKING_LOG if file is not None and file.name == pn.TRACKING_LOG else pn.HANDOFF


DRAFT_HOUR = 3600                                    # a summary draft older than this was left behind


def summary_check(settings, work, event, now):
    """A closed ticket without its page in <brain>/completed_projects: the reminder, or "".

    Old tickets closed before 0.2.6 too. Asked once per session (the notepad remembers), so a later reply in a
    closed ticket is never held up again; the next session asks again, until the page is there.
    Quiet while its draft changed in the last hour: the summary is being written (its checkers run). An older
    draft was left behind (Esc, a closed window), so it reminds again.
    """
    file = notepad_file(work, event.get("session_id"))
    data = read_notepad(file) if file else None
    page = f"{SUMMARIES}/{work.name}.md"
    if data is None or data["summary_asked"] or event.get("stop_hook_active"):
        return ""                                    # no notepad = no check, never a wrong block
    brain, _ = sb.brain_folder(settings)
    if (brain is None or not is_closed(pn.requirements_text(work)) or not (brain / sb.INDEX).is_file()
            or (brain / page).is_file()):
        return ""                                    # no brain: session start already said why, nowhere to save
    if draft_is_new(brain / ".drafts" / f"{work.name}.md", now):
        return ""                                    # being written now; not marked as asked, so it asks later
    data["summary_asked"] = True
    try:
        write_notepad(file, data)
    except OSError as err:                           # not remembered = it would block every reply: skip it
        print(f"work_repos hook: project summary reminder skipped, couldn't write {file.name} ({err}).",
              file=sys.stderr)
        return ""
    return SUMMARY_MISSING.format(page=page)


def draft_is_new(file, now):
    """True when the summary draft exists and changed less than DRAFT_HOUR before now."""
    try:
        return now.timestamp() - file.stat().st_mtime < DRAFT_HOUR
    except OSError:                                  # no draft (or unreadable): not being written
        return False


def names(text, milestone):
    """Does the text start with this milestone? "M3 — extend the M2 parser" names M3, not M2."""
    return bool(re.match(rf"[\s*-]*{milestone}\b", text, re.I))


def sync_all(projects, work_repos, now):
    """Sync every card whose work_repos folder changed since its last sync. Problems are skipped silently."""
    pn.sync_all(projects, work_repos, now)


def session_start(event, settings, now):
    """When a session starts. Returns (context for Claude, note for the user); "" = nothing to say."""
    projects, work_repos = settings_paths(settings)
    gone = pn.archive_gone(projects, work_repos, now)
    added = pn.import_missing(projects, work_repos, now)
    sync_all(projects, work_repos, now)               # Stop does not run on Esc or a killed session: catch up here
    said = []
    if gone:
        said.append(f"Dashboard: moved {', '.join(gone)} to the Completed tab (folder no longer in work_repos).")
    if added:
        start = "Added" if said else "Dashboard: added"
        said.append(f"{start} cards for {', '.join(added)} (folders in work_repos).")
    for_user = " ".join(said)
    if event.get("source") == "compact":
        forget_handed(event.get("session_id"), os.environ)

    cwd = event.get("cwd") or os.getcwd()
    me = me_context(settings)                        # before the ticket's parts and the index (M9)
    brain = brain_context(settings, work_repos)      # every folder (0.2.16), not only inside work_repos
    folder, _ = sb.brain_folder(settings)
    me_file, index_file = (quoted(folder / sb.ME), quoted(folder / sb.INDEX)) if folder else (None, None)
    work = pn.work_project(work_repos, cwd)
    repo = work or handoff.find_repo(cwd)
    if repo:
        place = (handoff.start_part(repo, flow_on(repo)), quoted(repo / handoff.FOLDER / handoff.NAME))
    elif folder is not None and folder.is_dir():     # outside a repo: the OPEN ITEMS topics (setup rethink M13)
        place = (handoff.topics_part(folder), quoted(folder / sb.OPEN_ITEMS))
    else:
        place = ("", None)
    parts = [(start_note(), None),                   # the start-up note: first, in every folder (setup rethink M15)
             place,
             (me, me_file)]
    if work is not None:
        start_notepad(work, event, now)
        parts += [(ignore_lines(work), None),        # first of the ticket's parts, so its commit comes before other work
                  (folder_context(work), None),      # a dashboard message arrives even when PENDING
                  (dashboard_messages(work, now, start=True, on_card=card_blocker(projects, work)),
                   quoted(inbox.inbox_folder(work)))]
    parts.append((brain, index_file))                # last: if the text is too long, the ticket's own steps survive
    return handoff.assemble(parts), for_user        # the door cuts the whole event's text at the same limit


# ---------- the second brain (second_brain.py) ----------

def brain_context(settings, work_repos=""):
    """Session start, in any folder: make the starter brain if it is missing, then its index and problems."""
    folder, why = sb.brain_folder(settings)
    if folder is None:
        return BRAIN_FAILED.format(why=why)
    try:
        made = sb.make_starter(folder)
        added = [] if made else sb.add_categories(folder)
        said = [BRAIN_INTRO.format(path=quoted(folder), index=sb.index_for_claude(folder).rstrip())]
        if made:
            said.append(BRAIN_MADE)
        if added:
            said.append(BRAIN_ADDED.format(names=", ".join(added)))
        git = sb.in_git_repo(folder)
        if git:
            said.append(BRAIN_GIT.format(why=git))
        problems = sb.check_index(folder)
        if problems:
            said.append(BRAIN_PROBLEMS.format(problems=problem_list(problems)))
        if work_repos and (Path(work_repos) / OLD_DOCS_FOLDER).is_dir():
            said.append(OLD_DOCS.format(old=OLD_DOCS_FOLDER, libraries=f"{folder.name}/libraries/"))
    except sb.BrainError as err:
        return BRAIN_FAILED.format(why=err)
    except OSError as err:              # never lose the ticket's own words for a brain problem
        return BRAIN_FAILED.format(why=f"Couldn't read {folder} ({err.strerror or err}): check you can open it.")
    return "\n\n".join(said)


def me_context(settings):
    """people/me.md for session start, first of all: its live lines whole when they fit ME_BUDGET, else one line.
    "" = no brain folder line, no page, or no live line in it: the output is as before M9."""
    folder, _ = sb.brain_folder(settings)
    if folder is None:
        return ""                                    # brain_context says why
    path = folder / sb.ME
    try:
        text = sb.live_text(path.read_bytes().decode("utf-8")).strip()
    except FileNotFoundError:
        return ""
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Second brain page %s not handed at session start: %s", path, err)
        return PAGE_UNREADABLE.format(link=sb.ME, why=getattr(err, "strerror", None) or err)
    if not text:
        return ""
    if len(text) > sb.ME_BUDGET:
        return PAGE_TOO_BIG.format(link=sb.ME, path=quoted(path))
    return ME_INTRO.format(link=sb.ME, text=text)


def problem_list(problems):
    """The index problems as "- " lines, at most BRAIN_PROBLEMS_SHOWN of them."""
    lines = [f"- {problem}" for problem in problems[:BRAIN_PROBLEMS_SHOWN]]
    if len(problems) > BRAIN_PROBLEMS_SHOWN:
        lines.append(f"- and {len(problems) - BRAIN_PROBLEMS_SHOWN} more: run the check again after these.")
    return "\n".join(lines)


def settings_brain(settings_path):
    """The brain folder for the hooks that read settings.ini only for it (prompt, after-edit). None = no brain parts:
    settings.ini missing or unreadable, or no good brain_folder= line (session start already said why)."""
    try:
        folder, why = sb.brain_folder(notes.load_settings(settings_path))
    except (SystemExit, OSError) as err:
        log.info("No second brain for this hook, settings.ini %s not read: %s", settings_path, err)
        return None
    if folder is None:
        log.info("No second brain for this hook: %s", why)
    return folder


def in_brain(brain, file_path, pure=PurePath):
    """The file's path inside the brain folder, or None when it is not in there. Capitals don't count.

    `pure` is the kind of path: the tests pass PureWindowsPath to try Windows paths on a Mac.
    """
    root, file = pure(brain), pure(file_path)
    deep = len(root.parts)
    if not root.is_absolute() or len(file.parts) < deep + 1:
        return None
    if [part.casefold() for part in file.parts[:deep]] != [part.casefold() for part in root.parts]:
        return None
    return pure(*file.parts[deep:])


def new_text(tool_input):
    """The text a Write, Edit, MultiEdit or NotebookEdit is about to put in the file."""
    parts = [tool_input.get(key) for key in ("content", "new_string", "new_source")]
    edits = tool_input.get("edits")
    if isinstance(edits, list):
        parts += [edit.get("new_string") for edit in edits if isinstance(edit, dict)]
    return "\n".join(part for part in parts if isinstance(part, str))


def brain_gate(brain, path, tool_input):
    """None = not a brain file (the ticket rules decide). "" = go ahead. Else the message that stops the write."""
    inside = in_brain(brain, path)
    if inside is None:
        return None
    kind = sb.find_secret(new_text(tool_input))
    if not kind:
        return ""
    return SECRET_STOP.format(file=inside.as_posix(), kind=kind, word=kind.split()[-1])


def brain_reminder(event, brain):
    """A paste-sized prompt, in any folder, when there is a brain: remind Claude to save a lasting fact now."""
    if brain is None or not sb.is_paste(event.get("prompt") or ""):
        return ""
    try:
        there = (brain / sb.INDEX).is_file()
    except OSError as err:              # a brain with no access: no reminder, the rest of the prompt hook goes on
        log.warning("Save reminder skipped, %s not read: %s", brain / sb.INDEX, err)
        return ""
    return SAVE_REMINDER if there else ""


# A page named in the prompt is handed once per session: the pages handed so far sit in a small mark file per session,
# <Claude folder>/state/brain-handed/<session id>.json (like the gates' session marks).
HANDED_FOLDER = ("state", "brain-handed")
HANDED_DAYS = 2                 # older mark files are removed when a new one is written
PAGES_INTRO = ("Second brain pages the user named in this prompt (each one is handed once per session, and again "
               "after a compact, so keep what you need from it):")
PAGE_TOO_BIG = "{link} in the second brain ({path}) is too big to hand here: read this page first."
PAGE_MISSING = ("Second brain: index.md lists {link}, but that file is not there. Tell the user in one line, and fix "
                "the index with the ticket-flow:second-brain skill.")
CODE_FACT_NOTE = ("Second brain: {link} has a fact read from the code on {stamp}, and {path} {what}. Read that "
                  "file, fix the fact with brain_save.py (add the new fact with --replaces and the old line), "
                  "then tell the user in one line what changed.")
CODE_FACT_WHAT = {"gone": "is gone", "changed": "changed after that"}
PAGE_UNREADABLE = ("Second brain: couldn't read {link} ({why}). Tell the user in one line: close it in other programs, "
                   "or save it as UTF-8.")


def claude_folder(env):
    """Claude Code's own folder: ~/.claude, unless CLAUDE_CONFIG_DIR says another one (as run_hook.claude_folder)."""
    other = (env.get("CLAUDE_CONFIG_DIR") or "").strip()
    return Path(other) if other else Path.home() / ".claude"


def handed_file(session_id, env):
    """This session's mark file, or None for a missing or odd session id (it could reach outside the folder)."""
    name = str(session_id or "")
    if not re.fullmatch(r"[\w-]+", name):
        return None
    return claude_folder(env).joinpath(*HANDED_FOLDER, f"{name}.json")


def read_handed(file):
    """The page links already handed in this session. A missing file = none; a broken one is logged and = none."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as err:
        log.warning("Second brain mark file %s not read, its pages may be handed again: %s", file, err)
        return []
    handed = data.get("handed") if isinstance(data, dict) else None
    return [link for link in handed if isinstance(link, str)] if isinstance(handed, list) else []


def write_handed(file, handed, now):
    """Save the handed links, after removing mark files older than HANDED_DAYS. A problem is logged, never raised."""
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        limit = now.timestamp() - HANDED_DAYS * 24 * 3600
        for old in file.parent.glob("*.json"):
            try:
                if old != file and old.stat().st_mtime < limit:
                    old.unlink()
            except OSError as err:
                log.warning("Old second brain mark file %s not removed: %s", old, err)
        file.write_text(json.dumps({"handed": handed}), encoding="utf-8")
    except OSError as err:
        log.warning("Second brain mark file %s not written, its pages may be handed again: %s", file, err)


def forget_handed(session_id, env):
    """After a compact Claude may have lost the pages: remove this session's mark so a named page is handed again."""
    file = handed_file(session_id, env)
    if file is None:
        return
    try:
        file.unlink()
    except FileNotFoundError:
        pass
    except OSError as err:
        log.warning("Second brain mark file %s not removed after a compact, named pages stay unhanded: %s", file, err)


def brain_pages(event, brain, now, env):
    """The text of each brain page the prompt names, once per session, at most INDEX_BUDGET characters in all.
    A page that does not fit = one line with its path. "" = nothing named, or nothing new."""
    if brain is None:
        return ""
    try:
        index = sb.read_index(brain)
    except sb.BrainError as err:
        log.info("No brain pages handed, index.md not read: %s", err)
        return ""
    pages = sb.named_pages(event.get("prompt") or "", index)
    if not pages:
        return ""
    file = handed_file(event.get("session_id"), env)
    if file is None:
        log.warning("Second brain pages not handed: the session id %r is missing or odd", event.get("session_id"))
        return ""
    handed = read_handed(file)
    seen = {link.casefold() for link in handed}
    root, left = brain.resolve(), sb.INDEX_BUDGET
    texts, too_big, lines = [], [], []
    for page in pages:
        link = page["link"]
        if link.casefold() in seen:
            continue
        path = (brain / link).resolve()
        if in_brain(root, path) is None:
            log.warning("Second brain page %s not handed: its link points outside the brain folder", link)
            continue
        try:
            text = path.read_bytes().decode("utf-8").rstrip()
        except FileNotFoundError:
            log.warning("Second brain page %s not handed: the file is not there", path)
            lines.append(PAGE_MISSING.format(link=link))
            continue
        except (OSError, UnicodeDecodeError) as err:
            log.warning("Second brain page %s not handed: %s", path, err)
            lines.append(PAGE_UNREADABLE.format(link=link, why=getattr(err, "strerror", None) or err))
            continue
        lines += [CODE_FACT_NOTE.format(link=link, path=source, what=CODE_FACT_WHAT[what], stamp=stamp)
                  for source, stamp, what in sb.stale_code_facts(text)]
        if len(text) <= left:
            texts.append(f"### {link}\n{text}")
            left -= len(text)
        else:
            too_big.append(PAGE_TOO_BIG.format(link=link, path=quoted(path)))
        handed.append(link)
        seen.add(link.casefold())
        sb.log_use(brain, "handed", link, now)
    if texts or too_big:
        write_handed(file, handed, now)
    said = [PAGES_INTRO, *texts] if texts else []
    return "\n\n".join(said + too_big + lines)


def brain_check(brain, path):
    """After an edit inside the brain folder: its index problems for Claude, or ""."""
    if brain is None or in_brain(brain, Path(path).resolve()) is None:
        return ""
    problems = sb.check_index(brain)
    return BRAIN_FIX.format(problems=problem_list(problems)) if problems else ""


def folder_context(work):
    """What to do in this ticket folder: the next step of a set-up ticket, or how to set the folder up.
    Whatever is said ends with the rule that the gate has no way round. Nothing to say stays nothing."""
    if pn.card_file(work) is not None:
        said = ticket_context(work)
    else:
        files = {f.name for f in work.iterdir() if not f.name.startswith(".")}
        if files <= {pn.TICKET}:                     # + New project before setup rethink M12b: only ticket.md
            said = NEW_FOLDER.format(name=work.name, ticket=READ_TICKET if files else "")
        elif files == {pn.REQUIREMENTS} and pn.only_pasted(work):        # + New project now
            said = NEW_FOLDER.format(name=work.name, ticket=READ_REQUIREMENTS)
        else:
            said = OLD_FOLDER.format(name=work.name)
    return f"{said} {NO_WAY_ROUND}" if said else ""


def ticket_context(work):
    """For a set-up ticket: the local git offer, then the next step (which skill), read from the ticket's files.
    PENDING = nothing: the ticket waits for someone, and the engineer comes back with the answer."""
    if paused(work):
        return ""
    said = []
    if not (work / ".git").exists():
        said.append(NO_GIT.format(name=work.name))
    said.append(next_step(work, ticket_state(work)))
    return " ".join(said)


def paused(work):
    """True when the card file says PENDING, or its headings are broken (the Stop hook asks to fix them first)."""
    try:
        log = pn.read_log_file(pn.card_file(work) or work / pn.TRACKING_LOG)
    except (pn.SyncError, OSError):
        return True
    return pn.status_from(log["now"])[0] == "pending"


# ---------- missing .gitignore lines (folder layout v2) ----------

# Decided 2026-12-05: a hook adds these, not a written rule (a rule kept growing edge cases in review).
# An older ticket's .gitignore is from before the folder layout, and drafts/ and meetings/ hold notes the gate
# lets Claude write, so without these lines they could be committed. The hook only writes the file; Claude
# commits it, and only on the main line (no hook runs git).
# Setup rethink M10: the handoff lines (handoff.IGNORES) too, in their own block. The skills no longer git add the
# handoff, and a handoff no Write made (the convert tool's) never met the after-Write hook that adds them.
LAYOUT_IGNORES = ("meetings/", "drafts/", "data/", "old/")
IGNORE_HEADING = "# Meeting notes, drafts for people, exports: kept on this laptop only"
MAIN_LINE = ("main", "master")

IGNORES_ADDED = "Added {lines} to .gitignore (the ticket folder layout). Tell the user in one line."
COMMIT_IGNORES = (' Then, before other work, commit only that file: git add .gitignore, then '
                  'git commit -m "Keep meetings, drafts and data out of git" -- .gitignore. Never push.')
NO_COMMIT_IGNORES = " This folder is on {branch}, not the main line: do not commit it, and tell the user so."
IGNORES_FAILED = ("Couldn't add {lines} to .gitignore ({why}). Tell the user in one line: close .gitignore in other "
                  "programs, or save it as UTF-8; the hook tries again next session.")


def ignore_lines(work):
    """Add the folder layout lines and the handoff lines an older .gitignore lacks, once, each set under its own
    heading. Returns what to tell Claude, or "".

    Only an open ticket that has a .gitignore: a missing one comes whole from clear-ticket or the local git offer.
    """
    file = work / ".gitignore"
    if not file.is_file() or is_closed(pn.requirements_text(work)):
        return ""
    wanted = (*LAYOUT_IGNORES, *handoff.IGNORES)
    try:
        text = file.read_bytes().decode("utf-8")
        have = {line.strip().strip("/") for line in text.splitlines()}
        blocks = [(IGNORE_HEADING, [line for line in LAYOUT_IGNORES if line.strip("/") not in have]),
                  (handoff.IGNORE_HEADING, handoff.lacking(text))]
        missing = [line for _, lines in blocks for line in lines]
        if not missing:
            return ""
        newline = "\r\n" if "\r\n" in text else "\n"
        gap = "" if not text or text.endswith("\n") else newline      # finish a last line that has no line break
        blank = newline if text else ""                               # one empty line before the first new block
        new = [newline.join([heading, *lines]) + newline for heading, lines in blocks if lines]
        append_text(file, gap + blank + newline.join(new))            # and one empty line between two blocks
    except OSError:
        return IGNORES_FAILED.format(lines=", ".join(wanted), why="it is open in another program or locked")
    except UnicodeDecodeError:
        return IGNORES_FAILED.format(lines=", ".join(wanted), why="it is not saved as UTF-8")
    said = IGNORES_ADDED.format(lines=", ".join(missing))
    if not (work / ".git").exists():
        return said
    branch = current_branch(work)
    if branch in MAIN_LINE:
        return said + COMMIT_IGNORES
    return said + NO_COMMIT_IGNORES.format(branch=f"branch {branch}" if branch else "no branch (a detached HEAD)")


def append_text(file, text):
    """Add text at the end of a file, as it is (newline="" keeps Windows line endings from doubling)."""
    with open(file, "a", encoding="utf-8", newline="") as out:
        out.write(text)


def current_branch(work):
    """The branch name from .git/HEAD ("ref: refs/heads/main"), or "" for a detached HEAD or an unreadable file."""
    try:
        head = (work / ".git" / "HEAD").read_text(encoding="utf-8").strip()
    except OSError:
        return ""
    prefix = "ref: refs/heads/"
    return head[len(prefix):] if head.startswith(prefix) else ""


# ---------- milestone guard: the notepad ----------

def notepad_file(work, session_id):
    """<ticket>/.claude/milestone-<session id>.json, or None if the session id is missing or odd."""
    session_id = str(session_id or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", session_id):
        return None
    return Path(work) / ".claude" / f"milestone-{session_id}.json"


def start_notepad(work, event, now):
    """Note which milestones are ticked now. compact/resume = the same session goes on: keep the old notepad."""
    file = notepad_file(work, event.get("session_id"))
    if file is None or not (work / pn.REQUIREMENTS).is_file():
        return                                       # requirements.md still to be written: nothing to guard yet
    for old in file.parent.glob("milestone-*.json") if file.parent.is_dir() else []:
        try:
            if now.timestamp() - old.stat().st_mtime > NOTEPAD_DAYS * 24 * 3600:
                old.unlink()
        except OSError:
            pass                                     # open in another window: next time
    if event.get("source") in ("compact", "resume") and file.is_file():
        return
    try:
        file.parent.mkdir(exist_ok=True)
        write_notepad(file, {"ticked": [m for m, done in pn.folder_milestones(work).items() if done], "told": [], "log_asked": []})
    except OSError:
        pass                                         # no notepad = no milestone checks this session, never a wrong block


def read_notepad(file):
    """{"ticked": [at the start], "told": [checklist given], "log_asked": [Stop asked], "summary_asked": True/False},
    or None (none / unreadable). A notepad from before 0.2.6 has no "summary_asked": False."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        lists = {key: list(data.get(key, [])) for key in ("ticked", "told", "log_asked")}
        return {**lists, "summary_asked": data.get("summary_asked") is True}
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def write_notepad(file, data):
    file.write_text(json.dumps(data), encoding="utf-8")


def new_ticks(milestones, data):
    """Milestones ticked since the session started (read_milestones dict, notepad data), in file order."""
    return [m for m, done in milestones.items() if done and m not in data["ticked"]]


def find_notepad(cwd, session_id):
    """This session's notepad in cwd or a folder above it (Claude may have cd'd into tests\\), or None."""
    here = Path(cwd or os.getcwd())
    for folder in [here, *here.parents]:
        file = notepad_file(folder, session_id)
        if file is None:
            return None
        if file.is_file():
            return file
    return None


def prompt(event, now=None, brain=None, env=None, work_repos=""):
    """Every prompt you send: the one-step reminder, "start a new session" after a tick, `done` (the early close), the
    second brain's save reminder and the pages the prompt names, new dashboard messages; a "quick fix" is saved for
    the ticket gate. env: for the Claude folder
    (None = os.environ). work_repos: settings.ini's work_repos_folder= ("" = none)."""
    said = [one_step(event), close_on_done(event, now or datetime.now(), work_repos, brain),
            close_answer(event, now or datetime.now()), reopen_handoff(event, brain, work_repos),
            brain_reminder(event, brain),
            brain_pages(event, brain, now or datetime.now(), os.environ if env is None else env)]
    note_quick_fix(event, env)                       # says nothing: only the ticket gate reads it
    work = find_inbox(event.get("cwd"))              # last: a message is marked seen only when nothing above failed
    if work:
        said.append(dashboard_messages(work, now or datetime.now(), start=False))
    return "\n\n".join(part for part in said if part)


REOPEN_WORD = re.compile(r"\s*reopen:", re.I)
REOPEN_HANDOFF = """The user typed "reopen:" in the ticket folder {name}. Follow "Reopening the ticket" in the \
ticket-flow:plan-milestones skill. Start from these 3 parts of the ticket, not the whole requirements.md: open the \
whole file only when they are not enough.

1. The Status line: {status}

2. The newest `## Reopened` part: {reopened}

3. The project's brain page{where}: {page}"""
NO_STATUS = "none (requirements.md has no Status line)."
NO_REOPENED = "no `## Reopened` part yet (this reopen writes it, step 3)."
NO_PAGE = "no brain page found for this project."
PART_CUT = " … (cut here: read the file for the rest)"
PART_CHARS = 1500       # each part is cut here: the prompt hook's whole text must stay under 10,000 characters


def reopen_handoff(event, brain, work_repos=""):
    """At a prompt that starts with `reopen:` in a ticket folder: the 3 things a reopen starts from, else "".

    The Status line, the newest `## Reopened` part (to the next ## heading) and the project's brain page,
    projects/<folder>.md first, else completed_projects/<folder>.md (agreed (c) 2026-12-12, SH L847-850). The
    ticket folder = the folder right under work_repos (settings.ini's work_repos_folder=) that cwd is in, with a
    requirements.md; anywhere else, or no work_repos known = "" (plan: "not a ticket folder = nothing"). Only the
    part above the pasted ticket is read.
    """
    if not REOPEN_WORD.match(event.get("prompt") or ""):
        return ""
    work = pn.work_project(work_repos, event.get("cwd") or os.getcwd())
    if work is None or not (work / pn.REQUIREMENTS).is_file():
        return ""
    ours = without_comments(pn.requirements_text(work)).partition(pn.TICKET_HEADING)[0]
    status = [line.strip() for line in ours.splitlines() if STATUS_LINE.match(line)]
    page, where = brain_page_of(work, brain)
    return REOPEN_HANDOFF.format(name=work.name, status=status[-1] if status else NO_STATUS,
                                 reopened=cut(newest_reopened(ours)) or NO_REOPENED,
                                 where=f" ({where})" if where else "", page=cut(page) or NO_PAGE)


def newest_reopened(text):
    """The newest `## Reopened` heading of this text and the lines under it, up to the next ## heading. "" = none."""
    found = [match for match in END_HEADING.finditer(text) if match.group(1).casefold() == "reopened"]
    if not found:
        return ""
    start = text.rfind("\n", 0, found[-1].start()) + 1
    end = re.search(r"^ {0,3}##[ \t]", text[found[-1].end():], re.M)
    return text[start:found[-1].end() + end.start() if end else len(text)].strip()


def brain_page_of(work, brain):
    """(the text, "projects/<name>.md") of the project's brain page, or ("", "") when there is none."""
    if brain is None:
        return "", ""
    for folder in ("projects", SUMMARIES):
        for name in dict.fromkeys((work.name.lower(), work.name)):
            file = Path(brain) / folder / f"{name}.md"
            if file.is_file():
                return file.read_text(encoding="utf-8", errors="replace").strip(), f"{folder}/{name}.md"
    return "", ""


def cut(text):
    """The text, cut at PART_CHARS with the "read the file for the rest" mark."""
    return text if len(text) <= PART_CHARS else text[:PART_CHARS].rstrip() + PART_CUT


def one_step(event):
    """The one-step reminder, plus "start a new session" after a tick in this session."""
    file = find_notepad(event.get("cwd"), event.get("session_id"))
    data = read_notepad(file) if file else None
    if data is None:
        return ONE_STEP
    os.utime(file)                                   # still in use: the 2-day clean-up must not delete it
    new = new_ticks(pn.folder_milestones(file.parent.parent), data)
    return f"{ONE_STEP} {FINISHED.format(ids=', '.join(new))}" if new else ONE_STEP


def after_edit(event, now, brain=None):
    """After Claude edits a file: in the second brain, its index check; if it just ticked a new box in the ticket's
    requirements.md, the checklist (once). Both, when a file is both (a brain set inside a ticket folder)."""
    path = (event.get("tool_input") or {}).get("file_path") or ""
    said = ""
    if path and brain is not None and in_brain(brain.resolve(), Path(path).resolve()) is not None:
        said = brain_check(brain.resolve(), path)
    ticked = tick_checklist(event, now, path)
    stamped = handoff_written(event, now, path)
    closing = close_on_tick(event, now, path)
    topic = topic_edited(event, now, path, brain)
    return "\n\n".join(part for part in (ticked, said, stamped, closing, topic) if part)


def handoff_written(event, now, path):
    """After a Write of handoffs/HANDOFF.md or HANDOFF-new.md: the real time stamp and the .gitignore lines.
    Only a Write: a tick is an Edit, and the stamp stays as the Write left it (setup rethink M10)."""
    if event.get("tool_name") != "Write" or not path or not handoff.is_handoff_file(path):
        return ""
    return handoff.after_write(Path(path), now)


def tick_checklist(event, now, path):
    """The end-of-milestone checklist when this edit just ticked a new box in a ticket's requirements.md, else ""."""
    if Path(path).name.casefold() != pn.REQUIREMENTS:
        return ""
    work = Path(path).parent
    file = notepad_file(work, event.get("session_id"))
    data = read_notepad(file) if file else None
    if data is None:
        return ""
    new = [m for m in new_ticks(pn.folder_milestones(work), data) if m not in data["told"]]
    if not new:
        return ""
    data["told"] += new
    write_notepad(file, data)
    log = log_name(work)
    in_git = f"{log}, " if log == pn.TRACKING_LOG else ""    # the handoff stays on the laptop (.gitignore, M10)
    milestones = pn.folder_milestones(work)
    last = LAST_THEN_STOP if milestones and all(milestones.values()) else NEXT_THEN_STOP
    return TICKED.format(ids=", ".join(new), today=now.strftime("%Y-%m-%d"), log=log, in_git=in_git, last=last)


# ---------- start and close in a repo (setup rethink M11) ----------

# The flow's texts and checks are in handoff.py. These run them where the flow is on: the repo's .claude/gates.json
# does not say "new_guards": "off" (gate_core.new_guards_on, the switch every new guard asks; on by default from 31).
STARTUP_NOTE = "startup-note.md"      # the start-up note's one copy, in the plugin's top folder (setup rethink M15)
PLUGIN_SCRIPTS = Path(__file__).resolve().with_name("ticket-flow") / "scripts"
SWAP_SCRIPT = PLUGIN_SCRIPTS / "swap_handoff.py"


def plugin_gates():
    """The plugin's gate_core and gate_proof: the running plugin's (the door puts its gates folder on the path), else
    ticket-flow/scripts/gates next to this file. Neither = (None, None), and the flow is off."""
    folder = str(PLUGIN_SCRIPTS / "gates")
    try:
        import gate_core
        import gate_proof
    except ImportError:
        if folder not in sys.path:
            sys.path.append(folder)
        try:
            import gate_core
            import gate_proof
        except ImportError as err:
            log.info("The new handoff flow is off: the plugin's checks were not found (%s)", err)
            return None, None
    return gate_core, gate_proof


def start_note():
    """The start-up note (the 9 agreed rules), from the plugin that runs this hook: the door's copy, which may be a
    cache copy (gates_folder). Missing or unreadable = "" and one log line: the session still starts."""
    file = gates_folder().parent.parent / STARTUP_NOTE
    try:
        return file.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Start-up note %s not handed at session start: %s", file, err)
        return ""


def flow_on(folder):
    """Is the new flow on for this folder? The same answer the guards and the status line get: no gates.json in it
    or above = on (every work ticket: ticket_start.py makes none); a broken one = off."""
    gate_core, _ = plugin_gates()
    if gate_core is None:
        return False
    return gate_core.new_guards_on(gate_core.find_project(folder) or folder)


def swap_command():
    """How Claude runs swap_handoff.py: this Python, the script's full path (PowerShell needs & in front)."""
    python = quoted(Path(sys.executable))
    amp = "& " if python.startswith('"') else ""
    return f"`{amp}{python} {quoted(SWAP_SCRIPT)}`"


def settings_work_repos(settings_path):
    """settings.ini's work_repos_folder=, or "" when it can't be read (the prompt hook then knows only git repos)."""
    try:
        return notes.load_settings(settings_path).get("work_repos_folder", "").strip()
    except (SystemExit, OSError) as err:
        log.info("No work_repos folder for this hook, settings.ini %s not read: %s", settings_path, err)
        return ""


def close_on_tick(event, now, path):
    """After an edit that ticked the last box of handoffs/HANDOFF.md: the close, once per session (flow on only)."""
    if not path or not handoff.is_handoff_file(path) or PurePath(path.replace("\\", "/")).name != handoff.NAME:
        return ""
    repo = Path(path).parent.parent
    if not flow_on(repo):
        return ""
    try:
        text = handoff.read_text(Path(path))
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Handoff %s not read after an edit, no close check: %s", path, err)
        return ""
    open_, ticked = handoff.boxes(text)
    if open_ or not ticked:
        return ""
    if not handoff.begin_close(claude_folder(os.environ), event.get("session_id"), repo, handoff.LAST_TICK, now):
        return ""
    return handoff.close_text(handoff.LAST_TICK, handoff.name_of(text), swap_command(), now.strftime("%Y-%m-%d"))


def close_on_done(event, now, work_repos="", brain=None):
    """The whole message is `done`, in a repo with the flow on: the close, once per session.
    Every box ticked: the last tick's close (the handoff moves). Else the early close (it stays).
    Outside a repo, with a brain: the OPEN ITEMS close (close_outside)."""
    _, gate_proof = plugin_gates()
    if gate_proof is None or not handoff.is_done(gate_proof.typed_text(event.get("prompt") or "")):
        return ""
    cwd = event.get("cwd") or os.getcwd()
    repo = (pn.work_project(work_repos, cwd) if work_repos else None) or handoff.find_repo(cwd)
    if repo is None:
        return close_outside(event, now, brain)
    if not flow_on(repo):
        return ""
    try:
        text = handoff.read_text(repo / handoff.FOLDER / handoff.NAME)
    except FileNotFoundError:
        text = None
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Handoff in %s not read at done, the early close is handed: %s", repo, err)
        text = ""
    open_, ticked = handoff.boxes(text or "")
    kind = handoff.LAST_TICK if text and ticked and not open_ else handoff.EARLY
    if not handoff.begin_close(claude_folder(os.environ), event.get("session_id"), repo, kind, now):
        return ""
    return handoff.close_text(kind, handoff.name_of(text or ""), swap_command(), now.strftime("%Y-%m-%d"),
                              has_handoff=text is not None)


# ---------- outside a repo: OPEN ITEMS in the second brain (setup rethink M13) ----------

# The texts and checks are in handoff.py; the topics' list and the yes asks live in the brain and the Claude folder.
# On outside a repo wherever the brain folder exists (group 3 plan, decision 2): no switch, the work laptop gets it at 33.
BRAIN_SAVE = PLUGIN_SCRIPTS / "brain_save.py"
OPEN_ITEMS_STOP = ("Not written: {file}. Only brain_save.py open-item add / close changes it, after the user's yes "
                   "(the hooks say when). " + STOP_IS_FINAL + " Tell the user this in one plain sentence.")
TOPIC_SHAPE_STOP = ("Not written: {file}. A topic's handoff has the handoff skill's shape: {problems} Write it again in "
                    "that shape.")


def plugin_his_yes():
    """The plugin's his_yes.py (the door has the scripts folder on the path; else ticket-flow/scripts here), or None."""
    try:
        import his_yes
    except ImportError:
        if str(PLUGIN_SCRIPTS) not in sys.path:
            sys.path.append(str(PLUGIN_SCRIPTS))
        try:
            import his_yes
        except ImportError as err:
            log.info("No yes ask outside a repo: the plugin's his_yes.py was not found (%s)", err)
            return None
    return his_yes


def save_command():
    """How Claude runs brain_save.py: this Python, the script's full path (PowerShell needs & in front)."""
    python = quoted(Path(sys.executable))
    amp = "& " if python.startswith('"') else ""
    return f"`{amp}{python} {quoted(BRAIN_SAVE)}`"


def ask_yes(what, session_id):
    """Record that a yes is now waited for (his_yes, outside a repo, this session only)."""
    his_yes = plugin_his_yes()
    if his_yes is None:
        return
    try:
        his_yes.ask(None, what, session_id)
    except OSError as err:
        log.warning("The yes ask %r was not recorded, brain_save.py will refuse until it is: %s", what, err)


def close_outside(event, now, brain):
    """`done` outside a repo, with a brain: the topic this session edited closes (its last tick, or early), else a new
    talk asks ADD_QUESTION. Once per session."""
    if brain is None or not Path(brain).is_dir():
        return ""
    claude, session = claude_folder(os.environ), event.get("session_id")
    today = now.strftime("%Y-%m-%d")
    topic = handoff.read_topic(claude, session)
    title = handoff.topic_title(brain, topic) if topic and topic.is_file() else None
    if title:
        try:
            open_, ticked = handoff.boxes(handoff.read_text(topic))
        except (OSError, UnicodeDecodeError) as err:
            log.warning("Topic handoff %s not read at done, the early close is handed: %s", topic, err)
            open_, ticked = ["?"], []
        kind = handoff.TOPIC_TICK if ticked and not open_ else handoff.TOPIC_DONE
        if not handoff.begin_outside(claude, session, kind, brain, now, topic, title):
            return ""
        if kind == handoff.TOPIC_TICK:
            ask_yes(handoff.close_ask(title), session)
        return handoff.outside_close_text(kind, save_command(), today, title, topic)
    if not handoff.begin_outside(claude, session, handoff.NEW_TALK, brain, now):
        return ""
    ask_yes(handoff.ADD_ASK, session)
    return handoff.outside_close_text(handoff.NEW_TALK, save_command(), today)


def close_answer(event, now):
    """His yes or no to the close's question outside a repo. A no to adding the talk also forgets the yes ask."""
    _, gate_proof = plugin_gates()
    his_yes = plugin_his_yes()
    if gate_proof is None or his_yes is None:
        return ""
    typed = gate_proof.typed_text(event.get("prompt") or "").strip()
    said_yes, said_no = bool(his_yes.YES.match(typed)), bool(handoff.NO_WORD.match(typed))
    if not (said_yes or said_no):
        return ""
    kind = handoff.answered(claude_folder(os.environ), event.get("session_id"), said_yes, now)
    if kind == handoff.NEW_TALK and said_no:
        his_yes.drop(None, handoff.ADD_ASK)
    return ""


def topic_edited(event, now, path, brain):
    """After a Write or Edit of a topic's handoff in the brain: a Write gets the time stamp; the edit marks this
    session's topic; its last tick starts the close (once per session) and asks "Is <topic> finished?"."""
    if brain is None or not handoff.is_topic_file(Path(brain).resolve(), Path(path).resolve()):
        return ""
    file, claude, session = Path(path), claude_folder(os.environ), event.get("session_id")
    said = handoff.after_write(file, now, ignores=False) if event.get("tool_name") == "Write" else ""
    handoff.note_topic(claude, session, file)
    try:
        open_, ticked = handoff.boxes(handoff.read_text(file))
    except (OSError, UnicodeDecodeError) as err:
        log.warning("Topic handoff %s not read after an edit, no close check: %s", file, err)
        return said
    title = handoff.topic_title(brain, file)
    if open_ or not ticked or not title:
        return said
    if not handoff.begin_outside(claude, session, handoff.TOPIC_TICK, brain, now, file, title):
        return said
    ask_yes(handoff.close_ask(title), session)
    closing = handoff.outside_close_text(handoff.TOPIC_TICK, save_command(), now.strftime("%Y-%m-%d"), title, file)
    return "\n\n".join(part for part in (said, closing) if part)


def outside_gate(brain, inside, path, event):
    """Before a write in the brain: OPEN_ITEMS.md only through brain_save.py; a topic's handoff only in the agreed
    shape. "" = go ahead."""
    if inside.as_posix().casefold() == sb.OPEN_ITEMS.casefold():
        return OPEN_ITEMS_STOP.format(file=sb.OPEN_ITEMS)
    if not handoff.is_topic_file(brain, path):
        return ""
    text = handoff.text_after(path, event.get("tool_name"), event.get("tool_input") or {})
    if text is None:                                 # an Edit whose old text isn't there fails on its own
        return ""
    problems = handoff.problems(text)
    return TOPIC_SHAPE_STOP.format(file=inside.as_posix(), problems=" ".join(problems)) if problems else ""


# ---------- messages from the dashboard: Note, Blocker, Unblock ----------

def find_inbox(cwd):
    """The ticket folder whose dashboard messages these are: cwd or a folder above it, or None (no inbox).

    The prompt hook has no settings.ini: like find_notepad, it walks up (Claude may have cd'd into tests\\).
    """
    here = Path(cwd or os.getcwd())
    for folder in [here, *here.parents]:
        if inbox.inbox_folder(folder).is_dir():
            return folder
    return None


def card_blocker(projects, work):
    """The user's blocker as the project's dashboard card has it ("" = off). None = there is no card to read.

    The card (my_blocker in note.md) is what the user sees and can change, so it decides if the blocker is on.
    """
    try:
        card = notes.find_project(projects, Path(work).name) if projects else None
        if card is None:
            return None
        fields, _ = notes.parse_note((card / notes.NOTE_FILE).read_text(encoding="utf-8-sig"))
        return fields.get(notes.MY_BLOCKER, "").strip()
    except (OSError, ValueError):                    # locked, or not UTF-8: the message files say it then
        return None


def dashboard_messages(work, now, start, on_card=None):
    """The user's dashboard messages as text for Claude ("" = nothing to say). What is handed over is marked seen.

    Every time: the messages no hook handed over yet, at most AT_ONCE (the rest comes with a later prompt).
    At a session start (start=True) also the ones Claude got but did not write down (their words are not in the
    card file), and the user's blocker while it is on. There the hand-over keeps to MESSAGES_CHARS: the newest
    messages that don't fit wait (not marked seen), and its last line says how many and where they are.
    on_card = card_blocker() at a session start: the card decides if the blocker is on. None (the prompt hook
    has no settings.ini, or there is no card) = the newest Blocker message with no Unblock after it decides.
    A problem with a message file never fails the hook: it is skipped, and the message comes next time.
    """
    try:
        messages = inbox.read_all(work)
        again = inbox.not_written(messages, inbox.log_text(pn.card_file(work))) if start else []
        waiting = [m for m in messages if not m["seen"] or m in again]       # oldest first, as they were sent
        handed = waiting[:AT_ONCE]
        blocker = None if on_card == "" else inbox.active_blocker(messages)  # off on the card = off
        said = []
        if handed:
            text = hand_over(work, handed, again, blocker, now, len(waiting) - len(handed), start)
            while start and len(handed) > 1 and len(text) > MESSAGES_CHARS:  # one message alone always fits
                handed = handed[:-1]
                text = hand_over(work, handed, again, blocker, now, len(waiting) - len(handed), start)
            said.append(text)
            inbox.mark_seen(work, [m["id"] for m in handed], now)            # only these: the rest comes again
        still_on = on_card if on_card is not None else (blocker["text"] if blocker else "")
        if start and still_on and blocker not in handed:
            sent = f" (sent {blocker['sent'][:16]})" if blocker and blocker["sent"] else ""
            said.append(STANDING.format(sent=sent, text=one_line(still_on), today=now.strftime("%Y-%m-%d"),
                                        log=log_name(work)))
        return "\n\n".join(said)
    except Exception as err:
        skipped(err)
        return ""


def hand_over(work, handed, again, blocker, now, more=0, start=False):
    """The text that hands these messages to Claude: the list, how to log them, then what each kind asks for.

    more = how many messages still wait for a later hand-over; at a session start (start) its line names the inbox."""
    kinds = {m["kind"] for m in handed}
    has_log = pn.card_file(work) is not None
    how = [(WRITE_NOW if has_log else WRITE_LATER).format(lines=log_lines(handed, now), log=log_name(work))]
    if "note" in kinds:
        how.append(HOW["closed" if ticket_state(work) == "closed" else "note"])
    if blocker in handed:                            # a blocker that was lifted since is logged, not asked about
        how.append(HOW["blocker"].format(today=now.strftime("%Y-%m-%d")))
    if "unblock" in kinds:
        how.append(HOW["unblock"])
    listed = [listed_message(m, TOLD_BEFORE.format(log=log_name(work)) if m in again else "",
                             NOT_ON if m["kind"] == "blocker" and m != blocker else "") for m in handed]
    if more:
        folder = inbox.INBOX_DIR.as_posix() + "/"
        listed.append(MORE_AT_START.format(n=more, folder=folder) if start else MORE.format(n=more))
    return "\n".join([FROM_DASHBOARD, *listed, " ".join(how)])


def unwritten_check(work, event, now):
    """After a reply: dashboard messages Claude got but did not write into the card file. A reminder, or "".

    Asked once per hand-over (the message file remembers), so a later reply is never held up again.
    """
    if event.get("stop_hook_active"):                # stop() drops a reminder when Stop was already blocked once
        return ""                                    # ...so it is not marked as reminded: the next reply asks
    try:
        unwritten = [m for m in inbox.not_written(inbox.read_all(work), inbox.log_text(pn.card_file(work)))
                     if not m["reminded"]]
        waiting = unwritten[:AT_ONCE]                # the rest is asked after a later reply
        if not waiting:
            return ""
        inbox.mark_reminded(work, [m["id"] for m in waiting])
        more = len(unwritten) - len(waiting)
        return NOT_LOGGED.format(log=log_name(work), messages="\n".join(listed_message(m) for m in waiting),
                                 more=MORE.format(n=more) + "\n" if more else "", lines=log_lines(waiting, now))
    except Exception as err:
        skipped(err)
        return ""


def listed_message(message, *marks):
    """One message on one line, e.g.: - Note, sent 2026-11-18 09:30: "the user's words"."""
    sent = f", sent {message['sent'][:16]}" if message["sent"] else ""
    text = one_line(message["text"])
    return f"- {KIND[message['kind']]}{sent}" + (f': "{text}"' if text else "") + "".join(marks)


def one_line(text):
    """The user's words on one line, cut when very long."""
    text = " ".join(text.split())
    return text if len(text) <= TEXT_CHARS else text[:TEXT_CHARS].rstrip() + CUT


def log_lines(messages, now):
    """The log line to write for each kind in these messages, e.g. `2026-11-18 — Dashboard note: <text>`."""
    today = now.strftime("%Y-%m-%d")
    kinds = [kind for kind in KIND if any(m["kind"] == kind for m in messages)]
    return ", ".join(f"`{LOG_ENTRY[kind].format(today=today)}`" for kind in kinds)


def skipped(err):
    """A problem with the dashboard messages: one line on stderr (as the milestone hooks do), and the hook goes on."""
    print(f"work_repos hook: dashboard messages skipped ({err}). Claude can carry on.", file=sys.stderr)


# ---------- the gate: no code before the creator's yes and an approved plan ----------

def gate(event, settings):
    """Before Claude writes a file (PreToolUse). Returns "" (go ahead) or the message that stops the write.

    Only files inside a ticket folder under work_repos are judged, by the FILE's own path (not by where Claude is).
    Notes can always be written. The rest depends on where the ticket stands (ticket_state) and on the notepad.
    A file written by a shell command is not seen here: the stop message forbids it (STOP_IS_FINAL), and the
    review's git diff is the backstop.
    """
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return ""
    path = tool_input.get("file_path") or tool_input.get("notebook_path") or ""
    if not path:
        return ""
    folder, _ = sb.brain_folder(settings)
    if folder is not None:                           # the brain first: it needs no work_repos (0.2.16)
        brain = brain_gate(folder.resolve(), Path(path).resolve(), tool_input)
        if brain:                                    # a secret: stopped. "" = clean, the ticket rules still judge it
            return brain
        if brain is not None:                        # OPEN_ITEMS.md and the topics' handoffs (setup rethink M13)
            outside = outside_gate(folder.resolve(), in_brain(folder.resolve(), Path(path).resolve()),
                                   Path(path).resolve(), event)
            if outside:
                return outside
    work_repos = settings.get("work_repos_folder", "").strip()
    if not work_repos:
        return ""
    work_repos = Path(work_repos).resolve()
    found = ticket_file(work_repos, Path(path).resolve())
    if found is None or (is_note(found[1]) and found[1].as_posix().casefold() != pn.REQUIREMENTS):
        return ""
    name, inside = found
    work = work_repos / name
    if inside.as_posix().casefold() == pn.REQUIREMENTS:
        return requirements_guard(work, event) or plan_guards(work, event)   # a note: only the new guards judge it
    state = ticket_state(work)
    is_plan = inside.name.casefold() == PLAN
    if state in ("new", "old", "waiting"):
        why, can = next_step(work, state), NOTES_ONLY
    elif state == "closed":
        why, can = next_step(work, state), CLOSED_NOTES
    elif state == "plan":
        if is_plan:
            return tbd_guard(work, inside, event)
        why, can = next_step(work, state), PLAN_ONLY
    elif ticked := ticked_now(work, event.get("session_id")):
        why, can = LOCKED.format(ids=", ".join(ticked)), LOCKED_CAN      # the plan too: the next milestone waits
    elif state in ("done", "reopened"):
        if is_plan:
            return tbd_guard(work, inside, event)            # a missing milestone is added to the plan first
        why, can = next_step(work, state), MILESTONE_FIRST
    else:                                            # approved plan, open milestone: everything can be written
        return tbd_guard(work, inside, event) if is_plan else ""
    if quick_fix_opens(work, event):
        return ""
    return NOT_WRITTEN.format(file=inside.as_posix(), why=why, can=can)


QUICK_FIX_LINE = "the ticket gate is open for this session (your quick fix)"


QUICK_FIX_FOLDER = ("state", "ticket-quick-fix")


def quick_fix_file(session_id, env):
    """This session's typed "quick fix", in Claude's own folder: found by session alone, so it needs no gates.json
    and no folder to agree (fix round 1, ruling d1). None for a missing or odd session id."""
    name = str(session_id or "")
    if not re.fullmatch(r"[\w-]+", name):
        return None
    return claude_folder(env).joinpath(*QUICK_FIX_FOLDER, f"{name}.json")


def note_quick_fix(event, env=None):
    """At a prompt that is only "quick fix": save it for the ticket gate, checked later against the transcript (it
    has no row for this message yet). A file that can't be written is logged; the gate then stays shut."""
    try:
        word = gates_module("gate_proof").ok_word(event.get("prompt") or "")
    except ImportError as err:
        log.warning("Quick fix not saved: the gates half can't be loaded: %s", err)
        return
    file = quick_fix_file(event.get("session_id"), os.environ if env is None else env)
    if word != "quick-fix" or file is None:
        return
    try:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"prompt_id": event.get("prompt_id"),
                                    "transcript": event.get("transcript_path")}), encoding="utf-8")
    except OSError as err:
        log.warning("Quick fix not saved to %s, the ticket gate stays shut: %s", file, err)


def typed_by_person(saved):
    """Does the transcript mark the saved message as typed by a person? No row yet, or no mark = no."""
    proof = gates_module("gate_proof")
    prompt_id, transcript = saved.get("prompt_id"), saved.get("transcript")
    if prompt_id is None or not transcript:
        return False
    return any(proof.is_human(row) for row in proof.transcript_rows(transcript) if row.get("promptId") == prompt_id)


def quick_fix_opens(work, event, env=None):
    """His "quick fix", typed in this session, opens the ticket gate for the rest of it (setup rethink M15, REV 10),
    as it opens the milestone checks (gate_milestones.quick_fix_open). One gates.log line per session says so:
    the ticket folder's project log, or with no .claude/gates.json at or above it the no-project gates.log in
    Claude's state folder, naming the folder (ruling d1).

    Skips (the gate stays shut): the word not typed in this session (each session has its own file), not marked
    as typed by a person, a file that can't be read or written (a locked file never opens the gate), the gates
    half missing. The shape guards on requirements.md and the TBD guard on PLAN.md are not the gate: they judge
    before this, quick fix or not.
    """
    session_id = event.get("session_id")
    file = quick_fix_file(session_id, os.environ if env is None else env)
    if file is None or not file.is_file():
        return False
    try:
        saved = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(saved, dict) or not typed_by_person(saved):
            return False
        core = gates_module("gate_core")
        root = core.find_project(work)
        if root is None:
            core.finding(core.stand_in(), session_id, "NOTED", "quick-fix",
                         f"{QUICK_FIX_LINE} in {Path(work).resolve().as_posix()}")
        else:
            core.finding(root, session_id, "NOTED", "quick-fix", QUICK_FIX_LINE)   # a repeat adds no line
    except ImportError as err:
        log.warning("Quick fix not checked for %s: the gates half can't be loaded: %s", work, err)
        return False
    except (OSError, ValueError, TypeError) as err:
        log.warning("Quick fix not counted for %s, the ticket gate stays shut: %s", work, err)
        return False
    return True


PLAN = "plan.md"            # not a note: it waits for the creator's yes
# The Status line as the clear-ticket skill writes it: "**Status:** WAITING FOR CREATOR ..." or
# "**Status:** CONFIRMED BY CREATOR ...", anywhere in requirements.md. Only these two count: an old
# ticket's own "- Status: only open alarms" is a requirement, not our Status line.
# The "## Closed" and "## Reopened" headings the skills write (build-milestone, plan-milestones). Up to 3 spaces in front and a date
# after them still count (Claude may copy the skill's indent); "## Closed questions" is another heading.
# The newest one (lowest in the file) decides: a ticket can be closed, reopened and closed again.
END_HEADING = re.compile(r"^ {0,3}##[ \t]+(closed|reopened)(?![ \t]*[a-z])", re.I | re.M)
STATUS_LINE = re.compile(r"^[ \t>*-]*status\**[ \t]*:\**[ \t]*(waiting for|confirmed by)[ \t]+creator\b", re.I | re.M)


def ticket_file(work_repos, file_path, pure=PurePath):
    """(ticket folder name, the file's path inside it) for a file inside a ticket folder under work_repos, else None.

    Capitals don't count (Windows and Mac disks). _templates and hidden folders are not tickets.
    `pure` is the kind of path: the tests pass PureWindowsPath to try Windows paths on a Mac.
    """
    root, file = pure(work_repos), pure(file_path)
    deep = len(root.parts)
    if not root.is_absolute() or len(file.parts) < deep + 2:         # needs <work_repos>/<ticket>/<file>
        return None
    if [part.casefold() for part in file.parts[:deep]] != [part.casefold() for part in root.parts]:
        return None
    name = file.parts[deep]
    if name.startswith(("_", ".")):
        return None
    return name, pure(*file.parts[deep + 1:])


def is_note(inside):
    """What Claude can always write in a ticket folder: any .md file except PLAN.md, .gitignore, a chart, a query.

    A chart = an .html file directly in docs/diagrams/, where the flowchart skill saves it (decided 2026-12-05:
    a chart is a note in picture form). A query = a .sql file directly in queries/: a look-up the engineer runs
    by hand in the database (decided 2026-12-05, folder layout v2). SQL the script itself runs goes in script/
    and stays gated. Only those exact places count, so the gap in the gate stays small.
    """
    name = inside.name.casefold()
    if name == ".gitignore" or (name.endswith(".md") and name != PLAN):
        return True
    folders = [part.casefold() for part in inside.parts[:-1]]
    return (folders == list(CHARTS) and name.endswith(".html")) or (folders == [QUERIES] and name.endswith(".sql"))


CHARTS = ("docs", "diagrams")     # the chart folder inside a ticket folder (flowchart skill)
QUERIES = "queries"               # the look-up query folder inside a ticket folder


def ticket_state(work):
    """Where a ticket stands, read from its requirements.md (see state_of_text for the answers).

    With the new guards on in this folder, a CONFIRMED line without the creator's yes under it reads as waiting.
    """
    return state_of_text(pn.requirements_text(work), need_proof=guards_on(work))


def without_comments(text):
    """The text without its <!-- ... --> comments (a commented-out line does not count)."""
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def is_closed(text):
    """True when the newest ## Closed / ## Reopened heading of requirements.md (outside comments) is ## Closed.

    The one answer for the gate and for the dashboard's ✓ Complete. It counts at every stage: a dropped ticket
    can be closed before the creator's yes, and an old ticket (no Status line) too.
    """
    return newest_end(without_comments(text)) == "closed"


def newest_end(text):
    """"closed" or "reopened": the newest of those two headings in this text (comments already taken out), or ""."""
    headings = END_HEADING.findall(text)
    return headings[-1].casefold() if headings else ""


def fix_milestone_missing(text):
    """True when the ticket was reopened and no milestone line sits under its newest ## Reopened heading yet.

    The fix milestone goes under that heading (plan-milestones, "Reopening the ticket"): a milestone above it
    is an old one. Comments already taken out.
    """
    if newest_end(text) != "reopened":
        return False
    last = list(END_HEADING.finditer(text))[-1]
    return not pn.read_milestones(text[last.end():])


def state_of_text(text, need_proof=False):
    """Where a ticket stands, from the text of its requirements.md:

    "new"      no requirements.md, or nothing in it
    "old"      it has text but no Status line (a ticket from before ticket-flow)
    "waiting"  the Status line says WAITING FOR CREATOR
    "plan"     the creator said yes; no approved plan yet (no milestone lines, or no "Plan approved by" line)
    "build"    approved plan with an open milestone
    "done"     approved plan, every milestone ticked
    "reopened" like "done", but reopened and its fix milestone is not added yet (under the ## Reopened heading)
    "closed"   its newest ## Closed / ## Reopened heading is ## Closed (this wins at every stage)
    The pasted ticket (the part under project_note.TICKET_HEADING, to the end) is never read: it is the creator's
    text. Only a "# title" line above it = "new" (+ New project made it, Claude wrote nothing yet).
    need_proof: a CONFIRMED line counts only with the creator's yes under it (has_proof), else "waiting".
    """
    text, pasted, _ = without_comments(text).partition(pn.TICKET_HEADING)
    if not text.strip():
        return "new"
    if pasted and all(line.startswith("# ") for line in text.splitlines() if line.strip()):
        return "new"
    if is_closed(text):
        return "closed"
    said = {word.upper() for word in STATUS_LINE.findall(text)}
    if not said:
        return "old"
    if "CONFIRMED BY" not in said:                   # a waiting line left in next to the yes: the yes wins
        return "waiting"
    if need_proof and not has_proof(text):
        return "waiting"
    milestones = pn.read_milestones(text)
    if not milestones or not re.search(r"^[ \t>*-]*plan approved by\b", text, re.I | re.M):
        return "plan"
    if not all(milestones.values()):
        return "build"
    return "reopened" if fix_milestone_missing(text) else "done"


# ---------- the new guards on requirements.md (setup rethink M27, agreed rows 2 and 3) ----------

GATES = Path(__file__).resolve().parent / "ticket-flow" / "scripts" / "gates"     # this repo's copy of the gates half
EXACT_STATUS = re.compile(r"^\*\*Status:\*\* (WAITING FOR CREATOR \(since \d{4}-\d\d-\d\d\)"
                          r"|CONFIRMED BY CREATOR \(\d{4}-\d\d-\d\d\))[ \t]*$")
FIRST_HEADINGS = ("## What the ticket says", "## What exists today", "## What we know", "## Answers so far")
YES_HEADING = "## The creator's yes"
CONFIRMED_HEADINGS = ("## The real issue", "## The fence", "## The contract for version 1", YES_HEADING)
HEADING = re.compile(r"^ {0,3}(##[ \t]+\S.*?)[ \t]*$", re.M)
QUOTE = re.compile(r"^>[ \t]*\S", re.M)
WHO_WHERE_WHEN = re.compile(r"^\([^()]+,[^()]+,[^()]+\)$", re.M)
SHAPES = ("`**Status:** WAITING FOR CREATOR (since YYYY-MM-DD)` or `**Status:** CONFIRMED BY CREATOR (YYYY-MM-DD)`")
GUARD_STOP = ("Not written: requirements.md. A hook (the requirements guard) checks its shape: {problems} "
              "Fix that in what you write, then write it again. Tell the user in one plain sentence if you can't.")
PROOFS = ("`Pasted:`, a `>` line with their exact words and a `(<name>, <where>, <date>)` line; or "
          "`Told by <engineer>: <what the creator said>`; or, for the engineer's own idea, `Said in this chat: <their "
          "words>` and `(own project, <name>, <date>)` (ticket-flow:clear-ticket, Step 8)")

# the new guards on a plan (setup rethink M28, agreed rows 4, 5 and 6)
OPEN_LINE = re.compile(r"^[-*][ \t]+\[ \][ \t]+(?:\*\*)?[Mm]\d")                   # what the parser takes for an open milestone
GOOD_LINE = re.compile(r"^- \[ \] M\d+[a-z]? — (?=\S)(?:(?! · ).)+ · Done when: \S.*$")
PLACEHOLDER = re.compile(r"<[^\s<>][^<>]*>")                                       # as project_note.milestone_lines
LINE_SHAPE = "`- [ ] M<n> — <what> · Done when: <proof>`"
APPROVAL = re.compile(r"^[ \t>*-]*plan approved by\b.*$", re.I | re.M)
APPROVER = "Change approved by:"
APPROVER_LINE = re.compile(rf"^[ \t>*-]*{APPROVER}[ \t]*[^\s(]", re.I | re.M)
DRY_RUN = re.compile(r"\bdry[ -]run\b", re.I)
PLAN_SECTION = re.compile(r"^###[ \t]+(?:\*\*)?(M\d+[a-z]?)\b", re.I | re.M)
UNDO = re.compile(r"^[ \t>*-]*(?:\*\*)?undo(?:\*\*)?[ \t]*:(?:\*\*)?[ \t]*\S", re.I | re.M)   # an `Undo:` line, with its steps
TBD = re.compile(r"\btbd\b", re.I)
PLAN_GUARD_STOP = ("Not written: {file}. A hook (the plan guard) checks it: {problems} "
                   "Fix that in what you write, then write it again. Tell the user in one plain sentence if you can't.")


def gates_folder():
    """The gates half of the plugin that runs this hook: next to the door's run_hook.py (the door imported it),
    which may be a cache copy of the plugin. No door (a test, a hook try): this repo's own copy."""
    door = sys.modules.get("run_hook")
    folder = Path(door.__file__).resolve().parent / "gates" if getattr(door, "__file__", None) else None
    return folder if folder is not None and folder.is_dir() else GATES


def gates_module(name):
    """A module of the gates half (gate_core, gate_milestones). Raises ImportError when it can't be found."""
    folder = str(gates_folder())
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return importlib.import_module(name)


def guards_on(work):
    """May the new guards refuse in this ticket folder? Yes, unless its .claude/gates.json says "new_guards": "off".

    The gates half missing (a broken plugin copy) = off, logged: a broken install must never start refusals.
    """
    try:
        return gates_module("gate_core").new_guards_on(work)
    except ImportError as err:
        log.warning("New guards off for %s: the gates half can't be loaded: %s", work, err)
        return False


def our_part(text):
    """The part of requirements.md we write: no comments, nothing from the pasted ticket down, no indent."""
    top = without_comments(text).partition(pn.TICKET_HEADING)[0]
    return "\n".join(line.strip() for line in top.splitlines())


def headings(text):
    """The ## headings of our part of requirements.md."""
    return {found.strip() for found in HEADING.findall(our_part(text))}


def yes_section(text):
    """The lines under `## The creator's yes`, up to the next ## heading. None = no such heading."""
    part = our_part(text)
    start = re.search(rf"^{re.escape(YES_HEADING)}[ \t]*$", part, re.M)
    if not start:
        return None
    rest = part[start.end():]
    end = re.search(r"^##[ \t]", rest, re.M)
    return rest[:end.start()] if end else rest


def has_proof(text):
    """Is the creator's yes written under `## The creator's yes`, in one of clear-ticket's three shapes?"""
    section = yes_section(text)
    if section is None:
        return False
    if re.search(r"^Told by [^:\n]+:[ \t]*\S", section, re.M):
        return True
    if re.search(r"^Pasted:", section, re.M) and QUOTE.search(section) and WHO_WHERE_WHEN.search(section):
        return True
    return bool(re.search(r"^Said in this chat:[ \t]*\S", section, re.M)
                and re.search(r"^\(own project,[^()]+\)$", section, re.M))


def requirements_problems(before, after):
    """What is wrong with this requirements.md write: a list of (rule, what to fix). [] = fine.

    Skips, said before the code (GOAL L23): a result with no Status line (an old ticket, or not set up yet);
    the headings a file never had, unless this write is its first (the Step 5 layout) or makes a laid-out ticket
    CONFIRMED (the Step 7 parts); an old ticket confirmed from clear-ticket Step 0 keeps its own layout, only the
    proof is checked. A CONFIRMED file that had no proof before this guard is not refused for that (it reads as
    waiting, see state_of_text); a proof that was there must stay.
    """
    statuses = STATUS_LINE.findall(our_part(after))
    if not statuses:
        return []
    problems = []
    lines = [line for line in our_part(after).splitlines() if STATUS_LINE.match(line)]
    if len(lines) > 1:
        problems.append(("requirements-shape", f"it has {len(lines)} Status lines: keep one."))
    if not all(EXACT_STATUS.match(line) for line in lines):
        problems.append(("requirements-shape", f"the Status line must read exactly {SHAPES}."))
    had, has = headings(before), headings(after)
    before_state = state_of_text(before)
    laid_out = before_state == "new" or bool(had & set(FIRST_HEADINGS))
    is_confirmed = any(word.upper() == "CONFIRMED BY" for word in statuses)
    need = had & set(FIRST_HEADINGS + CONFIRMED_HEADINGS)
    if laid_out:
        need |= set(FIRST_HEADINGS) | (set(CONFIRMED_HEADINGS) - {YES_HEADING} if is_confirmed else set())
    missing = [heading for heading in FIRST_HEADINGS + CONFIRMED_HEADINGS if heading in need - has]
    if missing:
        problems.append(("requirements-shape", "missing " + ", ".join(f"`{h}`" for h in missing)
                         + " (the layout of ticket-flow:clear-ticket, Step 5 and Step 7)."))
    if pn.TICKET_HEADING in without_comments(before) and pn.TICKET_HEADING not in without_comments(after):
        problems.append(("requirements-shape", f"the heading `{pn.TICKET_HEADING}` is gone: put it back, the "
                         "pasted ticket under it is the creator's text."))
    was_confirmed = "CONFIRMED BY" in {word.upper() for word in STATUS_LINE.findall(our_part(before))}
    if is_confirmed and not has_proof(after) and (not was_confirmed or has_proof(before)):
        problems.append(("creator-yes", f"CONFIRMED BY CREATOR needs the creator's yes under `{YES_HEADING}`: "
                         + PROOFS + "."))
    return problems


def requirements_guard(work, event):
    """Guards A and B on a write of this ticket's requirements.md. "" = go ahead, else the refusal.

    Refuses unless the ticket folder's .claude/gates.json says "new_guards": "off"; there each problem is
    logged as WOULD-BLOCK in that folder's .claude/state/gates.log. Only Write, Edit and MultiEdit are judged,
    and an edit that can't be applied is left to Claude Code, which refuses it itself.
    """
    if event.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return ""
    after = gates_module("gate_milestones").text_after(work, event)
    if after is None:
        return ""
    problems = requirements_problems(pn.requirements_text(work), after)
    if not problems:
        return ""
    core, refuse = gates_module("gate_core"), guards_on(work)
    for rule, detail in problems:
        core.record(work, "BLOCKED" if refuse else "WOULD-BLOCK", rule, f"requirements.md: {detail}")
    if not refuse:
        return ""
    return GUARD_STOP.format(problems=" ".join(f"{n}. {detail}" for n, (_, detail) in enumerate(problems, 1)))


def file_after(work, inside, event):
    """The text this Write, Edit or MultiEdit would leave in the ticket's file `inside`. None = can't tell (another
    tool, or an edit whose old text isn't there: Claude Code refuses that one itself)."""
    tool, tool_input = event.get("tool_name"), event.get("tool_input") or {}
    if tool == "Write":
        content = tool_input.get("content")
        return content if isinstance(content, str) else None
    if tool not in ("Edit", "MultiEdit"):
        return None
    changes = tool_input.get("edits") if tool == "MultiEdit" else [tool_input]
    if not isinstance(changes, list) or not changes:
        return None
    file = work / inside
    text = file.read_text(encoding="utf-8-sig", errors="replace") if file.is_file() else ""
    apply_change = gates_module("gate_milestones").apply_change
    for change in changes:
        text = apply_change(text, change) if isinstance(change, dict) else None
        if text is None:
            return None
    return text


def above_ticket(text):
    """The part of requirements.md we write: no comments, nothing from the pasted ticket down."""
    return without_comments(text).partition(pn.TICKET_HEADING)[0]


def line_problems(before, after):
    """Guard C: each open milestone line this write adds or changes, in another shape than LINE_SHAPE.

    Skips, said before the code (GOAL L23): ticked lines; lines already there before this write, word for word;
    the pasted ticket and comments (not ours to write); an indent in front (Claude may copy one).
    """
    had = {line.strip() for line in above_ticket(before).splitlines()}
    bad = []
    for line in (line.strip() for line in above_ticket(after).splitlines()):
        if not OPEN_LINE.match(line) or line in had:
            continue
        if not GOOD_LINE.match(line) or PLACEHOLDER.search(re.sub(r"`[^`]*`", "", line)):
            bad.append(line)
    if not bad:
        return []
    shown = "; ".join(f"`{line[:80]}`" for line in bad)
    return [("milestone-line", f"a milestone line needs exactly the shape {LINE_SHAPE}: a proof after "
             f"`Done when:` and no `<...>` left. Not in that shape: {shown}.")]


def risky_problems(work, before, after):
    """Guard D: a RISKY ticket's `Plan approved by` line needs its dry run, its undo steps and its approver
    (plan-milestones, Step 4, "Risky work").

    Skips, said before the code (GOAL L23): a ticket whose requirements.md does not start with `RISKY:` (whether
    a job is risky stays judgment, SH L846-847); a write that leaves the approval lines as they were (a draft, or
    any other edit of an approved plan).
    """
    ours = above_ticket(after)
    if not ours.lstrip().startswith("RISKY:"):
        return []
    approvals = APPROVAL.findall(ours)
    if not approvals or approvals == APPROVAL.findall(above_ticket(before)):
        return []
    order = list(pn.read_milestones(ours))
    dry = [m for m, _, rest in pn.milestone_lines(ours)
           if DRY_RUN.search(rest.split("Done when")[0]) and "user check" in rest.split("Done when")[-1].casefold()]
    plan = ""
    plan_file = work / "PLAN.md"
    if plan_file.is_file():
        plan = without_comments(plan_file.read_text(encoding="utf-8-sig", errors="replace"))
    sections = PLAN_SECTION.split(plan)[1:]
    undo = [m.upper() for m, text in zip(sections[::2], sections[1::2]) if UNDO.search(text)]
    changes = [m for m in order if m.upper() in undo and m not in dry]     # a dry run is never the real change
    problems = []
    if not dry or (changes and order.index(dry[0]) > order.index(changes[0])):
        problems.append("a dry-run milestone (its line says `dry run`, its proof has a `user check`) before the "
                        "milestone that changes something")
    if not changes:
        problems.append("undo steps: an `Undo:` line in the `### M<n>` section of PLAN.md of the milestone that "
                        "makes the real changes")
    if not APPROVER_LINE.search(ours):
        problems.append(f"the approver's name: a line `{APPROVER} <name> (<where>, <date>)` under `## Milestones`")
    if not problems:
        return []
    return [("risky-plan", "this ticket starts with `RISKY:`, so `Plan approved by` needs " + "; ".join(problems)
             + " (ticket-flow:plan-milestones, Step 4, \"Risky work\").")]


def plan_guards(work, event):
    """Guards C and D on a write of this ticket's requirements.md. "" = go ahead, else the refusal."""
    after = file_after(work, Path(pn.REQUIREMENTS), event)
    if after is None:
        return ""
    before = pn.requirements_text(work)
    return refuse_or_log(work, pn.REQUIREMENTS, line_problems(before, after) + risky_problems(work, before, after))


def tbd_guard(work, inside, event):
    """Guard E: a PLAN.md this write leaves with a TBD in it (any case, a whole word) is refused.

    Skips, said before the code (GOAL L23): TBD inside a longer word (TBDs), and in a <!-- comment -->. The old
    gate judges PLAN.md first: this runs only where PLAN.md could be written.
    """
    after = file_after(work, inside, event)
    if after is None or not TBD.search(without_comments(after)):
        return ""
    return refuse_or_log(work, inside.as_posix(), [("plan-tbd", "a step still reads TBD. Write what the step decides (a "
                                            "test and its values, a function, or a command), or ask the engineer.")])


def refuse_or_log(work, file, problems):
    """Each problem logged in the ticket's gates.log: BLOCKED with the switch on (and the refusal returned),
    WOULD-BLOCK with it off (and "" returned)."""
    if not problems:
        return ""
    core, refuse = gates_module("gate_core"), guards_on(work)
    for rule, detail in problems:
        core.record(work, "BLOCKED" if refuse else "WOULD-BLOCK", rule, f"{file}: {detail}")
    if not refuse:
        return ""
    return PLAN_GUARD_STOP.format(file=file, problems=" ".join(f"{n}. {detail}" for n, (_, detail) in enumerate(problems, 1)))


def next_step(work, state):
    """What comes next for this ticket, in words for Claude."""
    milestones = pn.folder_milestones(work)
    if state == "old":
        return (OLD_TICKET_BOTH if milestones else OLD_TICKET_ONE).format(name=work.name)
    still_open = [m for m, done in milestones.items() if not done]
    return STEPS[state].format(name=work.name, milestone=still_open[0] if still_open else "")


def ticked_now(work, session_id):
    """The milestones ticked in this session (the notepad knows what was ticked at its start). No notepad = []."""
    file = notepad_file(work, session_id)
    data = read_notepad(file) if file else None
    return new_ticks(pn.folder_milestones(work), data) if data else []


def settings_paths(settings):
    """(projects_folder, work_repos_folder). A bad projects_folder= stops the hook (exit 1, message shown to you)."""
    projects, work_repos = settings.get("projects_folder", "").strip(), settings.get("work_repos_folder", "").strip()
    if work_repos and not (projects and Path(projects).is_dir()):
        raise SystemExit("settings.ini projects_folder= is empty or not a folder. "
                         "Set it to your dashboard projects folder; until then the dashboard is not updated.")
    return projects, work_repos


def quoted(path):
    """A path ready to paste into a command. Forward slashes: Git Bash eats backslashes, PowerShell and cmd don't mind.

    A path with a space gets quotes; PowerShell then needs & in front to run it (see POWERSHELL).
    """
    path = path.as_posix() if isinstance(path, PurePath) else Path(path).as_posix()
    return f'"{path}"' if " " in path else path


def main(argv, stdin=sys.stdin, settings_path=notes.SETTINGS_FILE, now=None, event=None):
    """event = Claude Code's JSON, already read by the plugin's door. None = read it from stdin here."""
    which = argv[0] if argv else ""
    if event is None:
        try:
            raw = stdin.buffer.read().decode("utf-8") if hasattr(stdin, "buffer") else stdin.read()
            event = json.loads(raw or "{}")
        except ValueError:
            event = {}
    if not isinstance(event, dict):
        event = {}
    if which in ("prompt", "after-edit"):
        return milestone_main(which, event, now or datetime.now(), settings_path)
    try:
        settings = notes.load_settings(settings_path)
        if which == "stop":
            _, message = stop(event, settings, now or datetime.now())
            if message:                              # shown as "Stop hook feedback": Claude reads it and keeps going
                print(json.dumps({"hookSpecificOutput": {"hookEventName": "Stop", "additionalContext": message}}))
            return 0
        if which == "gate":
            message = gate(event, settings)
            if message:                              # the write is stopped, Claude reads the reason
                print(json.dumps({"hookSpecificOutput": {
                    "hookEventName": "PreToolUse", "permissionDecision": "deny",
                    "permissionDecisionReason": message}}))
            return 0
        if which == "session-start":
            context, for_user = session_start(event, settings, now or datetime.now())
            out = {}
            if context:
                out["hookSpecificOutput"] = {"hookEventName": "SessionStart", "additionalContext": context}
            if for_user:
                out["systemMessage"] = for_user
            if out:
                print(json.dumps(out))
            return 0
        print("work_repos_hooks.py needs one word: stop, session-start, prompt, after-edit or gate",
              file=sys.stderr)
        return 1
    except SystemExit as err:            # settings.ini missing
        print(f"work_repos hook: {err}", file=sys.stderr)
        return 1
    except Exception as err:             # never block Claude because of a bug or a locked file here
        print(f"work_repos hook problem (Claude can carry on): {err}", file=sys.stderr)
        return 1


def milestone_main(which, event, now, settings_path=notes.SETTINGS_FILE):
    """The hooks that need settings.ini only for the brain (missing = no brain parts). They never block Claude:
    a problem here only skips a check."""
    context, event_name = "", ""
    try:
        brain = settings_brain(settings_path)
        if which == "prompt":
            event_name = "UserPromptSubmit"
            context = prompt(event, now, brain, work_repos=settings_work_repos(settings_path))
        else:
            event_name = "PostToolUse"
            context = after_edit(event, now, brain)
    except Exception as err:             # a locked or odd file: skip the milestone check, keep the reminder
        print(f"work_repos milestone hook skipped a check ({err}). Claude can carry on. If this keeps coming back, "
              "close other Claude windows on this project, then delete the milestone-*.json files in its .claude "
              "folder.", file=sys.stderr)
        context = ONE_STEP if which == "prompt" else ""
    if context:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event_name, "additionalContext": context}}))
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")    # Windows pipes default to an old code page
    sys.exit(main(sys.argv[1:]))
