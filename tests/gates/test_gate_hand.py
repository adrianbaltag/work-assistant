"""Milestone 16: lazy loading. A hook hands a rule text at 7 moments, once per session.

Refuse once (test file, page file, PLAN.md, requirements.md): the first edit is refused with the text, the second
goes through. Late (reviewer back, new ticket folder, done or reopen): the text rides on the event's answer.
Not where gates.json says "new_guards": "off" (31): there a WOULD-HAND line is logged. All folders are made up.
"""

import io
import json
from pathlib import Path

import pytest

import gate_core
import gate_edit
import gate_hand
import gates

from gate_helpers import write

REFUSE_ONCE = {  # moment: the file a Write of it makes (relative to the project)
    "test-file": "tests/test_orders.py",
    "page-file": "static/app.css",
    "plan": "PLAN.md",
    "requirements": "requirements.md",
}
PASTED = "# NEW-1 — requirements\n\n## The ticket, as pasted (never change)\nMake the late orders report.\n"


def guards_on(root):
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event, capsys):
    """Run one event alone. Returns (exit code, the late text handed or "", the refusal text or "")."""
    capsys.readouterr()
    code = gates.main(stdin=io.StringIO(json.dumps(event)))
    out, err = capsys.readouterr()
    context = json.loads(out)["hookSpecificOutput"].get("additionalContext", "") if out.strip() else ""
    return code, context, err


def text_of(moment):
    return (gate_hand.SKILLS / gate_hand.MOMENTS[moment][1]).read_text(encoding="utf-8").strip()


def edit(root, name, session="s1", tool="Write"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(root), "tool_name": tool,
            "tool_input": {"file_path": str(root / name), "content": "x"}}


def event(root, name, session="s1", **more):
    return {"hook_event_name": name, "session_id": session, "cwd": str(root), **more}


def reviewer_stop(root, session="s1"):
    return event(root, "SubagentStop", session, agent_type="ticket-flow:code-reviewer", agent_id="a1",
                 last_assistant_message="VERDICT: PASS")


def as_ticket(root):
    """Final review 39: the "a review came back" text is for a ticket folder, one with a requirements.md."""
    write(root, "requirements.md", "# T-1 — requirements\n\n## Milestones\n- [ ] M1 — a thing · Done when: tests\n")
    return root


def typed(root, words, session="s1"):
    return event(root, "UserPromptSubmit", session, prompt=words)


@pytest.fixture
def work(tmp_path, monkeypatch):
    """A made-up work folder: settings.ini names it, and NEW-1 is a new ticket folder with the switch on."""
    home = tmp_path / "work-assistant"
    folder = tmp_path / "work_repos"
    write(home, "settings.ini", f"work_repos_folder={folder}\n")
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: home)
    ticket = folder / "NEW-1"
    write(ticket, ".claude/gates.json", json.dumps({"new_guards": "on"}))
    write(ticket, "requirements.md", PASTED)
    return ticket


# ---------- the table ----------

def test_every_text_file_exists_and_is_short():
    # 7 moments (done or reopen has two texts), and 18b-c's rows: logging per laptop, wait-what, a new decision
    assert len({moment for moment in gate_hand.MOMENTS}) == 12
    for moment, (how, name) in gate_hand.MOMENTS.items():
        file = gate_hand.SKILLS / name
        assert how in ("refuse once", "late", "every time"), moment
        assert file.is_file(), name
        text = file.read_text(encoding="utf-8").strip()
        if file.name == "SKILL.md":            # a whole skill is handed as its body: the cap holds on that
            text = gate_hand.skill_body(text)
        assert 0 < len(text) <= gate_hand.MAX_TEXT, name


def test_each_skill_links_to_its_texts():
    """Moved, never copied: the skill points to its text file."""
    for _, name in gate_hand.MOMENTS.values():
        skill, file = name.split("/")
        if file == "SKILL.md":                 # the skill's own steps: nothing moved out, nothing to link
            continue
        linked = " ".join(path.read_text(encoding="utf-8") for path in (gate_hand.SKILLS / skill).glob("*.md")
                          if path.name != file)
        assert file in linked, name


