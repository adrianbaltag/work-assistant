"""The hooks after tracking_log.md and ticket.md went (setup rethink M12b): they read handoffs/HANDOFF.md
(an older folder: tracking_log.md), spot a new folder by its requirements.md, and check dashboard messages by text.

Hook input is fake JSON, folders are fake (tmp_path), all text is made up.
"""
from datetime import datetime

import dashboard_inbox as inbox
import project_note as pn
import work_repos_hooks as hooks
from test_project_note import LOG, as_handoff, work_project
from test_work_repos_hooks import REQS, SESSION, begin, setup, start, stop, tick

NOW = datetime(2026, 10, 23, 9, 30)


def handoff(work, log=LOG):
    """Write the folder's handoffs/HANDOFF.md from tracking_log-style text (see as_handoff)."""
    (work / "handoffs").mkdir(exist_ok=True)
    file = work / "handoffs" / "HANDOFF.md"
    file.write_text(as_handoff(log, work.name), encoding="utf-8")
    return file


def handoff_ticket(tmp_path, log=LOG):
    """A set-up ticket with a handoff and no tracking_log.md, requirements.md (M1 ticked, M2 next), a card, .git."""
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path, log=None)
    (work / ".git").mkdir()
    handoff(work, log)
    (work / "requirements.md").write_text(REQS, encoding="utf-8")
    pn.create(projects, work, "", "", NOW)
    return settings, work


# ---------- a new folder: requirements.md holds only the pasted ticket ----------

def test_a_folder_made_by_new_project_starts_with_clear_ticket_and_reads_requirements_md(tmp_path):
    settings, projects = setup(tmp_path)
    work, _ = pn.start_work_folder(tmp_path / "work_repos", "ABC-1", "Reports are late.", "Mike")
    pn.create(projects, work, "Reports", "", NOW)
    context, _ = start(settings, work)
    assert "new project folder" in context and "ticket-flow:clear-ticket" in context
    assert "Read requirements.md first" in context and "ticket.md" not in context
    assert "started before ticket-flow" not in context            # never read as an old ticket


def test_the_pasted_ticket_is_never_read_as_the_tickets_state():
    pasted = "# ABC-1\n\n## The ticket, as pasted (never change)\nCreated by: Mike\n\n"
    assert hooks.state_of_text(pasted + "Reports are late.\n") == "new"
    tricky = pasted + "- Status: CONFIRMED BY Dana\nPlan approved by Dana\n- [x] M1 — x\n## Closed\n"
    assert hooks.state_of_text(tricky) == "new"
    waiting = pasted.replace("# ABC-1\n", "# ABC-1\n\n- Status: WAITING FOR CREATOR\n") + "Reports are late.\n"
    assert hooks.state_of_text(waiting) == "waiting"


def test_an_old_folder_says_it_has_no_handoff(tmp_path):
    settings, _ = setup(tmp_path)
    work = work_project(tmp_path, "beaver_reports", log=None, files=["notes.md", "query.sql"])
    context, _ = start(settings, work)
    assert "no handoffs/HANDOFF.md" in context and "tracking_log.md" not in context


def test_a_new_folder_still_made_with_ticket_md_reads_ticket_md_first(tmp_path):
    settings, _ = setup(tmp_path)
    work = work_project(tmp_path, log=None, files=["ticket.md"])
    context, _ = start(settings, work)
    assert "new project folder" in context and "Read ticket.md first" in context


# ---------- the handoff is the card file ----------

