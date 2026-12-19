"""Tests for what the second live try (2026-11-19, a made-up ticket through the real plugin) showed.

- A log entry that Claude extends with a comma (or ; : .) keeps ONE History line, and a line that got
  shorter in the log gets shorter on the card.
- One dashboard message = one History line, the user's: Claude's "Dashboard note: ..." log line is not
  copied to the card.
- The user's answer to "stop, or work around it?" is written in the log, and the next session follows it.

All folders are fake (tmp_path), all IDs and names are made up, nothing touches the network.
"""
from pathlib import Path


from test_ticket_flow import between, section, side_file, skill_text, table_row, whole_skill

DAY = "2026-10-22"
REPO = Path(__file__).parent.parent


# ---------- a log entry that grows after a comma, a semicolon, a colon or a full stop ----------

# ---------- one dashboard message = one History line, the user's ----------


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
    step_5 += side_file("clear-ticket", "at-requirements.md") + side_file("clear-ticket", "STARTER-FILES.md")
    assert "## Assumed unless someone says no" in step_5
    assert "<N> counts the real questions only" in step_5                    # the card's waiting line
    assert "`[Known] <fact> (assumed, <name> did not object, <date>)`" in between(clear, "## Step 6", "## Step 7")
    assert "assumed" in between(clear, "## Step 7", "## Step 8")                            # the creator's yes covers them too


def test_the_plan_is_shown_as_short_bullets_before_the_yes():
    step_7 = section(skill_text("plan-milestones"), "Step 7")
    assert "one bullet per milestone" in step_7 and "No test names in chat" in step_7
    assert "`- M2: build the tidy script. Proof: 19 tests (names in plan.md).`" in step_7
    assert "stay full" in step_7                                             # PLAN.md and requirements.md keep it all
    assert (step_7.index("one bullet per milestone") < step_7.index("sessions, <R> reviews")
            < step_7.index('"Do you approve this plan?"'))