# ---------- refuse once ----------

@pytest.mark.parametrize("moment", REFUSE_ONCE)
def test_refuse_once_refuses_the_first_edit_with_the_text_then_allows(repo, moment, capsys):
    guards_on(repo)
    gate_edit.note_skill("s1", "ui-standards")   # M23d: a page edit also needs the skill run, with the switch on

    code, _, err = fire(edit(repo, REFUSE_ONCE[moment]), capsys)
    assert code == 2
    assert text_of(moment).splitlines()[0] in err
    assert f"rules-{moment}" in err

    code, _, err = fire(edit(repo, REFUSE_ONCE[moment]), capsys)
    assert code == 0 and f"rules-{moment}" not in err


@pytest.mark.parametrize("moment", REFUSE_ONCE)
def test_refuse_once_hands_again_in_a_new_session(repo, moment, capsys):
    guards_on(repo)
    fire(edit(repo, REFUSE_ONCE[moment]), capsys)

    code, _, err = fire(edit(repo, REFUSE_ONCE[moment], session="s2"), capsys)

    assert code == 2 and f"rules-{moment}" in err


@pytest.mark.parametrize("moment", REFUSE_ONCE)
def test_refuse_once_only_logs_where_the_project_turns_them_off(repo, moment, capsys):
    guards_off(repo)
    code, _, err = fire(edit(repo, REFUSE_ONCE[moment]), capsys)

    assert code == 0 and f"rules-{moment}" not in err
    assert f"WOULD-HAND rules-{moment}" in log_of(repo)


def test_a_compact_hands_again(repo, capsys):
    guards_on(repo)
    fire(edit(repo, "PLAN.md"), capsys)

    fire(event(repo, "SessionStart", source="compact"), capsys)
    code, _, _ = fire(edit(repo, "PLAN.md"), capsys)

    assert code == 2


@pytest.mark.parametrize("name", ["notes.md", "scripts/test_tool.py", "docs/PLAN.md", "drafts/requirements.md"])
def test_files_not_in_the_table_are_not_refused(repo, name, capsys):
    """scripts/* is exempt in the made-up gates.json; PLAN.md and requirements.md count only at the top."""
    guards_on(repo)

    code, _, err = fire(edit(repo, name), capsys)

    assert code == 0 and "rules-" not in err


def test_a_file_outside_the_project_is_not_refused(repo, tmp_path, capsys):
    guards_on(repo)
    other = tmp_path / "elsewhere"

    code, _, _ = fire({**edit(repo, "x"), "tool_input": {"file_path": str(other / "PLAN.md")}}, capsys)

    assert code == 0


def test_a_shell_write_is_not_refused(repo, capsys):
    guards_on(repo)
    shell = {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Bash",
             "tool_input": {"command": "echo x > PLAN.md"}}

    code, _, _ = fire(shell, capsys)

    assert code == 0


def test_a_missing_text_file_hands_nothing_and_flags(repo, tmp_path, monkeypatch, capsys):
    guards_on(repo)
    monkeypatch.setattr(gate_hand, "SKILLS", tmp_path / "no-skills")

    code, _, _ = fire(edit(repo, "PLAN.md"), capsys)

    assert code == 0
    assert "FLAG rules-text" in log_of(repo) and "plan-milestones/at-plan.md" in log_of(repo)


def test_a_text_file_too_long_hands_nothing_and_flags(repo, tmp_path, monkeypatch, capsys):
    guards_on(repo)
    monkeypatch.setattr(gate_hand, "SKILLS", tmp_path / "skills")
    write(tmp_path / "skills", "plan-milestones/at-plan.md", "x" * (gate_hand.MAX_TEXT + 1))

    code, _, _ = fire(edit(repo, "PLAN.md"), capsys)

    assert code == 0 and "FLAG rules-text" in log_of(repo)


# ---------- late: reviewer back ----------

