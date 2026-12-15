"""Milestone 18a: the review guards. No tick with an open finding, no third repair round, no lowered count.

review-notes.md sits beside requirements.md, one "## M<n> (date)" block per milestone (build-milestone SKILL.md,
Step 5). Each guard refuses where gates.json has "new_guards": "on", else it logs WOULD-BLOCK. All repos are fake.
"""

import io
import json
from pathlib import Path

import pytest

import gates

REQUIREMENTS = "# Requirements\n\n- [ ] M1 — the report · Done when: user check — the page\n- [ ] M2 — the export\n"
TICKED = REQUIREMENTS.replace("- [ ] M1", "- [x] M1")


def block(mid="M1", count=0, waiting="none", open_="none"):
    return (f"## {mid} (2026-12-14)\nRepair checks so far: {count}\n\n"
            f"No answer yet (the engineer has not said what to do):\n- {waiting}\n\n"
            f"Open (picked for repair, not past a repair check yet):\n- {open_}\n\n"
            "Left as it is (the engineer's choice):\n- GOOD TO KNOW: the name is long\n")


def notes_text(*blocks):
    return "# Review notes\n\nWhat the code reviews found, and what happened to it.\n\n" + "\n".join(blocks)


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def guards_on(repo):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def setup(repo, notes=None, requirements=REQUIREMENTS, on=True):
    (repo / "requirements.md").write_text(requirements, encoding="utf-8")
    if notes is not None:
        (repo / "review-notes.md").write_text(notes, encoding="utf-8")
    if on:
        guards_on(repo)


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def write_event(repo, name, content):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Write",
            "tool_input": {"file_path": str(repo / name), "content": content}}


def edit_event(repo, name, old, new):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": "Edit",
            "tool_input": {"file_path": str(repo / name), "old_string": old, "new_string": new}}


def reviewer_start(repo, kind="ticket-flow:code-reviewer", tool="Agent"):
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": tool,
            "tool_input": {"subagent_type": kind, "description": "repair check", "prompt": "check the fixes"}}


def transcript_file(repo):
    return repo.parent / "transcript.jsonl"


def say(repo, words, prompt_id, human=True):
    """The user types words: the prompt event, then its transcript row (a person's, or not)."""
    fire({"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(repo), "prompt": words,
          "prompt_id": prompt_id, "transcript_path": str(transcript_file(repo))})
    row = {"type": "user", "promptId": prompt_id, **({"origin": {"kind": "human"}} if human else {})}
    with transcript_file(repo).open("a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")


# ---------- no tick with an open finding ----------

def test_a_tick_is_refused_while_a_finding_waits_for_an_answer(repo, capsys):
    setup(repo, notes_text(block(waiting="MUST FIX: the total is off by one")))

    assert fire(edit_event(repo, "requirements.md", "- [ ] M1", "- [x] M1")) == 2
    err = capsys.readouterr().err
    assert "open-finding" in err and "M1" in err and "review-notes.md" in err
    assert "BLOCKED open-finding" in log_of(repo)


def test_a_tick_is_refused_while_a_finding_is_open(repo):
    setup(repo, notes_text(block(open_="GOOD TO KNOW: the loop reads the file twice")))

    assert fire(write_event(repo, "requirements.md", TICKED)) == 2


def test_a_tick_goes_through_when_both_lists_say_none(repo):
    setup(repo, notes_text(block()))

    fire(edit_event(repo, "requirements.md", "- [ ] M1", "- [x] M1"))

    assert "open-finding" not in log_of(repo)


def test_another_milestones_open_finding_does_not_stop_this_tick(repo):
    setup(repo, notes_text(block(), block("M2", waiting="MUST FIX: no header row")))

    fire(edit_event(repo, "requirements.md", "- [ ] M1", "- [x] M1"))

    assert "open-finding" not in log_of(repo)


def test_no_review_notes_or_no_block_skips_the_tick_guard(repo, tmp_path):
    setup(repo)
    fire(edit_event(repo, "requirements.md", "- [ ] M1", "- [x] M1"))
    assert "open-finding" not in log_of(repo)

    other = notes_text(block("M2", waiting="MUST FIX: no header row"))
    (repo / "review-notes.md").write_text(other, encoding="utf-8")
    fire(edit_event(repo, "requirements.md", "- [ ] M1", "- [x] M1"))
    assert "open-finding" not in log_of(repo)


def test_an_open_finding_only_logs_without_the_switch(repo):
    guards_off(repo)
    setup(repo, notes_text(block(waiting="MUST FIX: the total is off by one")), on=False)

    assert fire(edit_event(repo, "requirements.md", "- [ ] M1", "- [x] M1")) == 0
    assert "WOULD-BLOCK open-finding" in log_of(repo)


# ---------- no third repair round ----------

def test_a_reviewer_start_is_refused_after_two_repair_checks(repo, capsys):
    setup(repo, notes_text(block(count=2, open_="MUST FIX: the total is off by one")))

    assert fire(reviewer_start(repo)) == 2
    err = capsys.readouterr().err
    assert "third-round" in err and "another round" in err and "split the milestone" in err


@pytest.mark.parametrize("tool", ["Agent", "Task"])
def test_both_tool_names_are_caught(repo, tool):
    setup(repo, notes_text(block(count=3)))

    assert fire(reviewer_start(repo, "code-reviewer", tool)) == 2