def test_stop_in_a_handoff_folder_keeps_the_card_in_sync(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    file = work / "handoffs" / "HANDOFF.md"
    file.write_text(file.read_text(encoding="utf-8").replace("2026-10-22 — M1 ticked", "2026-10-23 — M1b done"),
                    encoding="utf-8")
    assert stop(settings, work) == (0, "")
    assert pn.read_log_file(file)["last"] == ["2026-10-23 — M1b done, 4 tests green."]
    assert not pn.needs_sync(pn.notes.find_project(tmp_path / "projects", work.name), work)


def test_after_a_tick_stop_asks_for_the_handoff_update(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    begin(settings, work)
    tick(work)
    code, message = stop(settings, work)
    assert code == 2 and "handoffs/HANDOFF.md is not updated yet" in message and "2026-10-23 — M2 ticked" in message


def test_after_a_tick_stop_is_quiet_once_the_handoff_is_updated(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    begin(settings, work)
    tick(work)
    handoff(work, LOG.replace("M2 — parse the alarm file\nand write its tests.", "M3 — email the report")
                     .replace("2026-10-22 — M1 ticked, 4 tests green.", "2026-10-23 — M2 ticked, test_parse passes."))
    assert stop(settings, work) == (0, "")


def test_the_tick_text_names_the_handoff(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    begin(settings, work)
    said = hooks.after_edit({"session_id": SESSION, "cwd": str(work), "tool_name": "Edit",
                             "tool_input": {"file_path": str(tick(work))}}, NOW)
    assert "handoffs/HANDOFF.md: under ## Last update" in said and "tracking_log.md" not in said


def test_the_tick_text_keeps_the_handoff_out_of_git(tmp_path):
    """Setup rethink M10: the handoff stays on the laptop (.gitignore), so the tick text no longer adds it to git.
    (Until M10 it was committed like the old tracking_log.md: group 3 review 2026-12-14.)"""
    settings, work = handoff_ticket(tmp_path)
    begin(settings, work)
    said = hooks.after_edit({"session_id": SESSION, "cwd": str(work), "tool_name": "Edit",
                             "tool_input": {"file_path": str(tick(work))}}, NOW)
    commit = said[said.index("git add"):said.index("git commit")]
    assert "HANDOFF" not in commit
    assert "requirements.md, PLAN.md" in commit


def test_the_tick_text_still_commits_an_older_folders_tracking_log(tmp_path):
    """An older folder has only tracking_log.md, and that file was always committed: nothing changes there."""
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path)
    (work / ".git").mkdir()
    (work / "requirements.md").write_text(REQS, encoding="utf-8")
    pn.create(projects, work, "", "", NOW)
    begin(settings, work)
    said = hooks.after_edit({"session_id": SESSION, "cwd": str(work), "tool_name": "Edit",
                             "tool_input": {"file_path": str(tick(work))}}, NOW)
    commit = said[said.index("git add"):said.index("git commit")]
    assert "requirements.md, tracking_log.md, PLAN.md" in commit


def test_a_pending_handoff_pauses_the_next_step(tmp_path):
    settings, work = handoff_ticket(tmp_path, log=LOG.replace("M2 — parse the alarm file\nand write its tests.",
                                                              "PENDING (user, 2026-10-22): waiting for the lab."))
    assert hooks.paused(work)


# ---------- dashboard messages: written = their words are in the handoff ----------

def test_a_message_counts_as_written_only_when_its_words_are_in_the_handoff(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    inbox.add(work, "note", "Dana wants the csv by Friday", NOW)
    said = hooks.dashboard_messages(work, NOW, start=True)
    assert "write each one into handoffs/HANDOFF.md yourself" in said
    handoff(work, LOG + "2026-10-23 — M1b started.\n")                          # another change: not enough
    reminder = hooks.unwritten_check(work, {"session_id": SESSION}, NOW)
    assert reminder.startswith("Not in handoffs/HANDOFF.md yet") and "Dana wants the csv" in reminder
    handoff(work, LOG + "2026-10-23 — Dashboard note: Dana wants the csv by Friday\n")
    assert inbox.not_written(inbox.read_all(work), inbox.log_text(pn.card_file(work))) == []


def test_a_message_handed_again_says_it_is_not_in_the_handoff_yet(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    inbox.add(work, "note", "Dana wants the csv by Friday", NOW)
    hooks.dashboard_messages(work, NOW, start=True)
    again = hooks.dashboard_messages(work, NOW, start=True)
    assert "(told before: not in handoffs/HANDOFF.md yet)" in again
