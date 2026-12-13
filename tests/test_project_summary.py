"""ticket-flow 0.2.6: the Stop hook reminds Claude to write the project summary of a closed ticket.

Plan: handoffs/plan-plugin-0.2.6-project-summary-20261206.md ("Hook"). Folders are fake (tmp_path), all text made up.
"""
import json
import os
import shutil
from datetime import timedelta

import pytest

import notes
import work_repos_hooks as hooks
from test_work_repos_hooks import NOW, REQS, begin, notepad, stop, ticket

pytestmark = pytest.mark.real_brain      # session start makes the starter brain (conftest)

CLOSED = REQS + "\n## Closed (2026-10-20): done, creator said yes\n"


def closed_ticket(tmp_path):
    """A closed ticket whose session has started (the notepad is written, the starter brain is made)."""
    settings, work = ticket(tmp_path, reqs=CLOSED)
    begin(settings, work)
    return settings, work


def test_a_closed_ticket_without_a_summary_page_gets_a_reminder(tmp_path):
    settings, work = closed_ticket(tmp_path)
    code, message = stop(settings, work)
    assert code == 2
    assert "ticket-flow:project-summary" in message and "completed_projects/DEMO-42.md" in message


def summary_page(work):
    page = work.parent.parent / "_2nd_brain" / "completed_projects" / f"{work.name}.md"
    page.write_text("# DEMO-42 report mover\n", encoding="utf-8")
    return page


def test_a_closed_ticket_with_its_summary_page_is_quiet(tmp_path):
    settings, work = closed_ticket(tmp_path)
    summary_page(work)
    assert stop(settings, work) == (0, "")


def draft(work, name, minutes_old):
    """A summary draft in the brain's .drafts folder, last changed minutes_old minutes before NOW."""
    drafts = work.parent.parent / "_2nd_brain" / ".drafts"
    drafts.mkdir(exist_ok=True)
    file = drafts / f"{name}.md"
    file.write_text(f"# {name} made-up draft\n", encoding="utf-8")
    then = (NOW - timedelta(minutes=minutes_old)).timestamp()
    os.utime(file, (then, then))
    return file


def test_no_reminder_while_the_summary_is_being_written(tmp_path):
    """0.2.8: the draft is there while the two checker agents run; Claude waiting for them ends the turn."""
    settings, work = closed_ticket(tmp_path)
    file = draft(work, work.name, minutes_old=59)
    assert stop(settings, work) == (0, "")
    file.unlink()                                       # draft gone and still no page: the next reply reminds
    assert stop(settings, work)[0] == 2


def test_a_draft_left_over_an_hour_does_not_quiet_the_reminder(tmp_path):
    """0.2.8 review: Esc or a closed window leaves the draft behind; the reminder must come back."""
    settings, work = closed_ticket(tmp_path)
    draft(work, work.name, minutes_old=61)
    assert stop(settings, work)[0] == 2


def test_another_tickets_draft_does_not_quiet_the_reminder(tmp_path):
    settings, work = closed_ticket(tmp_path)
    draft(work, "DEMO-7", minutes_old=1)
    assert stop(settings, work)[0] == 2


def test_the_reminder_comes_once_per_session_and_again_in_the_next_one(tmp_path):
    """Old closed tickets remind too, every visit until the page exists (decided 2026-12-06, grill answer 3)."""
    settings, work = closed_ticket(tmp_path)
    assert stop(settings, work)[0] == 2
    assert stop(settings, work) == (0, "")              # a later reply, same session: not held up again
    begin(settings, work, session="demo-session-2")
    code, message = hooks.stop({"cwd": str(work), "session_id": "demo-session-2"}, settings, NOW)
    assert code == 2 and "ticket-flow:project-summary" in message


def test_no_second_brain_means_no_reminder(tmp_path):
    """The brain could not be made (session start already said why): the summary has nowhere to go."""
    settings, work = closed_ticket(tmp_path)
    shutil.rmtree(work.parent.parent / "_2nd_brain")
    assert stop(settings, work) == (0, "")


def test_a_ticket_closed_during_this_session_gets_the_reminder(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    assert stop(settings, work) == (0, "")              # still open: nothing to summarise
    (work / "requirements.md").write_text(CLOSED, encoding="utf-8")
    assert stop(settings, work)[0] == 2


def test_a_reopened_ticket_gets_no_reminder(tmp_path):
    settings, work = ticket(tmp_path, reqs=CLOSED + "\n## Reopened (2026-10-22): the report is late\n")
    begin(settings, work)
    assert stop(settings, work) == (0, "")


def test_no_notepad_means_no_reminder(tmp_path):
    settings, work = closed_ticket(tmp_path)
    notepad(work).unlink()
    assert stop(settings, work) == (0, "")


def test_a_notepad_from_before_0_2_6_still_works(tmp_path):
    settings, work = closed_ticket(tmp_path)
    notepad(work).write_text(json.dumps({"ticked": ["M1"], "told": [], "log_asked": []}), encoding="utf-8")
    assert stop(settings, work)[0] == 2
    assert stop(settings, work) == (0, "")


def test_after_stop_was_blocked_once_the_reminder_waits_for_the_next_reply(tmp_path):
    settings, work = closed_ticket(tmp_path)
    assert stop(settings, work, active=True) == (0, "")
    assert stop(settings, work)[0] == 2                 # not marked as asked while it could not be said


# -- review round 1 (2026-12-06) --

def test_a_notepad_that_cannot_be_written_skips_the_summary_reminder_and_keeps_the_others(tmp_path, monkeypatch, capsys):
    """Locked or read-only notepad: the reminder could not be remembered, so it would block every reply. Skip it,
    say why on stderr, and let the other checks' reminders through (here: the card is missing)."""
    settings, work = closed_ticket(tmp_path)
    shutil.rmtree(notes.find_project(settings["projects_folder"], work.name))

    def locked(file, data):
        raise PermissionError(13, "Permission denied", str(file))
    monkeypatch.setattr(hooks, "write_notepad", locked)
    code, message = stop(settings, work)
    assert code == 2 and "create DEMO-42" in message
    assert "ticket-flow:project-summary" not in message
    assert "project summary reminder skipped" in capsys.readouterr().err
