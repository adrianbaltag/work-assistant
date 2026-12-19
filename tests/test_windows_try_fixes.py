"""Tests for what the Windows live try showed (2026-11-20, a made-up ticket through the real plugin).

1 + 2. No way round the gate: Claude never offers "write it anyway", and never writes the stopped file
       another way (a shell command). Said at session start, in the stop message and in the rule block.
3.     A user check needs the engineer's own words: output that lands in the chat (a `!` command, a paste)
       is shown, not checked.
4.     An older folder (started before ticket-flow) is asked everything in ONE message, with one answer.
       The hook and the skills use the same questions.

All folders are fake (tmp_path), all IDs and names are made up, nothing touches the network.
"""
import pytest

from test_ticket_flow import one_line, section, skill_text, table_row

CREATOR = "Did the creator confirm what this ticket is about?"
BUT = 'Did they add any "but" or extra wish?'
NAME = "What is the creator's name?"
APPROVE = "Do you approve these milestones as the plan?"


# ---------- finding 3: output in the chat is shown, not checked ----------

def test_output_in_the_chat_does_not_pass_a_user_check_by_itself():
    """On Windows a `!` command's output passed the check: the engineer never said what they saw."""
    step_3 = one_line(section(skill_text("build-milestone"), "Step 3"))
    check = step_3[step_3.index("**A user check.**"):step_3.index("These are not proof:")]
    not_proof = step_3[step_3.index("These are not proof:"):]

    assert "`!`" in check and "pasted" in check
    assert "shown, not checked" in check
    assert "still ask the open question" in check and "their own words" in check
    assert "`!`" in not_proof and "shown, not checked" in not_proof


# ---------- finding 4: an older folder is asked everything in ONE message ----------


def test_clear_ticket_asks_an_old_ticket_the_same_questions_in_one_message():
    """Before: the hook said "both questions", the skill asked one, then two more in a row."""
    row = table_row(section(skill_text("clear-ticket"), "Step 0"), "Real content but no Status line")

    assert "Ask once, in ONE message" in row and "one answer" in row
    for question in (CREATOR, BUT, NAME, APPROVE):
        assert question in row
    assert "price" in row and "ticket-flow:plan-milestones" in row
    assert "do not ask any of them a second time" in row
    assert '`Asked about a "but":`' in row                       # the proof says the "but" was asked: it was
    assert "Step 8" in row and "CONFIRMED" in row


def test_plan_milestones_does_not_ask_an_old_ticket_for_its_approval_twice():
    row = table_row(section(skill_text("plan-milestones"), "Step 0"), "Milestone lines from before this skill")

    assert "ONE message" in row and "do not ask it a second time" in row
    assert row.index("price") < row.index(f'"{APPROVE}"')        # the price still comes first


# ---------- review round 1, 2026-11-20: the tests below failed before their fix ----------


@pytest.mark.parametrize("name", ["clear-ticket", "plan-milestones"])
def test_the_one_question_rule_makes_room_for_the_one_message(name):
    """Else Claude settles the clash by splitting the questions again: what finding 4 was about."""
    rules = one_line(section(skill_text(name), "Rules for the whole skill"))

    assert "Ask ONE question per message, then wait" in rules
    assert "unless a step says ONE message" in rules


def test_the_common_mistake_is_about_the_engineers_four_questions_only():
    mistakes = section(skill_text("clear-ticket"), "Common mistakes")

    assert "| Asking all four questions in one message |" not in mistakes     # Step 0 asks four in one, on purpose
    assert "Step 2" in table_row(mistakes, "Asking the four questions of Step 2 in one message")


