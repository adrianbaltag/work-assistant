"""Setup rethink M29: build-milestone. Notes before the tick, the 3 lines from the 5803 retro, flow-feedback.md goes,
and the 3 faults of build-milestone (SH L702-709). Made-up tickets only.

    fault 1: "start the close" (skill) vs "stop" (the hook's tick text): after the LAST milestone both say
             "do part 1 of Closing the ticket, then stop"
    fault 2: the log line after a tick reads `<proof>, <review>` in the skill, the tick text and the stop reminder
    fault 3: a picked-up milestone runs the proof and a repair check again only when a finding is open
"""
import work_repos_hooks as hooks
from test_hooks_handoff import NOW, handoff_ticket
from test_ticket_flow import PLUGIN, between, item, one_line, section, side_file, skill_text, table_row
from test_work_repos_hooks import REQS, SESSION, begin, stop, tick


def repair_check():
    return side_file("build-milestone", "REPAIR-CHECK.md")


def picked_up():
    text = repair_check()
    return text[text.index("**Picked up from an earlier session.**"):]


# ---------- notes before the tick ----------

def test_good_to_know_notes_go_to_the_engineer_before_the_tick_also_with_a_pass():
    step_5 = section(skill_text("build-milestone"), "Step 5")
    notes = one_line(between(step_5, "**Notes before the tick.**", "**Tell the engineer.**"))

    assert "`GOOD TO KNOW`" in notes and "`VERDICT: PASS`" in notes
    assert "before the tick" in notes and "one numbered message" in notes and "wait" in notes
    assert "Step 6 starts only after the answer" in notes


# ---------- the 3 lines from the 5803 retro ----------

def test_a_reopen_asks_is_this_risky_again():
    reopen = one_line(side_file("plan-milestones", "REOPENING.md"))
    fix = reopen[reopen.index("5. **The fix milestone.**"):]

    assert "**Is this risky?**" in fix and "again" in fix
    assert "`RISKY:`" in fix and "`PLAN-CHANGES.md`" in fix          # the engineer decides, by the turned-out-risky row
    assert fix.index("**Is this risky?**") < fix.index("Then propose it")  # asked before the fix milestone is offered


def test_each_finding_starts_with_what_it_is_about():
    tell = one_line(between(section(skill_text("build-milestone"), "Step 5"), "**Tell the engineer.**",
                            "Say which ones hold the tick"))

    assert "first sentence: what it is about, the code, the plan, or the paperwork" in tell


def test_a_does_not_happen_test_is_broken_once_on_purpose_after_the_code():
    step_2 = one_line(section(skill_text("build-milestone"), "Step 2"))

    assert '"does not happen" test' in step_2
    assert "after step 3 break the code on purpose once" in step_2 and "must go red" in step_2
    assert "undo the break" in step_2


# ---------- flow-feedback.md goes: /retro is the one way ----------

def test_flow_feedback_is_gone_everywhere_and_retro_is_named_at_the_close():
    readmes = [(PLUGIN.parent / "README.md").read_text(encoding="utf-8"),
               (PLUGIN / "README.md").read_text(encoding="utf-8")]
    for text in [side_file("build-milestone", "CLOSING.md"), skill_text("build-milestone"), *readmes]:
        assert "flow-feedback" not in text
    close = one_line(side_file("build-milestone", "CLOSING.md").split("**Close the ticket:**")[1])
    assert "`/retro`" in close and close.index("ticket-flow:project-summary") < close.index("`/retro`")


# ---------- fault 1: after the last milestone, part 1 of the close, then stop ----------

def test_the_last_tick_says_do_part_1_of_the_close_then_stop(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    (work / "requirements.md").write_text(REQS.replace("- [ ] M3", "- [x] M3"), encoding="utf-8")
    begin(settings, work)
    said = hooks.after_edit({"session_id": SESSION, "cwd": str(work), "tool_name": "Edit",
                             "tool_input": {"file_path": str(tick(work))}}, NOW)

    last = one_line(said)
    assert 'the last milestone: do part 1 of "Closing the ticket"' in last
    assert "not a milestone" in last and last.index("part 1") < last.index("then STOP")


def test_a_tick_that_is_not_the_last_says_nothing_about_the_close(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    begin(settings, work)
    said = hooks.after_edit({"session_id": SESSION, "cwd": str(work), "tool_name": "Edit",
                             "tool_input": {"file_path": str(tick(work))}}, NOW)

    assert "Closing the ticket" not in said and "then STOP" in said


def test_the_skill_says_the_same_about_the_last_milestone():
    step_6 = one_line(section(skill_text("build-milestone"), "Step 6"))

    assert 'If that was the last milestone, do part 1 of "Closing the ticket" now' in step_6
    assert "not a milestone" in step_6 and "The hook's tick text says the same" in step_6


# ---------- fault 2: one log line shape after a tick ----------

def test_the_stop_reminder_asks_for_the_same_log_line_as_the_skill(tmp_path):
    settings, work = handoff_ticket(tmp_path)
    begin(settings, work)
    tick(work)
    _, message = stop(settings, work)

    assert "`2026-10-23 — M2 ticked, <proof>, <review>`" in message
    assert "`YYYY-MM-DD — M<n> ticked, <proof>, <review>`" in one_line(section(skill_text("build-milestone"), "Step 6"))
    assert "ticked, <proof>, <review>" in hooks.TICKED


# ---------- fault 3: a picked-up milestone runs proof + repair check only when a finding is open ----------

def test_a_picked_up_milestone_with_nothing_open_goes_to_the_tick_with_no_repair_check():
    settled = one_line(item(picked_up(), "2. "))

    assert '"Open" says `none`' in settled and "No new proof and no repair check" in settled
    assert "Step 6" in settled and "fresh proof" in settled             # Step 6 runs the suite once for the tick
    step_6 = one_line(section(skill_text("build-milestone"), "Step 6"))
    assert "this session never ran Step 3 (a picked-up milestone with nothing open)" in step_6


def test_a_picked_up_milestone_with_an_open_finding_gets_the_proof_and_a_repair_check():
    repair = one_line(item(picked_up(), "3. "))
    check = one_line(item(picked_up(), "4. "))

    assert 'A finding is under "Open"' in repair and "repair it now, test first" in repair
    assert "whole proof again" in check and "repair check" in check
    assert check.index("whole proof again") < check.index("run a repair check")


def test_step_0_sends_a_reviewed_milestone_to_the_pick_up_before_any_proof():
    row = table_row(section(skill_text("build-milestone"), "Step 0"), "The first open milestone is already built")

    assert row.index("Picked up from an earlier session") < row.index("whole proof again")
    assert "It says when the proof runs again" in row