def test_reviewer_back_in_the_foreground_hands_once(repo, capsys):
    as_ticket(repo)
    guards_on(repo)
    _, context, _ = fire(reviewer_stop(repo), capsys)
    assert context == ""                                  # SubagentStop only marks it due

    after = event(repo, "PostToolUse", tool_name="Agent", tool_input={"subagent_type": "ticket-flow:code-reviewer"})
    _, context, _ = fire(after, capsys)
    assert text_of("reviewer-back") in context

    fire(reviewer_stop(repo), capsys)
    _, context, _ = fire(after, capsys)
    assert text_of("reviewer-back") not in context


def test_reviewer_back_in_the_background_hands_once(repo, capsys):
    as_ticket(repo)
    guards_on(repo)
    fire(reviewer_stop(repo), capsys)

    _, context, _ = fire(typed(repo, "what did it find?"), capsys)
    assert text_of("reviewer-back") in context

    _, context, _ = fire(event(repo, "Stop", stop_hook_active=False), capsys)
    assert text_of("reviewer-back") not in context


def test_reviewer_back_can_ride_on_stop(repo, capsys):
    as_ticket(repo)
    guards_on(repo)
    fire(reviewer_stop(repo), capsys)

    _, context, _ = fire(event(repo, "Stop", stop_hook_active=False), capsys)

    assert text_of("reviewer-back") in context


def test_reviewer_back_hands_again_in_a_new_session(repo, capsys):
    as_ticket(repo)
    guards_on(repo)
    fire(reviewer_stop(repo), capsys)
    fire(typed(repo, "go on"), capsys)

    fire(reviewer_stop(repo, session="s2"), capsys)
    _, context, _ = fire(typed(repo, "go on", session="s2"), capsys)

    assert text_of("reviewer-back") in context


def test_reviewer_back_only_logs_where_the_project_turns_them_off(repo, capsys):
    as_ticket(repo)
    guards_off(repo)
    fire(reviewer_stop(repo), capsys)

    _, context, _ = fire(typed(repo, "go on"), capsys)

    assert context == ""
    assert "WOULD-HAND rules-reviewer-back" in log_of(repo)


def test_a_review_back_outside_a_ticket_folder_hands_nothing(repo, capsys):
    """Final review 39: a folder with no requirements.md is not a ticket folder, so no ticket review text."""
    guards_on(repo)
    fire(reviewer_stop(repo), capsys)

    _, context, _ = fire(typed(repo, "what did it find?"), capsys)

    assert text_of("reviewer-back") not in context
    assert "rules-reviewer-back" not in log_of(repo)


def test_another_agent_stopping_hands_nothing(repo, capsys):
    as_ticket(repo)
    guards_on(repo)
    fire(event(repo, "SubagentStop", agent_type="Explore", agent_id="a2"), capsys)

    _, context, _ = fire(typed(repo, "go on"), capsys)

    assert context == ""


# ---------- late: done or reopen ----------

@pytest.mark.parametrize("words", ["This ticket is done", "the ticket is done, close it", "ticket done"])
def test_done_hands_the_closing_text_once(repo, words, capsys):
    guards_on(repo)

    _, context, _ = fire(typed(repo, words), capsys)
    assert text_of("ticket-done") in context

    _, context, _ = fire(typed(repo, words), capsys)
    assert text_of("ticket-done") not in context


def test_reopen_hands_the_reopen_text_once(repo, capsys):
    guards_on(repo)

    _, context, _ = fire(typed(repo, "reopen: the report skips Sundays"), capsys)
    assert text_of("reopen") in context

    _, context, _ = fire(typed(repo, "reopen: and Mondays"), capsys)
    assert text_of("reopen") not in context


@pytest.mark.parametrize("words", ["done", "Done", " done ", "I'm done for today", "please reopen the file"])
def test_a_bare_done_or_other_words_hand_nothing(repo, words, capsys):
    guards_on(repo)

    _, context, _ = fire(typed(repo, words), capsys)

    assert context == ""


