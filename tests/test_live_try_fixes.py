"""Tests for what the second live try (2026-11-19, a made-up ticket through the real plugin) showed.

- A log entry that Claude extends with a comma (or ; : .) keeps ONE History line, and a line that got
  shorter in the log gets shorter on the card.
- One dashboard message = one History line, the user's: Claude's "Dashboard note: ..." log line is not
  copied to the card.
- The user's answer to "stop, or work around it?" is written in the log, and the next session follows it.

All folders are fake (tmp_path), all IDs and names are made up, nothing touches the network.
"""
from pathlib import Path

import pytest

import notes
import project_note as pn
from test_project_note import NOW, history_of, projects, work_project
from test_review_fixes import claude_lines, log_text, write_log
from test_ticket_flow import between, section, side_file, skill_text, table_row, whole_skill

DAY = "2026-10-22"
REPO = Path(__file__).parent.parent


def synced_card(tmp_path, last):
    """A work folder whose log has this text under ## Last update, and its card after one sync."""
    work = work_project(tmp_path, log=log_text(last))
    card = notes.new_project(projects(tmp_path), "DEMO-42")
    pn.sync(projects(tmp_path), work, NOW)
    return work, card


def sync(tmp_path, work):
    pn.sync(projects(tmp_path), work, NOW)


# ---------- a log entry that grows after a comma, a semicolon, a colon or a full stop ----------

@pytest.mark.parametrize("mark", [",", ";", ":", "."])
def test_an_entry_that_grows_after_a_punctuation_mark_keeps_one_history_line(tmp_path, mark):
    work, card = synced_card(tmp_path, f"{DAY} — M2 ticked")
    write_log(work, f"{DAY} — M2 ticked{mark} 19 tests green")
    sync(tmp_path, work)
    assert claude_lines(card) == [f"M2 ticked{mark} 19 tests green"]
    sync(tmp_path, work)                                             # and never twice
    assert claude_lines(card) == [f"M2 ticked{mark} 19 tests green"]


def test_an_entry_that_gets_shorter_in_the_log_gets_shorter_on_the_card(tmp_path):
    work, card = synced_card(tmp_path, f"{DAY} — M2 ticked, 19 tests green")
    write_log(work, f"{DAY} — M2 ticked")
    sync(tmp_path, work)
    assert claude_lines(card) == ["M2 ticked"]


def test_a_shorter_word_is_not_a_shrunk_entry(tmp_path):
    work, card = synced_card(tmp_path, f"{DAY} — M20 ticked")
    write_log(work, f"{DAY} — M2")
    sync(tmp_path, work)
    assert sorted(claude_lines(card)) == ["M2", "M20 ticked"]


def test_two_entries_in_the_log_where_one_starts_like_the_other_stay_two_lines(tmp_path):
    work, card = synced_card(tmp_path, f"{DAY} — M2 ticked")
    write_log(work, f"{DAY} — M2 ticked\n{DAY} — M2 ticked, again after the review fix")
    sync(tmp_path, work)
    assert sorted(claude_lines(card)) == ["M2 ticked", "M2 ticked, again after the review fix"]
    sync(tmp_path, work)
    assert sorted(claude_lines(card)) == ["M2 ticked", "M2 ticked, again after the review fix"]


def test_the_longer_entry_first_and_the_shorter_one_added_stay_two_lines(tmp_path):
    work, card = synced_card(tmp_path, f"{DAY} — M2 ticked, again after the review fix")
    write_log(work, f"{DAY} — M2 ticked, again after the review fix\n{DAY} — M2 ticked")
    sync(tmp_path, work)
    assert sorted(claude_lines(card)) == ["M2 ticked", "M2 ticked, again after the review fix"]