def test_a_reviewer_start_goes_through_after_one_repair_check(repo):
    setup(repo, notes_text(block(count=1)))

    assert fire(reviewer_start(repo)) == 0
    assert "third-round" not in log_of(repo)


def test_an_agent_that_is_not_a_reviewer_is_not_counted(repo):
    setup(repo, notes_text(block(count=2)))

    assert fire(reviewer_start(repo, "Explore")) == 0


def test_the_count_is_read_from_the_first_open_milestone(repo):
    setup(repo, notes_text(block("M1", count=1), block("M2", count=4)))

    assert fire(reviewer_start(repo)) == 0


def test_another_round_typed_by_the_user_allows_one_more_reviewer(repo):
    setup(repo, notes_text(block(count=2)))
    say(repo, "another round", "p1")

    assert fire(reviewer_start(repo)) == 0
    assert fire(reviewer_start(repo)) == 2


def test_another_round_typed_again_allows_one_more_again(repo):
    setup(repo, notes_text(block(count=2)))
    say(repo, "another round", "p1")
    fire(reviewer_start(repo))
    say(repo, "another round", "p2")

    assert fire(reviewer_start(repo)) == 0


def test_another_round_from_a_row_that_is_not_a_person_does_not_count(repo):
    setup(repo, notes_text(block(count=2)))
    say(repo, "another round", "p1", human=False)

    assert fire(reviewer_start(repo)) == 2


def test_a_third_round_only_logs_without_the_switch(repo):
    guards_off(repo)
    setup(repo, notes_text(block(count=2)), on=False)

    assert fire(reviewer_start(repo)) == 0
    assert "WOULD-BLOCK third-round" in log_of(repo)


# ---------- the count never goes down ----------

def test_lowering_the_repair_count_is_refused(repo, capsys):
    setup(repo, notes_text(block(count=2)))

    assert fire(edit_event(repo, "review-notes.md", "Repair checks so far: 2", "Repair checks so far: 0")) == 2
    assert "repair-count" in capsys.readouterr().err


def test_removing_a_block_that_had_repair_checks_is_refused(repo):
    setup(repo, notes_text(block(count=1)))

    assert fire(write_event(repo, "review-notes.md", notes_text())) == 2


def test_raising_the_repair_count_goes_through(repo):
    setup(repo, notes_text(block(count=1)))

    assert fire(edit_event(repo, "review-notes.md", "Repair checks so far: 1", "Repair checks so far: 2")) == 0
    assert fire(write_event(repo, "review-notes.md", notes_text(block(count=1), block("M2")))) == 0
    assert "repair-count" not in log_of(repo)


def test_a_lowered_count_only_logs_without_the_switch(repo):
    guards_off(repo)
    setup(repo, notes_text(block(count=2)), on=False)

    assert fire(edit_event(repo, "review-notes.md", "Repair checks so far: 2", "Repair checks so far: 1")) == 0
    assert "WOULD-BLOCK repair-count" in log_of(repo)


def test_a_tidy_that_moves_blocks_at_zero_goes_through(repo):
    """plan-milestones TIDY.md step 5: after a new Tidy, M5 becomes M6 in every file, its review block too."""
    setup(repo, notes_text(block("M5"), block("M6")))

    assert fire(write_event(repo, "review-notes.md", notes_text(block("M6"), block("M7")))) == 0
    assert "repair-count" not in log_of(repo)


def test_a_tidy_by_edits_top_to_bottom_with_blocks_at_zero_goes_through(repo):
    """The first Edit leaves two "## M6" headings for a moment."""
    setup(repo, notes_text(block("M5"), block("M6")))

    assert fire(edit_event(repo, "review-notes.md", "## M5 (", "## M6 (")) == 0
    assert "repair-count" not in log_of(repo)


def test_a_tidy_that_moves_a_block_with_repair_checks_is_refused(repo, capsys):
    """Ruling d1 (A): by number and strict. TIDY.md says to stop and ask the engineer first."""
    setup(repo, notes_text(block("M5", count=1), block("M6", count=2)))

    assert fire(write_event(repo, "review-notes.md", notes_text(block("M6", count=1), block("M7", count=2)))) == 2
    assert "ask the user" in capsys.readouterr().err


def test_swapping_two_counts_still_lowers_one(repo):
    setup(repo, notes_text(block("M1", count=2), block("M2", count=1)))

    assert fire(write_event(repo, "review-notes.md", notes_text(block("M1", count=1), block("M2", count=2)))) == 2


def test_lowering_a_count_while_adding_a_block_is_refused(repo):
    setup(repo, notes_text(block("M1", count=2)))

    assert fire(write_event(repo, "review-notes.md", notes_text(block("M1"), block("M2", count=2)))) == 2


def test_renaming_a_block_with_repair_checks_is_refused(repo):
    setup(repo, notes_text(block("M1", count=2)))

    assert fire(edit_event(repo, "review-notes.md", "## M1 (", "## M9 (")) == 2


def test_the_tidy_step_stops_before_moving_a_block_with_repair_checks():
    """Ruling d1: the guard refuses that move, so the skill asks first."""
    tidy = Path(gates.__file__).resolve().parents[2] / "skills" / "plan-milestones" / "TIDY.md"
    text = " ".join(tidy.read_text(encoding="utf-8").split())
    assert "`Repair checks so far` above 0" in text and "stop and ask the engineer" in text