def test_done_hands_again_in_a_new_session(repo, capsys):
    guards_on(repo)
    fire(typed(repo, "ticket done"), capsys)

    _, context, _ = fire(typed(repo, "ticket done", session="s2"), capsys)

    assert text_of("ticket-done") in context


def test_done_only_logs_where_the_project_turns_them_off(repo, capsys):
    guards_off(repo)
    _, context, _ = fire(typed(repo, "ticket done"), capsys)

    assert context == ""
    assert "WOULD-HAND rules-ticket-done" in log_of(repo)


# ---------- late: new ticket folder ----------

def test_a_new_ticket_folder_hands_its_text_at_session_start(work, capsys):
    _, context, _ = fire(event(work, "SessionStart", source="startup"), capsys)

    assert text_of("new-folder") in context
    assert context.index("Project checks are in") < context.index(text_of("new-folder"))   # the brief first


def test_the_new_folder_text_comes_once_then_again_after_a_compact(work, capsys):
    fire(event(work, "SessionStart", source="startup"), capsys)

    _, context, _ = fire(event(work, "SessionStart", source="resume"), capsys)
    assert text_of("new-folder") not in context

    _, context, _ = fire(event(work, "SessionStart", source="compact"), capsys)
    assert text_of("new-folder") in context


def test_an_old_ticket_md_only_folder_counts_as_new(work, capsys):
    (work / "requirements.md").unlink()
    write(work, "ticket.md", "Make the late orders report.\n")

    _, context, _ = fire(event(work, "SessionStart", source="startup"), capsys)

    assert text_of("new-folder") in context


def test_a_set_up_folder_hands_nothing(work, capsys):
    write(work, "handoffs/HANDOFF.md", "# HANDOFF: NEW-1\n")

    _, context, _ = fire(event(work, "SessionStart", source="startup"), capsys)

    assert text_of("new-folder") not in context


def test_requirements_claude_wrote_in_is_not_new(work, capsys):
    write(work, "requirements.md", "# NEW-1 — requirements\n\n**Status:** WAITING\n\n" + PASTED.split("\n", 2)[2])

    _, context, _ = fire(event(work, "SessionStart", source="startup"), capsys)

    assert text_of("new-folder") not in context


def test_a_project_outside_the_work_folder_is_not_a_new_ticket(repo, work, capsys):
    guards_on(repo)
    for path in repo.iterdir():
        if path.name != ".claude":
            path.unlink() if path.is_file() else None
    write(repo, "requirements.md", PASTED)

    _, context, _ = fire(event(repo, "SessionStart", source="startup"), capsys)

    assert text_of("new-folder") not in context


def test_the_new_folder_only_logs_where_the_project_turns_them_off(work, capsys):
    write(work, ".claude/gates.json", json.dumps({"new_guards": "off"}))

    _, context, _ = fire(event(work, "SessionStart", source="startup"), capsys)

    assert text_of("new-folder") not in context
    assert "WOULD-HAND rules-new-folder" in log_of(work)


# ---------- through the door, as Claude Code runs it ----------

def test_the_door_joins_a_late_text_with_the_ticket_half(repo, capsys):
    """door.py reads the gates half's printed JSON: one object, even with the brief and a text together."""
    import sys
    sys.path.insert(0, str(Path(gate_hand.__file__).resolve().parents[1]))
    import door
    as_ticket(repo)
    guards_on(repo)
    fire(reviewer_stop(repo), capsys)
    out = io.StringIO()

    code = door.main(stdin=io.StringIO(json.dumps(typed(repo, "go on"))), env={"CLAUDE_CONFIG_DIR": str(repo / "c")},
                     halves=(lambda *a: 0, door.gates_half), out=out, err=io.StringIO())

    assert code == 0
    assert text_of("reviewer-back") in json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]


def test_gate_core_texts_are_empty_after_each_event(repo, capsys):
    guards_on(repo)
    fire(typed(repo, "ticket done"), capsys)

    assert gate_core.take_texts() == []
