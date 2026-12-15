"""Setup rethink M15 (GOAL L116-L121): the start-up note, handed first at every session start, in every folder.

The note is the 9 agreed rules, word for word (ruling group-6-plan-b07c6659/d1), plus the line GOAL L118 asks for:
a milestone with an approved plan is built after his ok, no second plan. ONE copy, in the plugin
(ticket-flow/startup-note.md). The session-start text puts it first, once, inside the hook's 10,000 characters.
And the start load: what launches with each session is lower after draft 5 + the note than today.
Folders are made up (tmp_path).
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import pytest

import handoff
import project_note as pn
import second_brain as sb
import work_repos_hooks as hooks

pytestmark = pytest.mark.startup_note

NOTE_FILE = Path(__file__).resolve().parents[1] / "ticket-flow" / "startup-note.md"
# The 9 rules, word for word from the sort page (the heading and 10 lines: the first 2 lines are one rule).
AGREED = [
    "# Every session",
    "- Work that changes code: first a 3-line plan and the user's yes.",
    "- Then /grill-me, then plan mode, then build. A typo or one-liner skips all this.",
    "- A hook stopped you: that is final. Don't go round it. Say the next step.",
    "- New tool, no grounding note: run the research skill. Don't answer from memory.",
    "- Two rules disagree: show both, recommend one. Don't pick silently.",
    "- Commit only when it works, the tests pass, and the user saw it work.",
    "- Never delete a file or a branch without asking.",
    "- Never touch a live system to test. Use fake data.",
    "- A red test is reported red. Never weaken a test to pass.",
    "- Something the user will read: show it word for word. Don't judge it for them.",
]
APPROVED_PLAN = "- A milestone with an approved plan: build it after the user's ok. No second plan."


def note():
    return NOTE_FILE.read_text(encoding="utf-8")


def start(tmp_path, settings=None, cwd=None):
    """The session-start text Claude gets, in a made-up folder (outside work_repos unless cwd says)."""
    folder = cwd or tmp_path / "elsewhere"
    folder.mkdir(parents=True, exist_ok=True)
    return hooks.session_start({"cwd": str(folder), "source": "startup", "session_id": "s1"},
                               settings or {}, datetime(2026, 12, 15, 9, 0))[0]


# ---------- the text ----------

def test_the_note_holds_the_nine_agreed_rules_word_for_word_in_order():
    lines = [line for line in note().splitlines() if line.strip()]
    assert [line for line in lines if line != APPROVED_PLAN] == AGREED


def test_the_note_says_an_approved_plan_milestone_is_built_after_his_ok_with_no_second_plan():
    lines = [line for line in note().splitlines() if line.strip()]
    assert lines.count(APPROVED_PLAN) == 1
    assert lines.index(APPROVED_PLAN) == lines.index(AGREED[2]) + 1      # right after the plan rule it limits


def test_the_note_has_one_copy_in_the_plugin():
    plugin = NOTE_FILE.parent
    holders = [path for path in plugin.rglob("*") if path.is_file() and path.suffix in (".md", ".py", ".json")
               and AGREED[3] in path.read_text(encoding="utf-8", errors="replace")]
    assert holders == [NOTE_FILE]


# ---------- handed first, once ----------

def test_session_start_outside_a_repo_starts_with_the_note(tmp_path):
    text = start(tmp_path)
    assert text.startswith(note().strip())
    assert text.count(AGREED[3]) == 1


def test_session_start_in_a_ticket_folder_starts_with_the_note_then_the_ticket(tmp_path):
    work_repos, projects = tmp_path / "work_repos", tmp_path / "projects"
    work = work_repos / "DEMO-15"
    work.mkdir(parents=True)
    projects.mkdir()
    (work / "requirements.md").write_text("# DEMO-15\n\nA made-up ticket.\n", encoding="utf-8")
    settings = {"work_repos_folder": str(work_repos), "projects_folder": str(projects)}
    text = start(tmp_path, settings, cwd=work)
    assert text.startswith(note().strip())
    assert text.count(AGREED[3]) == 1 and len(text) > len(note().strip())


@pytest.mark.real_brain
def test_the_note_comes_before_me_md_and_the_brain_and_all_fits_the_limit(tmp_path):
    folder = tmp_path / "_2nd_brain"
    settings = {"brain_folder": str(folder)}
    hooks.brain_context(settings)                   # the starter brain
    me = "1. One question per message.\n" + "x" * (sb.ME_BUDGET - 40)           # me.md at its budget
    (folder / sb.ME).write_text(me, encoding="utf-8")
    (folder / sb.INDEX).write_text(sb.TITLE + "\n" + "y" * (sb.INDEX_BUDGET - len(sb.TITLE) - 1), encoding="utf-8")
    text = start(tmp_path, settings)
    assert text.startswith(note().strip())
    assert text.index("One question per message") > len(note().strip())
    assert me.strip() in text
    assert len(text) <= handoff.LIMIT


def test_a_prompt_does_not_hand_the_note_again(tmp_path):
    (tmp_path / "elsewhere").mkdir()
    context = hooks.prompt({"cwd": str(tmp_path / "elsewhere"), "prompt": "hello", "session_id": "s1"})
    assert AGREED[3] not in (context or "")


def test_the_note_comes_from_the_running_plugins_copy(tmp_path, monkeypatch):
    """The door may run a cache copy of the plugin: its note is the one handed."""
    copy = tmp_path / "cache" / "ticket-flow"
    (copy / "scripts" / "gates").mkdir(parents=True)
    (copy / "startup-note.md").write_text("# Every session\n\n- A made-up rule.\n", encoding="utf-8")
    monkeypatch.setattr(hooks, "gates_folder", lambda: copy / "scripts" / "gates")
    assert start(tmp_path).startswith("# Every session\n\n- A made-up rule.")


def test_a_missing_note_is_logged_and_the_session_still_starts(tmp_path, monkeypatch, caplog):
    empty = tmp_path / "broken" / "ticket-flow" / "scripts" / "gates"
    empty.mkdir(parents=True)
    monkeypatch.setattr(hooks, "gates_folder", lambda: empty)
    assert hooks.start_note() == ""
    assert "startup-note.md" in caplog.text and "not handed" in caplog.text
    start(tmp_path)                                 # no crash


def test_the_door_hands_the_note_at_session_start(tmp_path, monkeypatch, capsys):
    """Through door.py, as Claude Code runs it: the ticket half's start text, first in the event's text."""
    sys.path.insert(0, str(NOTE_FILE.parent / "scripts"))
    import door
    settings_file = tmp_path / "settings.ini"
    settings_file.write_text("", encoding="utf-8")
    (tmp_path / "elsewhere").mkdir()

    def ticket(event, plugin_root, claude):
        return hooks.main(["session-start"], event=event, settings_path=settings_file)

    out = type("Out", (), {"text": "", "write": lambda self, text: setattr(self, "text", self.text + text)})()
    event = {"hook_event_name": "SessionStart", "source": "startup", "session_id": "s1",
             "cwd": str(tmp_path / "elsewhere")}
    code = door.main(argv=[], stdin=type("In", (), {"read": lambda self: json.dumps(event)})(),
                     env={"CLAUDE_CONFIG_DIR": str(tmp_path / "claude")},
                     halves=(ticket, lambda event: []), out=out, err=type(out)())
    assert code == 0
    context = json.loads(out.text)["hookSpecificOutput"]["additionalContext"]
    assert context.startswith(note().strip())


# ---------- the start load (GOAL L121) ----------

# What launches with every session today, measured on the Mac on 2026-12-15 (characters, `len(file.read_text())`):
# ~/.claude/CLAUDE.md 4646 + rules/project-standards.md 1852 + rules/code-work.md 4325. The 2 rules files have no
# `paths` line, so both load at launch. The files hold him, so only their sizes are written here (public repo).
TODAY_FILES = 4646 + 1852 + 4325
# Draft 5 with its fixes (milestone 15, outside this repo: it holds him), measured the same way, the same day.
DRAFT_5 = 1118


def start_text(tmp_path, monkeypatch, with_note):
    """The start hook text in a made-up ticket folder, with the note or without it (today's slot was empty)."""
    work_repos, projects = tmp_path / "work_repos", tmp_path / "projects"
    work = work_repos / "DEMO-15"
    work.mkdir(parents=True, exist_ok=True)
    projects.mkdir(exist_ok=True)
    (work / pn.REQUIREMENTS).write_text("# DEMO-15\n\nA made-up ticket.\n", encoding="utf-8")
    if not with_note:
        monkeypatch.setattr(hooks, "start_note", lambda: "")
    settings = {"work_repos_folder": str(work_repos), "projects_folder": str(projects)}
    return start(tmp_path, settings, cwd=work)


def test_the_start_load_is_lower_than_today(tmp_path, monkeypatch):
    after_hook = start_text(tmp_path, monkeypatch, with_note=True)
    today_hook = start_text(tmp_path, monkeypatch, with_note=False)
    today = TODAY_FILES + len(today_hook)
    after = DRAFT_5 + len(after_hook)
    assert AGREED[3] in after_hook and AGREED[3] not in today_hook
    assert after < today, f"start load after {after} is not lower than today {today}"