def test_a_changed_entry_never_touches_another_day_or_a_line_you_typed(tmp_path):
    work = work_project(tmp_path, log=log_text(f"{DAY} — M2 ticked"))
    card = notes.new_project(projects(tmp_path), "DEMO-42")
    note = card / "note.md"
    text = notes.add_history(note.read_text(encoding="utf-8"), "M2 ticked, by hand", DAY, who="you")
    text = notes.add_history(text, "M2 ticked, the day before", "2026-10-21", who=pn.WHO)
    note.write_text(text, encoding="utf-8")
    sync(tmp_path, work)                                             # shorter than both: neither is replaced
    write_log(work, f"{DAY} — M2 ticked, by hand, and more")
    sync(tmp_path, work)                                             # longer than your line: yours stays
    lines = [(h["date"], h["who"], h["text"]) for h in history_of(card)]
    assert (DAY, "you", "M2 ticked, by hand") in lines
    assert ("2026-10-21", pn.WHO, "M2 ticked, the day before") in lines
    assert (DAY, pn.WHO, "M2 ticked, by hand, and more") in lines


# ---------- one dashboard message = one History line, the user's ----------


@pytest.mark.parametrize("said", ["Answered the Dashboard note: Friday is fine",
                                  "Dashboard unblocked the export page", "Dashboard notes are now sorted by day"])
def test_a_line_that_only_looks_like_a_dashboard_message_is_copied(tmp_path, said):
    _, card = synced_card(tmp_path, f"{DAY} — {said}")
    assert claude_lines(card) == [said]


# ---------- wording: the page hint, and the three skills ----------

def test_the_hint_says_the_message_goes_into_the_handoffs_last_update():
    card_js = (REPO / "static" / "card.js").read_text(encoding="utf-8")
    assert "Goes into the handoff's Last update." in card_js
    assert "Goes into the History" not in card_js


def test_clear_ticket_asks_real_questions_only_where_a_wrong_guess_costs():
    step_4 = section(skill_text("clear-ticket"), "Step 4")
    assert "does harm or changes what is built" in step_4
    assert '"I will assume these unless you say no:"' in step_4
    assert "the creator and the senior colleague" in step_4                  # both get the two kinds
    call = between(step_4, "more than about seven", "\n")
    assert "real questions" in call                                         # the assume list does not count


def test_clear_ticket_no_longer_says_every_guess_is_a_question():
    clear = skill_text("clear-ticket")
    assert "Both must turn into a question" not in whole_skill("clear-ticket")
    assert "It becomes a question" not in table_row(clear, "Treating a Guess as settled")
    assert "assume list" in table_row(clear, "Treating a Guess as settled")
    assert "real question or on an assume list" in section(clear, "Step 4")  # the check before going on


def test_an_assumption_has_a_place_in_the_file_and_a_label_once_left_alone():
    clear = skill_text("clear-ticket")
    step_5 = between(clear, "## Step 5", "## Step 6")           # not section(): the layout has `## ` lines of its own
    assert "`at-requirements.md`" in step_5                      # since M16 the layout sits there, handed by a hook
    step_5 += side_file("clear-ticket", "at-requirements.md")
    assert "## Assumed unless someone says no" in step_5
    assert "<N> counts the real questions only" in step_5                    # the card's waiting line
    assert "`[Known] <fact> (assumed, <name> did not object, <date>)`" in between(clear, "## Step 6", "## Step 7")
    assert "assumed" in between(clear, "## Step 7", "## Step 8")                            # the creator's yes covers them too


def test_the_plan_is_shown_as_short_bullets_before_the_yes():
    step_7 = section(skill_text("plan-milestones"), "Step 7")
    assert "one bullet per milestone" in step_7 and "No test names in chat" in step_7
    assert "`- M2: build the tidy script. Proof: 19 tests (names in PLAN.md).`" in step_7
    assert "stay full" in step_7                                             # PLAN.md and requirements.md keep it all
    assert (step_7.index("one bullet per milestone") < step_7.index("sessions, <R> reviews")
            < step_7.index('"Do you approve this plan?"'))


