"""The ticket-flow plugin's skill and agent files: the parts that other code, or another skill, depends on.

Skills are instructions, not code, so most of their wording is checked by a live try. These tests only
guard the few lines that must stay exact: the milestone lines the dashboard reads, the words one skill
writes and the next one looks for, and the reviewer staying read-only.
"""
import re
import subprocess
import sys
from pathlib import Path

import pytest

import brain_projects as bp

PLUGIN = Path(__file__).resolve().parent.parent / "ticket-flow"
SKILLS = ["clear-ticket", "plan-milestones", "build-milestone"]


def skill_text(name):
    return (PLUGIN / "skills" / name / "SKILL.md").read_text(encoding="utf-8")


def side_files(name):
    """The .md files next to a skill's SKILL.md: text only some runs need, opened through a pointer line."""
    return sorted(path for path in (PLUGIN / "skills" / name).glob("*.md") if path.name != "SKILL.md")


def side_file(name, file_name):
    return (PLUGIN / "skills" / name / file_name).read_text(encoding="utf-8")


def whole_skill(name):
    """SKILL.md and every side file next to it: for checks that a word is in none of them."""
    return skill_text(name) + "".join(path.read_text(encoding="utf-8") for path in side_files(name))


def front_matter(text):
    """The `key: value` lines between the first two `---` lines, as a dict, plus the body below them."""
    _, head, body = text.split("---\n", 2)
    fields = {}
    for line in head.splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields, body


def milestone_example(text):
    """The first fenced example in a skill that holds a `## Milestones` heading."""
    for block in re.findall(r"```markdown\n(.*?)```", text, flags=re.S):
        if "## Milestones" in block:
            return block
    raise AssertionError("no fenced example with a '## Milestones' heading")


@pytest.mark.parametrize("name", SKILLS)
def test_skill_file_keeps_inside_the_claude_code_limits(name):
    fields, body = front_matter(skill_text(name))

    assert fields["name"] == name                      # the folder name is how the skill is called
    assert 0 < len(fields["description"]) <= 1024      # longer descriptions are cut off
    assert len(body.splitlines()) < 500


def test_the_dashboard_can_read_the_milestone_example_in_plan_milestones():
    example = milestone_example(skill_text("plan-milestones"))

    names = bp.milestone_names(example)
    ticked = bp.read_milestones(example)

    assert list(names) == ["M1", "M2", "M3"]                     # was M1-M4 until 2026-11-16: see "earn its place" below
    assert names["M1"] == "look at one real export file"
    assert all(names.values())                                   # every milestone has a short name for the card
    assert not any("Done when" in name for name in names.values())
    assert not any(ticked.values())                              # a new plan starts with nothing ticked


def test_the_milestone_template_line_is_not_taken_for_a_real_milestone():
    template = "- [ ] M1 — <what it delivers> · Done when: <proof>"

    assert template in skill_text("plan-milestones")
    assert bp.read_milestones(template) == {}


@pytest.mark.parametrize("name", SKILLS)
def test_every_skill_uses_the_same_words_for_the_creators_yes(name):
    assert "CONFIRMED BY CREATOR" in skill_text(name)            # clear-ticket writes it, the other two check it


@pytest.mark.parametrize("name", ["plan-milestones", "build-milestone"])
def test_planning_and_building_use_the_same_words_for_an_approved_plan(name):
    assert "Plan approved by" in skill_text(name)                # plan-milestones writes it, build-milestone checks it


def test_build_milestone_starts_the_plugins_own_reviewer():
    assert "ticket-flow:code-reviewer" in skill_text("build-milestone")


def test_the_reviewer_can_only_read():
    fields, body = front_matter((PLUGIN / "agents" / "code-reviewer.md").read_text(encoding="utf-8"))

    assert fields["name"] == "code-reviewer"
    assert fields["tools"] == "Read, Grep, Glob"                 # no Edit, Write or Bash: it can never fix or run
    assert "VERDICT: PASS" in body and "VERDICT: FIX" in body


def test_the_two_agents_that_judge_run_on_opus_and_the_reader_does_not():
    # 2026-12-20, Adrian: "reviews on opus". Before (2026-11-15): no model line, the session's model. The Mac's
    # subagents default to Sonnet since 12/17, so a review with no model line ran on Sonnet there.
    model = {name: front_matter((PLUGIN / "agents" / f"{name}.md").read_text(encoding="utf-8"))[0].get("model")
             for name in ("code-reviewer", "summary-checker", "summary-reader")}

    assert model == {"code-reviewer": "opus", "summary-checker": "opus", "summary-reader": None}


# ---------- review findings, 2026-11-15: each test below failed before its fix ----------

def section(text, heading):
    """The text of one `## ` section of a skill, from its heading to the next `## ` heading.

    A `## ` line inside a ``` example block (a requirements.md or tracking_log.md example) does not end it.
    """
    start = text.index("\n## " + heading)
    line_start = text.index("\n", start + 1) + 1        # the line after the heading
    fenced = False
    for line in text[line_start:].splitlines(keepends=True):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        elif line.startswith("## ") and not fenced:
            return text[start:line_start - 1]
        line_start += len(line)
    return text[start:]


def table_row(text, starts_with):
    """The one table row of a skill whose first cell starts with these words."""
    rows = [line for line in text.splitlines() if line.startswith("| " + starts_with)]
    assert len(rows) == 1, f"expected one table row starting with {starts_with!r}, found {len(rows)}"
    return rows[0]


def test_build_milestone_knows_a_closed_ticket_and_a_result_that_waits_for_the_creator():
    """All milestones ticked is three different moments: closed, waiting for the reply, or nothing sent yet."""
    step_0 = section(skill_text("build-milestone"), "Step 0")

    closed = step_0.index("`## Closed`")
    waiting = step_0.index("to confirm the result")
    nothing_sent = step_0.index("| Every milestone is ticked |")

    assert closed < waiting < nothing_sent          # "take the first row that fits": the special cases come first
    assert "Part 2" in table_row(step_0, "Every milestone is ticked, and")
    assert "Part 1" in table_row(step_0, "Every milestone is ticked |")


def test_a_result_the_creator_did_not_accept_takes_the_ticket_out_of_waiting():
    """Else the card keeps saying "waiting for the creator" while the missing milestone is built."""
    row = table_row(side_file("build-milestone", "CLOSING.md"), '"It does not do X", and X is in the contract')

    assert "PENDING" in row                          # the waiting line comes out of tracking_log.md
    assert "`## Now working on`" in row              # and the new milestone takes its place
    # (until 2026-11-15 this row also set the Phase line back to 3-Build: the Phase line is gone, see below)


@pytest.mark.parametrize("name", SKILLS)
def test_no_skill_commits_files_nobody_looked_at(name):
    """`git add .` would commit data files and logins that were kept out of the review on purpose."""
    assert "git add ." not in whole_skill(name)


def between(text, start, end):
    """The text from one marker up to the next one."""
    begin = text.index(start)
    return text[begin:text.index(end, begin + len(start))]


def test_the_checks_before_building_are_only_for_an_open_milestone():
    """Else a ticket that waits for the creator's reply gets its waiting line "fixed" away."""
    step_0 = section(skill_text("build-milestone"), "Step 0")

    last_table_row = step_0.index("| There is an open milestone |")
    only_then = step_0.index("Only when you took the last row")
    first_check = step_0.index("**Leftover changes.**")

    assert last_table_row < only_then < first_check


def test_an_edit_of_the_notes_outside_a_milestone_makes_no_repo_commit():
    """Redesign M5: the notes are brain pages, so a new milestone or a plan change leaves the repo alone."""
    closing = side_file("build-milestone", "CLOSING.md")

    assert "git commit" not in table_row(closing, '"It does not do X", and X is in the contract')
    changes = side_file("plan-milestones", "PLAN-CHANGES.md")
    assert "git commit" not in changes and "no commit" in changes


@pytest.mark.parametrize("name", [".gitignore", "CLAUDE.md"])
def test_the_plan_commit_takes_the_files_the_first_skill_made(name):
    """clear-ticket writes these and commits nothing. Left out, the first build session stops on them."""
    commit_step = between(section(skill_text("plan-milestones"), "Step 7"), "2. If the repo has `.git`", "3. In `handoff.md`")   # M6b: the commit comes before the dated line

    assert "git status" in commit_step               # it looks at what is new or changed, it does not guess
    assert f"`{name}`" in commit_step


def test_a_milestone_that_is_built_but_not_reviewed_is_not_built_again():
    """Else the next session starts the finished milestone again from its first test."""
    build = skill_text("build-milestone")
    step_0 = section(build, "Step 0")

    row = table_row(step_0, "The first open milestone is already built")

    assert step_0.index(row) < step_0.index("| There is an open milestone |")     # first row that fits wins
    assert "waiting for review" in row and "Step 4" in row
    assert "waiting for review" in section(build, "Step 4")                       # the line that row looks for...
    assert "waiting for review" in section(build, "Step 5")                       # ...is written at both stops


def test_the_pasted_ticket_clear_ticket_writes_is_the_part_the_dashboard_never_reads():
    """Redesign M5: requirements.md is a brain page; its pasted ticket sits under TICKET_HEADING, at the end, so
    brain_projects never takes the creator's text for a milestone line."""
    text = skill_text("clear-ticket")
    layout = next(block for block in re.findall(r"```markdown\n(.*?)```", text, flags=re.S)
                  if bp.TICKET_HEADING in block)
    assert "<the pasted text, unchanged>" in layout
    headings = [line.strip() for line in layout.splitlines() if line.strip().startswith("## ")]
    assert headings[-1] == bp.TICKET_HEADING                     # the last part: nothing of ours comes after it


# ---------- the 2 findings left open on 2026-11-15: a milestone that waits for its review ----------

REVIEW_FILES = "`.claude/review-files.txt`"


def test_a_milestone_picked_up_again_is_proved_again_before_its_review():
    """Else a suite that fails by now, or a user check nobody repeated, goes to the reviewer as "proved"."""
    row = table_row(section(skill_text("build-milestone"), "Step 0"), "The first open milestone is already built")

    assert "Step 3" in row and "user check" in row
    assert row.index("Step 3") < row.index("Step 4")             # the proof first, then the review


def test_without_git_the_list_of_changed_files_is_kept_for_a_later_session():
    """Else a session that picks the milestone up changed nothing itself, and its reviewer gets no files."""
    build = skill_text("build-milestone")
    no_git = between(section(build, "Step 4"), "Without `.git`", "2. **Start a fresh")

    assert REVIEW_FILES in no_git                                # saved in a file, not kept in the session's head
    assert REVIEW_FILES in table_row(build, "The first open milestone is already built")
    assert REVIEW_FILES in repair_check_text()              # a fix round brings the list up to date
    assert REVIEW_FILES in section(side_file("build-milestone", "at-tick.md"), "Step 6")              # taken away at the tick: the next milestone starts clean


# ---------- 2026-11-15, the hooks move into the plugin: the skills and the hooks must use the same words ----------

@pytest.mark.parametrize("name", SKILLS)
def test_no_skill_keeps_a_phase_line_up_to_date(name):
    """The Phase line is gone (decided 2026-11-15): the hooks read the next step from the ticket's files."""
    assert "Phase" not in whole_skill(name)


def fenced(text, holds):
    """The first fenced markdown example in a skill that holds these words."""
    return next(block for block in re.findall(r"```markdown\n(.*?)```", text, flags=re.S) if holds in block)


def ticket_with(tmp_path, requirements):
    work = work_project(tmp_path)
    (work / "requirements.md").write_text(requirements, encoding="utf-8")
    return work


def test_a_ticket_planned_before_the_plugin_gets_its_approval_line_without_a_new_plan():
    """Else an old ticket in the middle of its milestones is stopped by the gate with no skill to open it."""
    step_0 = section(skill_text("plan-milestones"), "Step 0")
    row = table_row(step_0, "Milestone lines from before this skill")

    assert "Plan approved by" in row and "Ask once" in row and "nothing else" in row
    assert step_0.index(row) < step_0.index("| Milestone lines, but no `Plan approved by` line")    # first row that fits
    old_ticket = table_row(section(skill_text("clear-ticket"), "Step 0"), "Real content but no Status line")
    assert "Ask once" in old_ticket and "CONFIRMED" in old_ticket


# ---------- the card: "waiting for the creator" needs no new button, the PENDING line already shows ----------

def pending_lines():
    """Every `PENDING (creator, ...)` line the skills tell Claude to write, filled in with made-up words."""
    clear, build = skill_text("clear-ticket"), skill_text("build-milestone") + side_file("build-milestone", "CLOSING.md")
    templates = re.findall(r"`(PENDING \(creator, YYYY-MM-DD\): [^`]+)`", clear + build)
    assert len(templates) == 2                                   # waiting for answers, waiting for the result
    confirm = re.search(r"`(waiting for <name> to confirm the real issue\.)`", clear).group(1)
    templates.append("PENDING (creator, YYYY-MM-DD): " + confirm)
    return [t.replace("YYYY-MM-DD", "2026-11-15").replace("<name>", "Maria").replace("<N>", "3") for t in templates]


def test_every_waiting_line_the_skills_write_shows_on_the_dashboard_as_pending_with_its_reason():
    """Redesign M5: the dashboard reads `## Now working on` of the brain's handoff.md (brain_projects.status_from)."""
    lines = pending_lines()
    assert [bp.status_from(line) for line in lines] == [
        ("pending", "waiting for Maria to answer 3 questions."),
        ("pending", "waiting for Maria to confirm the result."),
        ("pending", "waiting for Maria to confirm the real issue."),
    ]


def test_after_the_creators_yes_the_project_is_active_again():
    after_yes = "Plan the milestones"
    assert f"`{after_yes}`" in skill_text("clear-ticket")
    assert bp.status_from(after_yes) == ("active", "")


# ---------- decided 2026-11-16: a review that settles (two lists, repair checks, review-notes.md) ----------
# A live try never settled: every later review read everything again, and every doubt blocked the tick.

def reviewer_text():
    return front_matter((PLUGIN / "agents" / "code-reviewer.md").read_text(encoding="utf-8"))[1]


def line_starting(text, starts_with):
    """The one line of a file that starts with these words."""
    lines = [line for line in text.splitlines() if line.startswith(starts_with)]
    assert len(lines) == 1, f"expected one line starting with {starts_with!r}, found {len(lines)}"
    return lines[0]


REASONS = ["`wrong result`", "`broken promise`", "`live system`", "`secret`"]


def test_the_reviewer_sorts_every_finding_into_one_of_two_lists():
    """Only "must fix" blocks the tick. A review with nothing but "good to know" notes passes."""
    lists = section(reviewer_text(), "The two lists")
    writes = section(reviewer_text(), "What you write")

    assert "**Must fix**" in lists and "**Good to know**" in lists
    for reason in REASONS:                                       # wrong result, broken promise, live system, a secret
        assert reason in lists
    for heading in ("\nMUST FIX\n", "\nGOOD TO KNOW\n"):         # each list under its own heading, never mixed
        assert heading in writes
    assert "MUST FIX" in line_starting(writes, "- `VERDICT: FIX`")
    assert "GOOD TO KNOW" in line_starting(writes, "- `VERDICT: PASS`")      # notes alone do not stop the milestone


def test_a_must_fix_names_the_real_case_and_one_of_the_four_reasons():
    """Replaces "not sure, so report it": a doubt with no real case is a note, it never blocks."""
    reviewer = reviewer_text()
    lists = section(reviewer, "The two lists")

    assert "With THIS input, THIS wrong thing happens" in lists
    assert "A finding goes here only when it has both of these" in lists    # the real case AND a reason
    assert "- One of four reasons:" in lists
    assert "If you are not sure something is a bug, report it" not in reviewer
    assert "not sure" in line_starting(lists, "**Good to know**")           # the doubt has a place: the second list


def test_the_reviewer_reads_the_risk_from_the_risky_line_and_from_the_code():
    """The line clear-ticket writes, and what the code really does. Nobody is asked a new question."""
    risk = section(reviewer_text(), "How risky is the job")
    risky_line = "`RISKY: <what it changes>`"

    assert risky_line in skill_text("clear-ticket")              # clear-ticket writes it...
    assert risky_line in risk and "`requirements.md`" in risk    # ...and the reviewer reads it
    assert "What the code does" in risk
    assert "Ask nobody" in risk
    no_line = line_starting(risk, "If the code changes something live")
    assert "no `RISKY:` line" in no_line and '"must fix"' in no_line
    step_4 = section(skill_text("build-milestone"), "Step 4")
    assert "`RISKY:`" in step_4 and "Do not ask the engineer" in step_4     # the skill adds no question either


def test_the_same_weak_spot_is_sorted_by_the_risk_of_the_job():
    """A skipped row is a note in a job that only reads, and blocks in a job that changes a live system."""
    lists = section(reviewer_text(), "The two lists")

    assert "Good to know" in line_starting(lists, "- The job only reads")
    risky = line_starting(lists, "- The job is risky")
    assert "Must fix" in risky and "`live system`" in risky
    assert "contract" in line_starting(lists, "- The job only reads")       # unless the creator was promised otherwise


def test_the_bug_and_design_labels_are_gone_from_the_plugins_reviewer():
    """A doubt about the approach starts with "Approach:" and is sorted like any other finding."""
    reviewer, build = reviewer_text(), skill_text("build-milestone")

    assert not re.search(r"\b(BUG|DESIGN)\b", reviewer)
    assert "`Approach:`" in reviewer and "like any other finding" in reviewer
    for step in ("Step 4", "Step 5", "Step 6"):
        assert not re.search(r"\b(BUG|DESIGN)\b", section(build, step))
    assert "`Approach:`" in section(build, "Step 5")


def test_only_the_first_review_is_full_and_later_ones_check_the_repairs():
    """Else every review reads everything again at full strictness, and the review never settles."""
    reviewer = reviewer_text()
    check = section(reviewer, "A repair check")
    step_4, repairs = section(skill_text("build-milestone"), "Step 4"), repair_check_text()

    assert "Then review the rest of the changes as usual" not in reviewer
    assert "Do not review the milestone again" in check
    assert "full and strict" in step_4
    assert "three reviews at most" in repairs
    assert "two rounds" in repairs                                # the stop rule stays...
    assert "another round, split the milestone, or think the approach over" in repairs     # ...with its three ways out


def test_a_repair_check_gets_the_old_findings_and_a_diff_of_only_the_repairs():
    build = skill_text("build-milestone")
    step_4, step_5, repairs = section(build, "Step 4"), section(build, "Step 5"), repair_check_text()

    assert "`git diff HEAD --output=.claude/review.diff`" in step_4          # review 1: everything that changed
    stage = step_5.index("`git add <file> <file> ...`")                      # the reviewed files are staged, by name...
    assert stage < step_5.index("A repair check: read `REPAIR-CHECK.md`")    # ...before the repair check...
    assert "`git diff --output=.claude/review.diff`" in repairs              # ...so a plain diff shows the repairs only
    start = repairs[repairs.index("Start a NEW reviewer"):]
    assert "word for word" in start and "Repair check" in start
    no_git = between(repairs, "- Without `.git`:", "- Start a NEW reviewer")
    assert REVIEW_FILES in no_git and "only those files" in no_git           # no git: the files the repairs touched


def test_a_repair_check_reports_the_repairs_and_nothing_new_below_must_fix():
    check = section(reviewer_text(), "A repair check")
    repairs = repair_check_text()

    for words in ("`FIXED`", "`NOT FIXED`", "`broken by a repair`", "`new, outside the repairs`"):
        assert words in check                                    # the reviewer writes them...
        assert words in repairs                                   # ...and the skill knows what each one means
    assert 'No new "good to know"' in check
    assert "\nREPAIRS\n" in section(reviewer_text(), "What you write")


def test_fixing_a_good_to_know_note_needs_no_new_review_unless_the_fix_grows():
    step_5 = section(skill_text("build-milestone"), "Step 5")

    assert "only time" in step_5                                 # the engineer sees the notes once, and picks
    small = table_row(step_5, 'Only "good to know" notes, and every fix stayed small')
    grew = table_row(step_5, 'Only "good to know" notes, and a fix grew')
    assert "No new review" in small and "Step 6" in small
    # (c), 2026-11-18: was "changes code in another file than the one the note names"
    assert "A fix grew when it adds new behaviour, or touches a code file the note does not name" in grew
    assert "Tell the engineer" in grew and "repair check" in grew
    assert "repair check" in table_row(step_5, 'At least one "must fix"')


def test_what_is_not_fixed_goes_to_review_notes_and_the_log_gets_one_line():
    build = skill_text("build-milestone")
    step_5, step_6 = section(build, "Step 5"), section(side_file("build-milestone", "at-tick.md"), "Step 6")

    block = review_notes_example()                               # one block per milestone
    assert "## M<n>" in block and "\nLeft as it is (the engineer's choice):\n" in block
    assert "`review-notes.md`" in step_5                         # (the shape of the block has its own test below)
    assert "review: not fixed (" not in whole_skill("build-milestone")                    # the old way: one log line per finding

    log_lines = re.findall(r"`(2026-\d\d-\d\d — M\d[^`]*)`", step_6)
    assert any("4 notes in review-notes.md" in line for line in log_lines)
    assert any("must fix not fixed" in line and "review-notes.md" in line for line in log_lines)
    for line in log_lines:                                       # the hook still sees each one as today's tick line
        date, text = bp.last_update(line)
        assert date and re.search(r"\bM\d\b.*\b(ticked|done)\b", text, re.I)


def test_the_tick_waits_for_must_fix_findings_only():
    opening = between(section(side_file("build-milestone", "at-tick.md"), "Step 6"), "Only when the proof is in hand", "1. If any code changed")

    assert "`VERDICT: PASS`" in opening
    assert '"must fix"' in opening and "`review-notes.md`" in opening
    assert "every finding is fixed or logged" not in opening


def test_the_milestone_commit_holds_code_only_and_the_dated_line_comes_after_it():
    """Redesign M5: review-notes.md and the other notes are brain pages; the handoff line names the commit."""
    step_6 = section(side_file("build-milestone", "at-tick.md"), "Step 6")
    commit_step = between(step_6, "3. If the folder has `.git`", "4. After the commit")

    assert "code only" in commit_step and "`review-notes.md`" not in commit_step
    assert "ticked (<commit>)" in between(step_6, "4. After the commit", "5. If that was the last milestone")


def test_the_common_mistakes_follow_the_new_review():
    mistakes = section(skill_text("build-milestone"), "Common mistakes")

    said_no = table_row(mistakes, "Leaving out a finding the engineer said no to")
    assert "`review-notes.md`" in said_no and "the log" not in said_no
    assert "repair checks" in table_row(mistakes, "Running the full review again after a repair, or in a new session")
    assert '"must fix"' in table_row(mistakes, 'Holding the tick for a "good to know" note')
    assert "never in the commit" in table_row(mistakes, "Committing every file in the folder at once")


# ---------- review of the new review, 2026-11-16: each test below failed before its fix ----------

def test_what_a_repair_broke_holds_the_tick_only_with_a_real_case_and_a_reason():
    """Else a repair that makes a log line less clear holds the tick, and the review never settles."""
    check = section(reviewer_text(), "A repair check")
    writes = section(reviewer_text(), "What you write")
    repairs = repair_check_text()

    broke = line_starting(check, "2. Anything a repair broke")
    assert "a real case and one of the four reasons" in broke    # the same bar as every other "must fix"
    assert "`REPAIR NOTES`" in broke                             # below that bar it is still reported, in its own place
    assert "\nREPAIR NOTES\n" in writes
    assert "REPAIR NOTES" in line_starting(writes, "- `VERDICT: PASS`")      # and it does not change the verdict
    assert "REPAIR NOTES" not in line_starting(writes, "- `VERDICT: FIX`")
    assert "one of the four reasons" in table_row(repairs, "`broken by a repair`")
    notes_row = table_row(repairs, "`REPAIR NOTES`")
    assert "does not hold the tick" in notes_row and "picks" in notes_row    # the engineer sees it and picks


def review_notes_example():
    """The example of review-notes.md in the build-milestone skill, without the indent it has inside its list."""
    return re.sub(r"^   ", "", fenced(skill_text("build-milestone"), "# Review notes"), flags=re.M)


def test_review_notes_keeps_the_open_findings_and_the_number_of_repair_checks():
    """A later session must be able to hand the open findings to a repair check, and know which round it is."""
    example = review_notes_example()

    assert "\n## M<n> (YYYY-MM-DD)\n" in example                 # one block per milestone
    assert "\nRepair checks so far: 0\n" in example              # three reviews at most, also across sessions
    open_list = between(example, "\nOpen (", "\nLeft as it is (")
    settled = example[example.index("\nLeft as it is ("):]
    for kept in (open_list, settled):                            # each finding keeps the list the reviewer put it in
        assert "\n- MUST FIX: <the finding, word for word>" in kept
        assert "\n- GOOD TO KNOW: <the finding, word for word>" in kept
    assert "Reason" in line_starting(settled, "- MUST FIX:")     # a "must fix" nobody fixes keeps the engineer's reason
    assert "Reason" not in open_list
    assert "not fixed" not in example.lower()                    # `NOT FIXED` is the reviewer's word for a failed repair


def test_the_number_of_repair_checks_is_written_down_as_soon_as_one_comes_back():
    repairs = repair_check_text()

    assert "add 1 to `Repair checks so far`" in repairs
    assert "`Repair checks so far: 2`" in between(repairs, "One round is:", "**Picked up from an earlier session.**")     # the stop rule reads it


def test_the_rule_block_for_the_work_folder_follows_the_skills():
    """Redesign M5: the block read in every work_repos session holds the ticket order, the milestone line's shape and
    where the notes are (the brain folder). Every other rule lives in the skill that uses it."""
    rules = " ".join((PLUGIN.parent / "work_repos_rules.md").read_text(encoding="utf-8").split())
    block = rules[rules.index("```markdown"):]
    assert block.index("clear-ticket") < block.index("plan-milestones") < block.index("build-milestone")
    assert "ONE milestone per session" in block
    assert "`- [ ] M1 — <what it delivers> · Done when: <proof>`" in block
    assert "`projects/<NAME>/`" in block and "second brain" in block and "code only" in block
    for gone in ("tracking_log.md", "handoffs/HANDOFF.md", "quick fix", "PLAN.md", "A hook"):
        assert gone not in block, gone


# ---------- review round 2 of the new review, 2026-11-16: the test below failed before its fix ----------

STOP_RULE_POINTER = "The stop rule (two rounds at most): `at-reviewer-back.md`, next to this file.\n"


def repair_check_text():
    """Step 5's repair check, stop rule and pick-up, in a side file since 0.2.0. Since 0.2.33 (M16) the stop rule
    sits in at-reviewer-back.md, which the hook hands when a review comes back: read in where it points."""
    repairs = side_file("build-milestone", "REPAIR-CHECK.md")
    assert STOP_RULE_POINTER in repairs
    return repairs.replace(STOP_RULE_POINTER, side_file("build-milestone", "at-reviewer-back.md") + "\n")


def picked_up_part():
    """The part of the repair check for a milestone an earlier session left open. It is the last part of the file."""
    repairs = repair_check_text()
    return repairs[repairs.index("**Picked up from an earlier session.**"):]


def test_the_engineer_is_asked_again_after_every_extra_round():
    """Else "another round" takes the count to 3, no rule fires any more, and round 4 starts unasked."""
    repairs = repair_check_text()

    assert "2 or more" in picked_up_part()
    stop_rule = between(repairs, "One round is:", "**Picked up from an earlier session.**")
    assert "`Repair checks so far: 2` or more" in stop_rule
    assert "after every extra round" in stop_rule


# ---------- decided 2026-11-16, after three review rounds: a simpler pick-up ----------
# Findings are saved the moment a review arrives. A later session remembers nothing about files: it asks about
# what has no answer yet, and its repair check gets the whole milestone with the order "check only these findings".
# (This replaced a `Staged since the last review` line in the block, and three tests that held it in place.)

def item(text, starts_with):
    """One bullet or numbered item of a skill, with the lines it wraps onto and the bullets nested under it.

    It ends at an empty line, or at the next bullet or numbered item that is not indented deeper than it.
    """
    start = text.index("\n" + starts_with) + 1
    indent = len(starts_with) - len(starts_with.lstrip())
    lines = text[start:].split("\n")
    kept = [lines[0]]
    for line in lines[1:]:
        if not line.strip():
            break
        if len(line) - len(line.lstrip()) <= indent and re.match(r"\s*(- |\d+\. )", line):
            break
        kept.append(line)
    return "\n".join(kept)


def test_every_finding_is_saved_the_moment_a_review_comes_back():
    """Else a session that ends before the engineer answered loses the findings, or the next session takes
    them for picked and repairs them without asking."""
    step_5 = section(skill_text("build-milestone"), "Step 5")
    example = review_notes_example()

    save, tell, repair = (step_5.index(part) for part in
                          ("**Write it down first.**", "**Tell the engineer.**", "**Repair what the engineer picked.**"))
    assert save < tell < repair
    assert "`at-reviewer-back.md`" in step_5[save:tell]          # since M16 the rules sit there, handed by a hook
    saving = side_file("build-milestone", "at-reviewer-back.md")
    assert "before you tell or ask the engineer anything" in saving
    no_answer, picked, settled = (example.index(f"\n{name} (") for name in ("No answer yet", "Open", "Left as it is"))
    assert no_answer < picked < settled                          # three plain states, never mixed
    assert "\n- MUST FIX: <the finding, word for word>" in example[no_answer:picked]
    new = item(saving, "- A new finding")
    assert '"No answer yet"' in new and "word for word" in new
    answer = item(saving, "- The engineer's answer moves it")
    assert '"Open"' in answer and '"Left as it is"' in answer and "reason" in answer
    assert "`FIXED`" in item(saving, '- A finding leaves "Open"')            # fixed and checked: only then is it gone
    back = between(repair_check_text(), "As soon as it comes back", "What comes back:")
    assert "`NOT FIXED`" in back and '"No answer yet"' in back   # a repair that failed is the engineer's call again
    ends = step_5[step_5.index("If the session ends with the milestone still open"):]
    assert "put every finding" not in ends and "The block already holds every finding" in ends


def test_a_milestone_picked_up_again_gets_a_repair_check_and_no_new_full_review():
    """Else a break brings a whole new list of findings, and the engineer is asked about notes again."""
    row = table_row(section(skill_text("build-milestone"), "Step 0"), "The first open milestone is already built")
    picked_up = picked_up_part()

    assert "has a block for" in row and "`review-notes.md`" in row           # the full review is done: its findings are saved
    assert "Picked up from an earlier session" in row and "`REPAIR-CHECK.md`" in row
    assert "No block" in row and row.index("No block") < row.index("Step 4")  # the review never ran: it is still owed
    assert "do not run it again" in picked_up
    assert "`Repair checks so far`" in picked_up                 # the count of rounds survives the break


def test_a_picked_up_session_asks_about_unanswered_findings_before_it_repairs_anything():
    """Else "out of time, let's go on tomorrow" turns every finding into one the engineer picked."""
    picked_up = picked_up_part()

    ask = item(picked_up, "1. ")
    assert '"No answer yet"' in ask and "Tell the engineer" in ask
    assert "Never repair a finding the engineer did not pick" in ask
    assert "repair it now" in item(picked_up, "3. ")             # the repairs come after the answers (M29: item 3)


def test_no_session_trusts_what_an_earlier_session_staged():
    """Else a file changed by hand between two sessions is staged as "seen by the last review", stays out of
    the repair check's diff, and is committed with no reviewer ever having it in front of it."""
    build = skill_text("build-milestone")
    row = table_row(section(build, "Step 0"), "The first open milestone is already built")
    picked_up = picked_up_part()

    assert "Staged since the last review" not in whole_skill("build-milestone")        # nothing about files is remembered across sessions
    assert "stage" not in row.lower()                            # Step 0 stages nothing
    assert "Stage nothing" in item(picked_up, "3. ")
    # M29 (fault SH L707-709): the check runs whenever a finding is open, not when "Open" says `none`
    assert '"Open" says `none`' in item(picked_up, "2. ") and "no repair check" in item(picked_up, "2. ")
    assert 'A finding is under "Open"' in item(picked_up, "3. ")
    always = item(picked_up, "4. ")
    assert "whatever the table in Step 5 says" in always          # a finding open: a check before the tick...
    assert "by hand" in always and "Step 3" in always            # ...because the code may have changed since the last one
    whole = picked_up[picked_up.index("Every repair check in this session"):]
    assert "the first one too" in whole and "WHOLE milestone" in whole
    assert "`git add -N`" in whole and "`git diff HEAD --output=.claude/review.diff`" in whole
    assert REVIEW_FILES in whole and "whole list" in whole       # without git: every file of the milestone
    assert "not only the repairs" in whole and "Check only these findings" in whole     # the reviewer is told what it holds


def test_the_reviewer_can_do_a_repair_check_on_the_whole_milestone():
    check = section(reviewer_text(), "A repair check")

    assert "unless your task says they hold the whole milestone" in check    # only the repairs, or all of it
    assert "Do not review the milestone again" in check
    assert "do not take the rest of the milestone for a repair" in check
    assert '"Repair check"' in line_starting(reviewer_text(), "There are two kinds of review.")   # also with no old findings


def test_the_tick_waits_until_every_finding_has_an_answer():
    opening = between(section(side_file("build-milestone", "at-tick.md"), "Step 6"), "Only when the proof is in hand", "1. If any code changed")

    assert '"No answer yet"' in opening and '"Open"' in opening and "`none`" in opening


# ---------- the last review round, 2026-11-16: each test below failed before its fix ----------

def test_after_two_repair_checks_the_engineer_is_asked_before_any_further_one():
    """Else a note fix that grew, with no "must fix" open, starts repair check 3, 4, ... without asking."""
    repairs = repair_check_text()
    ask_first = "says 2 or more, ask the engineer first"

    assert ask_first in between(repairs, "**The repair check.**", "- With `.git`:")   # a session with no break...
    assert ask_first in picked_up_part()                                             # ...reads the same as a picked-up one
    assert "whatever is open" in between(repairs, "One round is:", "**Picked up from an earlier session.**")


def test_a_clean_milestone_closes_after_two_rounds_with_no_question():
    """Else a clean `VERDICT: PASS` at the second repair check meets "Stop, and ask: split or think it over?"."""
    repairs = repair_check_text()
    stop_rule = between(repairs, "One round is:", "**Picked up from an earlier session.**")

    assert "Stop. Tell the engineer" not in stop_rule            # the stop has its condition again...
    assert 'If a repair check would be next, or a "must fix" is still open, stop.' in stop_rule
    # ...and when it does not hold, the stop rule says nothing: it sends nothing to Step 6, in any words
    assert "Step 6" not in stop_rule
    assert "Neither one" not in stop_rule and "with no question" not in stop_rule
    assert "start no repair check on your own" in stop_rule and "whatever is open" in stop_rule   # that part stays
    # the list above the stop rule decides, at any count: a clean milestone closes, notes reach the engineer
    after_a_check = between(repairs, "What comes back:", "One round is:")
    assert '\n- Nothing is under "No answer yet": go to Step 6.\n' in after_a_check
    notes = " ".join(item(after_a_check, "- Something is:").split())
    assert "tell the engineer in one message" in notes and "move each finding by their answer" in notes
    assert "After `VERDICT: PASS` none of it holds the tick" in notes        # a PASS with notes still asks


# ---------- decided 2026-11-16, after a live try on a made-up ticket: five wording faults ----------

def one_line(text):
    """The text with every run of spaces and line breaks turned into one space, so a wrapped rule reads as one line."""
    return " ".join(text.split())


def rules(name):
    """The "Rules for the whole skill" block of a skill, as one line."""
    return one_line(section(skill_text(name), "Rules for the whole skill"))


# -- a milestone must earn its place (the try planned 7 milestones for a 100-line script) --

def test_a_milestone_must_earn_its_place():
    """Four things earn a milestone. The rest is ONE build milestone: cutting by function earns nothing."""
    plan = skill_text("plan-milestones")             # not section(): the example in Step 4 has a `## ` line of its own
    rule = one_line(between(plan, "- **One session each", "- **A proof each.**"))

    assert "earns its place" in rule
    for earns in ("one real sample", "a dry run", "a check only the engineer can do", "truly does not fit one session"):
        assert earns in rule
    assert "ONE build milestone" in rule
    assert "Cutting by function earns nothing" in rule


def test_the_milestone_example_has_one_build_milestone_and_the_engineers_checks():
    """The example is what Claude copies: a short read-only script is not cut into read, find and write."""
    lines = [line for line in milestone_example(skill_text("plan-milestones")).splitlines() if line.startswith("- [ ]")]

    with_code = [line for line in lines if "test_" in line]
    checks = [line for line in lines if "user check" in line]

    assert len(with_code) == 1                                   # ONE build milestone, with all its tests
    assert with_code[0].count("test_") == 6
    assert len(checks) == len(lines) - 1 == 2                    # the real sample, and the check only the engineer can do


def test_plan_milestones_no_longer_says_split_when_unsure():
    plan = skill_text("plan-milestones")

    assert "Unsure: split it" not in whole_skill("plan-milestones")
    assert "the whole script" not in whole_skill("plan-milestones")                        # the old mistake row said: split it
    assert "Unsure" in one_line(section(plan, "Step 6")) and "keep it as one" in one_line(section(plan, "Step 6"))
    assert "ONE build milestone" in table_row(plan, "A milestone for each function")
    too_big = between(section(skill_text("build-milestone"), "Step 0"), "**Too big?**", "**The log.**")
    assert "truly" in too_big                                    # the build session splits for size only, like the plan


def test_the_price_is_said_before_the_engineer_approves():
    plan = skill_text("plan-milestones")
    step_7 = section(plan, "Step 7")

    assert "`<N> milestones = <N> sessions, <R> reviews`" in step_7
    assert step_7.index("sessions, <R> reviews") < step_7.index('"Do you approve this plan?"')
    assert "price" in side_file("plan-milestones", "PLAN-CHANGES.md")   # a changed plan is approved again, so it has a price too


# -- no branches in a ticket folder (the try made a branch nobody planned) --

@pytest.mark.parametrize("name", ["plan-milestones", "build-milestone"])
def test_the_skills_that_commit_say_no_branch_and_the_main_line(name):
    said = rules(name)

    assert "**No branches in a ticket folder.**" in said
    assert "straight on the main line" in said
    assert "Never make, switch, merge or delete a branch by yourself" in said
    assert "never switch to one" not in said                     # review 2026-11-16: that also forbade what the engineer asks for
    assert "even when the engineer's own rules say" in said      # it wins over a personal "work goes on a branch" rule


@pytest.mark.parametrize("name", SKILLS)
def test_no_skill_makes_or_switches_a_branch(name):
    text = whole_skill(name)

    for command in ("git checkout", "git switch", "git branch"):
        assert command not in text


# -- who decides the steps (the try got two plans and two reviewers: the plugin's and the engineer's own) --

STEPS_RULE = ("**This plugin decides the steps in a ticket folder:** plan, review, tick, commit, close. "
              "The engineer's own rules, skills and agents for planning, reviewing, debugging, committing or closing work "
              "stay quiet here")


@pytest.mark.parametrize("name", SKILLS)
def test_every_skill_says_the_plugin_decides_the_steps_and_own_code_rules_still_count(name):
    said = rules(name)

    assert STEPS_RULE in said                                    # the same line in all three: each skill is read alone
    assert "HOW code is written" in said and "still count" in said


@pytest.mark.parametrize("name", SKILLS)
def test_no_skill_names_one_persons_own_skills(name):
    """Colleagues have other skills: the rule is about kinds of rules, not about one person's list."""
    for own in ("grill-me", "close-out", "model-advice"):
        assert own not in whole_skill(name)


# -- a user check: the engineer says what they see, before Claude says what was expected --

def test_a_user_check_asks_an_open_question_and_never_says_the_answer_first():
    build = skill_text("build-milestone")
    step_3 = one_line(section(build, "Step 3"))

    assert "what they should see" not in whole_skill("build-milestone")                   # the old row told Claude to say the answer first
    assert "Ask an open question" in step_3
    assert "Never say the expected answer first" in step_3
    assert "Compare only after their answer" in step_3
    assert step_3.index("Ask an open question") < step_3.index("Compare only after their answer")
    assert "When the engineer looks, whatever it checks" in step_3    # a general rule, not only for counts
    assert "never the answer you expect" in step_3               # the fresh agent is not told the answer either
    assert "an answer you said first" in step_3                  # a "yes" to it is in the "not proof" list
    assert "ask what they see" in table_row(build, "Saying what a user check should show")


def test_a_user_check_line_in_the_plan_does_not_give_the_answer_away():
    """build-milestone reads "Done when" out to the engineer: an answer written there is said first."""
    plan = skill_text("plan-milestones")

    assert "never the answer itself" in one_line(between(plan, "- **A proof each.**", "- **No `<angle"))
    assert "what they see" in table_row(plan, "A user check line that gives the answer")


# -- the proof of a yes says only what really happened (the try wrote "confirmed, no but", and nobody had asked) --

def test_the_proof_of_the_creators_yes_has_two_labels_and_no_check_nobody_made():
    clear = skill_text("clear-ticket")
    step_8 = one_line(section(clear, "Step 8"))

    assert "Pasted:\n" in fenced(clear, "## The creator's yes")
    assert "`Told by <engineer>: <what the creator said>`" in step_8
    assert "the only two labels" in step_8
    assert "says only what really happened" in step_8
    assert 'unless you asked it in this chat and the engineer answered' in step_8
    assert "only when you asked and the engineer answered" in step_8          # said at the question too, not only at the proof
    step_6 = one_line(section(clear, "Step 6"))
    assert "pasted from Slack" in step_6 and "told by Sam" in step_6 and "Only two labels" in step_6
    assert "only if you asked" in table_row(clear, 'Writing "confirmed, no but"')


def test_closing_a_ticket_writes_only_what_really_happened():
    """The same proof, at the end of the ticket: pasted, told by the engineer, or closed by the engineer."""
    closing = one_line(side_file("build-milestone", "CLOSING.md"))

    assert "Pasted:\n" in fenced(side_file("build-milestone", "CLOSING.md"), "## Closed")
    assert "`Told by <engineer>: <what the creator said>`" in closing
    assert "say only what really happened" in closing
    assert 'unless you asked it in this chat and the engineer answered' in closing
    assert "`YYYY-MM-DD — ticket closed by <engineer>`" in closing           # not "confirmed by" when nobody confirmed


# ---------- review findings, 2026-11-16: each test below failed before its fix ----------

def test_the_engineers_own_idea_has_a_proof_line_that_is_true():
    """Nobody pasted or retold anything, so neither of the two labels fits: the yes was said in this chat."""
    clear = skill_text("clear-ticket")
    own_idea = one_line(section(clear, "No ticket"))

    assert "neither `Pasted:` nor `Told by <engineer>:`" in own_idea
    assert "`Said in this chat: <the engineer's own words>`" in own_idea
    assert "`(own project, <name>, <date>)`" in own_idea
    step_8 = one_line(section(clear, "Step 8"))
    assert "the only two labels for a reply the engineer brings" in step_8     # so the two rules no longer disagree
    assert 'see "No ticket"' in step_8


def test_an_old_plan_is_not_approved_without_its_price():
    """The price comes before every yes to a plan, also the one for milestones from before the plugin."""
    row = table_row(section(skill_text("plan-milestones"), "Step 0"), "Milestone lines from before this skill")

    assert "price" in row and "Step 7" in row
    assert row.index("price") < row.index('"Do you approve these milestones as the plan?"')
    assert "already ticked" in row                               # part of that price is paid: say how much


@pytest.mark.parametrize("name", ["plan-milestones", "build-milestone"])
def test_a_folder_on_another_branch_is_reported_and_nothing_is_done_alone(name):
    """Decided 2026-11-16: check the branch at the start. Not on the main line: say what is there, ask, do nothing alone."""
    step_0 = section(skill_text(name), "Step 0")
    check = one_line(step_0[step_0.index("**The branch.**"):])

    assert "`git status`" in check                               # its first line names the branch
    assert "do nothing by yourself" in check
    assert "which branch the folder is on" in check and "what is on it" in check
    assert "ask what to do" in check
    assert "Do not go on until that is settled" in check
    assert "Then do what the engineer says" in check             # their answer is carried out: the skill does not forbid it
    assert "Step 0" in rules(name)                               # the rule points at the check


def test_the_branch_check_in_build_milestone_is_for_every_row_that_goes_on():
    """The closing commits and a milestone that waits for its review also commit: not only an open milestone."""
    step_0 = section(skill_text("build-milestone"), "Step 0")

    assert step_0.index("| There is an open milestone |") < step_0.index("**The branch.**")
    assert step_0.index("**The branch.**") < step_0.index("Only when you took the last row")


def test_clear_ticket_commits_nothing_so_it_needs_no_branch_check():
    assert "git commit" not in whole_skill("clear-ticket")


# ---------- decided 2026-11-18: seven wording points (a-g), each test below failed before its fix ----------

def test_claude_never_adds_the_risky_line_itself_to_settle_a_finding():
    """Else "no RISKY: line" is repaired by writing one, and a job that changes a live system gets no dry run."""
    step_5 = one_line(section(skill_text("build-milestone"), "Step 5"))

    assert "Never add a `RISKY:` line yourself" in step_5
    assert "the job turned out risky" in step_5                  # Claude stops and says so...
    assert "dry run" in step_5 and "`ticket-flow:plan-milestones`" in step_5     # ...and the plan gets its dry run
    row = table_row(side_file("plan-milestones", "PLAN-CHANGES.md"), "The job turned out risky")
    assert "The engineer decides" in row and "dry run" in row    # the normal planning path takes it from there


def test_a_test_that_reads_a_live_system_is_a_must_fix_in_every_job():
    """Decided: also in a job that only reads. The one real sample of M1 is a check by hand, not a test."""
    live = line_starting(section(reviewer_text(), "The two lists"), "  - `live system`")

    assert "test that reads a live system" in live
    assert "every job" in live and "only reads" in live
    assert "test that reads a live system" in table_row(section(skill_text("build-milestone"), "Step 5"), "`MUST FIX`")
    sample = one_line(between(skill_text("plan-milestones"), "- **M1 is one real sample**", "- **The riskiest part early.**"))
    assert "Its proof is a user check" in sample                 # M1 stays as it is


def test_a_user_check_gets_its_own_milestone_only_when_the_build_session_cannot_hold_it():
    """Else every check the engineer could do on the spot costs one more session."""
    plan = skill_text("plan-milestones")
    rule = one_line(between(plan, "- **One session each", "- **A proof each.**"))

    assert "rides on the build milestone" in rule
    assert "a real run at work, another day, or another person" in rule
    assert "Only four things earn a milestone of their own" in rule          # still four: Step 6 counts on it


def test_the_engineers_own_project_is_not_asked_about_a_but():
    """There is no creator, so nobody retold a yes that could have dropped a "but"."""
    step_8 = one_line(section(skill_text("clear-ticket"), "Step 8"))
    part_2 = one_line(between(side_file("build-milestone", "CLOSING.md"), "**Part 2: the reply.**", "| What comes back"))

    assert "skip this question" in step_8 and 'see "No ticket"' in step_8
    assert "own project" in part_2 and "skip this question" in part_2


def test_after_two_rounds_the_findings_and_the_round_question_come_in_one_message():
    """Else the engineer answers "which ones do I fix?", and is asked "another round?" right after."""
    repairs = repair_check_text()
    stop_rule = one_line(between(repairs, "One round is:", "**Picked up from an earlier session.**"))

    assert "in ONE message" in stop_rule
    ask = one_line(item(picked_up_part(), "1. "))                # a repair may follow the answers: the round question rides along
    assert "2 or more" in ask and "same message" in ask


def test_the_approval_of_an_old_plan_makes_no_repo_commit():
    """Redesign M5: requirements.md is a brain page, so the approval line leaves the repo alone."""
    row = table_row(section(skill_text("plan-milestones"), "Step 0"), "Milestone lines from before this skill")

    assert "git commit" not in row
    assert row.index("add the `Plan approved by` line") < row.index("starts in a new session")


# ---------- folder layout v2 (decided 2026-12-05) ----------

RULE_BLOCK = PLUGIN.parent / "work_repos_rules.md"
NEW_IGNORES = ["data/", "old/"]          # redesign M5: meetings/ and drafts/ are brain folders
FOLDERS = ["`script/`", "`queries/`", "`meetings/`", "`drafts/`", "`data/`"]


def tidy_text():
    return (PLUGIN / "skills" / "plan-milestones" / "TIDY.md").read_text(encoding="utf-8")


def starter_gitignore():
    starter = side_file("clear-ticket", "STARTER-FILES.md")
    return re.search(r"`\.gitignore`:\s*```text\n(.*?)```", starter, flags=re.S).group(1)


def test_the_starter_gitignore_keeps_meetings_drafts_data_and_old_out_of_git():
    lines = starter_gitignore().splitlines()
    for ignored in NEW_IGNORES:
        assert ignored in lines


def test_a_new_ticket_gets_the_five_folders():
    step_0 = one_line(section(skill_text("clear-ticket"), "Step 0"))
    for folder in FOLDERS:
        assert folder in step_0


def test_messages_for_people_are_saved_in_drafts():
    assert "in the brain folder's `drafts/`" in one_line(section(skill_text("clear-ticket"), "Step 5"))
    assert "message in the brain folder's `drafts/`" in one_line(side_file("build-milestone", "CLOSING.md"))


def test_both_pointers_in_plan_milestones_find_the_tidy_steps():
    """TIDY.md is a side file: only a pointer brings Claude there (plan-milestones Step 1, and a plan change)."""
    assert "# Tidy an old ticket" in tidy_text()
    step_1 = one_line(section(skill_text("plan-milestones"), "Step 1"))
    assert "**Code in the top folder**" in step_1 and "`TIDY.md`" in step_1
    row = table_row(side_file("plan-milestones", "PLAN-CHANGES.md"), "Code sits in the top folder")
    assert "`TIDY.md`" in row


def test_the_reviewer_checks_the_folder_layout():
    check = line_starting(reviewer_text(), "- Folder layout:")
    assert "`script/`" in check and "`queries/`" in check and "`Layout: old`" in check


def test_tidy_renumbers_an_open_milestone_in_every_file_that_names_it():
    """Review finding 2026-12-05: build-milestone finds a milestone's steps in PLAN.md by its ID."""
    step_5 = one_line(item(tidy_text(), "5. "))
    for file in ("`requirements.md`", "`plan.md`", "`handoff.md`", "`review-notes.md`"):
        assert file in step_5


def test_tidy_says_where_it_goes_when_no_milestone_is_open():
    """Review finding 2026-12-05: a first plan has no open milestone, and neither has a ticket whose milestones are all ticked."""
    step_5 = one_line(item(tidy_text(), "5. "))
    assert "M1 of the new plan" in step_5
    assert "next free number" in step_5


def test_older_ignore_lines_come_from_the_hook_not_from_a_written_rule():
    """Decided 2026-12-05 (hook + B): a written rule kept growing edge cases. An old CLAUDE.md is left alone."""
    assert "Missing folder lines" not in RULE_BLOCK.read_text(encoding="utf-8")
    assert "hook" not in one_line(section(skill_text("clear-ticket"), "Step 0"))   # M5: no hook fills old lines
    assert "only time an existing starter file changes" not in one_line(tidy_text())


def test_a_ticket_that_said_no_to_tidy_keeps_its_code_in_the_top_folder():
    """Review finding 2026-12-05: plan-milestones says script/, so it names the exception (the rule block no longer
    lists the folders, redesign M5)."""
    new_code = one_line(between(skill_text("plan-milestones"), "New code and its tests go in", "**Code in the top folder**"))
    assert "`Layout: old`" in new_code


def test_a_yes_to_tidy_is_not_offered_again():
    """Review finding 2026-12-05: a no leaves a Layout: old line, a yes leaves the Tidy milestone line."""
    offer = one_line(between(tidy_text(), "## Offer it once", "One message"))
    assert "no Tidy milestone" in offer


def test_a_no_to_tidy_is_committed_on_the_main_line_only():
    """Review finding 2026-12-05: else the next build stops on CLAUDE.md as a leftover change."""
    no = one_line(between(tidy_text(), "- **No:**", "- **Yes:**"))
    assert "`git add CLAUDE.md`" in no and "git commit" in no and "Never push" in no
    assert "`main` or `master`" in no and "On another branch: do not commit" in no


def test_the_folder_list_is_not_in_a_tickets_claude_md():
    """Decided 2026-12-05 (1B): no CLAUDE.md can clash with `Layout: old`. The list is in clear-ticket ("Folder layout")."""
    starter = fenced(side_file("clear-ticket", "STARTER-FILES.md"), "# <TICKET-KEY>\n\nNotes: second brain")
    assert "script/" not in starter


def test_a_no_to_tidy_commits_only_claude_md():
    """Review finding 2026-12-05: a plain git commit also takes what an earlier session staged."""
    no = one_line(between(tidy_text(), "- **No:**", "- **Yes:**"))
    assert '-- CLAUDE.md' in no


def test_tidy_writes_the_starter_gitignore_when_there_is_none():
    """Review finding 2026-12-05: else old/ is not kept out of git (the hook only adds to a .gitignore that exists)."""
    step_6 = one_line(between(tidy_text(), "\n6. ", "\n7. "))
    assert "`.gitignore`" in step_6 and "none" in step_6


# ---------- plugin 0.2.0: text moved to side files (decided 2026-12-05) ----------

@pytest.mark.parametrize("name", SKILLS)
def test_every_side_file_is_named_in_its_skill(name):
    """A side file no pointer names is never opened."""
    text = skill_text(name)
    for path in side_files(name):
        assert f"`{path.name}`" in text, f"{path.name} is not named in {name}/SKILL.md"


# Sections that hooks, the rule block or another skill send Claude to by name. The heading stays in
# SKILL.md even when its text moves to a side file, so these pointers keep working.
POINTED_AT = [
    ("build-milestone", "Closing the ticket"),
    ("clear-ticket", "Starter files"),
    ("clear-ticket", "Folder layout"),
    ("plan-milestones", "Reopening the ticket"),
    ("plan-milestones", "Changing the plan later"),
]


# The quoted phrases of the descriptions before 0.2.0: the words that make Claude pick the skill.
TRIGGERS = {
    "build-milestone": ['"build M1"', '"next milestone"', '"continue the ticket"', '"start building"'],
    "clear-ticket": ['"what does this ticket want"'],
    "plan-milestones": ['"plan the milestones"', '"plan this ticket"', '"what do we build first"', '"reopen"'],
}


@pytest.mark.parametrize("name", SKILLS)
def test_a_shorter_description_keeps_every_trigger_phrase(name):
    description = front_matter(skill_text(name))[0]["description"]
    for phrase in TRIGGERS[name]:
        assert phrase in description


# ---------- 0.2.1 (plan 2026-12-05): the new rules for building ----------

def rule_block_text():
    text = RULE_BLOCK.read_text(encoding="utf-8")
    return " ".join(text[text.index("```markdown"):text.rindex("```")].split())


BAD_TEST_SIGNS = ["Breaks when the code is rearranged", "own functions \"was called\"",
                  "Looks inside the code's own working data", "Works out the expected value the same way the code does"]


def test_step_2_fakes_only_the_outside_world_and_lists_the_bad_test_signs():
    step_2 = one_line(section(skill_text("build-milestone"), "Step 2"))
    assert "Fake only the outside world" in step_2 and "never your own functions" in step_2
    for sign in BAD_TEST_SIGNS:
        assert sign in step_2.split("Do this instead")[1]               # in the table


def test_the_reviewer_reports_the_bad_test_signs_as_good_to_know_only():
    """Q4 = B: the reviewer checks the tests too. A weak test never holds the tick; a live one still does."""
    text = one_line(reviewer_text())
    for sign in BAD_TEST_SIGNS:
        assert sign.lower() in text.lower()
    assert "fakes one of the code's own functions" in text
    signs = text[text.index("A weak test"):]
    signs = signs[:signs.index("as above")]
    assert "always GOOD TO KNOW" in signs and "never MUST FIX" in signs
    assert "a test that reads a live system" in signs                 # that one stays a must fix, as before


def test_bugs_md_holds_the_debugging_steps_and_build_milestone_points_at_it_twice():
    bugs = one_line(side_file("build-milestone", "BUGS.md"))
    for step in ("One command that fails", "Shrink it", "3 to 5 possible causes", "One change at a time", "Fix it"):
        assert step in bugs
    assert "never a live system" in bugs.lower()
    assert "Show the engineer the list before" in bugs                # they may know which cause it is
    assert "[DEBUG-" in bugs and "remove" in bugs.lower()              # tagged logs, all taken out after
    assert "After 3 failed fixes: stop" in bugs and '"Changing the plan later"' in bugs
    assert "Step 2 rule" in bugs                                        # the fix still goes test first
    for left_out in ("bisect", "Playwright", "tracing.md", "Adrian"):
        assert left_out not in bugs

    build = skill_text("build-milestone")
    bug_line = one_line(section(build, "Step 2"))
    assert "A bug you meet on the way" in bug_line and "read `BUGS.md`, next to this file" in bug_line
    stop = one_line(section(build, "Stop and start over when"))
    assert "you cannot say why a test failed (read `BUGS.md`)" in stop


# ---------- 0.2.2 (plan 2026-12-05): the new rules for asking and planning ----------

def step_4():
    return one_line(section(skill_text("clear-ticket"), "Step 4"))


def test_the_messages_for_people_say_i_dont_know_is_fine_and_ask_what_we_missed():
    """Item 4: both messages invite "I don't know" and a last open question. Only the senior's gets a context paragraph."""
    text = step_4()
    creator = between(text, "Write the creator's message", "For the senior colleague")
    senior = text[text.index("For the senior colleague"):]
    for message in (creator, senior):
        assert "\"I don't know\" is a fine answer" in message
        assert "Anything we did not ask?" in message
    assert "context paragraph" in senior and "context paragraph" not in creator


def test_the_grill_asks_team_defaults_and_claudes_checks_in_one_message_with_a_recommended_answer_each():
    """M27 (GOAL L101; SH L725-735, his "pillars first, then claude's questions"): rounds in Step 4 only, with the
    grilling skill. Was item 5 (one message for the engineer's own questions, a second one for team defaults):
    team defaults and Claude's checks are now ONE message. Step 2 stays one question per message, no hints."""
    text = step_4()
    grill = text[text.index("**The grill.**"):text.index("Write the creator's message")]
    assert "`ticket-flow:grilling`" in grill
    assert "from the ticket and their four answers" in grill
    assert "team defaults you used and your checks" in grill and "in ONE numbered message" in grill
    assert "recommended answer" in grill
    assert "\"yes\" takes them all" in grill and "next round" in grill and "until nothing is open" in grill
    assert "look it up" in grill and "Ask nobody for it" in grill                # facts are looked up, not asked
    assert "only the creator knows gets no recommended answer" in grill        # it goes to the creator
    assert "one at a time" not in grill
    assert "Team defaults come first" not in text                              # no second message for them
    assert "Step 4 for the grill: team defaults and your own checks" in rules("clear-ticket")
    step_2 = one_line(section(skill_text("clear-ticket"), "Step 2"))
    assert "one per message" in step_2 and "suggest" not in step_2


KEEP_SHORT = "Keep it short: say each thing once, the reason in a few words."


def test_one_word_list_for_all_of_work_repos_is_read_first_and_written_by_clear_ticket():
    """Item 7 (Q2): one GLOSSARY.md for every project. Both first skills read it; clear-ticket writes it
    (0.2.4: the second-brain skill too, see below). Redesign M5 put it at the top of the brain; M6b: these two
    texts still said "the folder above this one"."""
    for name in ("clear-ticket", "plan-milestones"):
        step_1 = one_line(section(skill_text(name), "Step 1"))
        assert "`GLOSSARY.md` at the top of the second brain, if there is one" in step_1
        assert "folder above this one, if there is one: the team's word list" not in step_1
    step_6 = one_line(section(skill_text("clear-ticket"), "Step 6"))
    # M27 (SH L833-838, his "word list goes, domain-modeling writes the glossary"): WORD-LIST.md went, 2 lines stay
    assert "a word the whole team uses means: run `ticket-flow:domain-modeling`" in step_6
    assert "only in this ticket stays in `requirements.md`" in step_6
    assert not (PLUGIN / "skills" / "clear-ticket" / "WORD-LIST.md").exists()

    words = one_line(skill_text("domain-modeling"))                     # the glossary rules now live there
    assert "right there" in words and "Don't batch these up" in words  # not saved up for later
    assert "GLOSSARY-FORMAT.md" in words                                 # the entry shape
    assert "Never put people's names or IDs in the glossary" in words
    for name in ("clear-ticket", "plan-milestones", "build-milestone", "second-brain"):
        assert "WORD-LIST.md" not in whole_skill(name)


def test_closing_names_retro_as_the_one_way_to_give_flow_feedback():
    """M29 (SH L818-820, his "the file goes, retro covers it"): drafts/flow-feedback.md goes; the close ends with
    one line naming /retro, asks the engineer nothing, and stops."""
    close = one_line(side_file("build-milestone", "CLOSING.md").split("**Close the ticket:**")[1])
    assert "flow-feedback" not in close
    told = close[close.index("Tell the engineer the ticket is closed"):]
    assert "in one line that `/retro` is the way to say what to change in this flow" in told
    assert told.rstrip().endswith("Stop.") and "?" not in told


def test_a_new_library_gets_a_short_checked_note_from_its_official_docs():
    """Item 10: a note per library (0.2.4: in the second brain), read from first-hand docs only if the engineer says yes."""
    plan = skill_text("plan-milestones")
    pointer = "The approach uses a library or tool new to this ticket: read `DOCS.md`, next to this file"
    assert pointer in one_line(section(plan, "Step 3"))              # where the libraries are picked (review 2026-12-05)
    assert "DOCS.md" not in section(plan, "Step 1")

    docs = one_line(side_file("plan-milestones", "DOCS.md"))
    assert "`libraries/<name>.md` in the engineer's second brain" in docs and "same version" in docs
    assert "python -m pip show <name>" in docs
    assert "extra tokens" in docs and "Ask first" in docs              # the engineer pays: they decide
    assert "first-hand" in docs and "a link next to each fact" in docs
    for part in ("## Answer", "## Key facts", "## Gotchas", "## Not confirmed"):
        assert part in docs
    assert "under one page" in docs
    assert "unchecked" in docs                                           # a no: the plan goes on, facts marked
    assert KEEP_SHORT in docs


def test_files_later_sessions_read_are_written_short():
    """Item 11: the one line, wherever the plugin writes a file a later session reads (the word list and DOCS.md: above)."""
    assert "`at-plan.md`" in section(skill_text("plan-milestones"), "Step 5")   # since M16 the rules sit there
    assert KEEP_SHORT in one_line(side_file("plan-milestones", "at-plan.md"))


def test_a_docs_agent_that_brings_no_note_is_handled_like_a_no():
    """Review 2026-12-05: no web at work, or an error: the plan must not wait forever or fall back to memory."""
    docs = one_line(side_file("plan-milestones", "DOCS.md"))
    assert "No note comes back" in docs
    failed = docs[docs.index("No note comes back"):]
    assert "the docs could not be read" in failed and "as for a no" in failed
    assert "`(unchecked)`" in docs.split("**No.**")[1]


# ---------- 0.2.3 (plan 2026-12-05): flowchart + ui-standards move into the plugin ----------
# Copied whole from the engineer's own skills. These checks guard what had to change for a team plugin.

MOVED = ["flowchart", "ui-standards"]


def our_own_text(name):
    """The files we wrote for a moved skill. The catalog in ui-standards (data/, references/) is third-party."""
    folder = PLUGIN / "skills" / name
    return "".join(path.read_text(encoding="utf-8") for path in sorted(folder.glob("*.md")))


def test_the_plugin_has_seven_skills_each_named_after_its_folder():
    folders = sorted(path.name for path in (PLUGIN / "skills").iterdir() if path.is_dir())
    assert folders == sorted(SKILLS + MOVED + ["second-brain", "project-summary", "bring-in-repo",
                                     "writing-for-agents",    # 0.2.4, 0.2.6, 0.2.10, 0.2.13
                                     "grilling", "grill-me", "domain-modeling",    # 0.2.24
                                     "systematic-debugging", "tdd", "research",    # 0.2.25
                                     "retro", "wait-what", "to-questionnaire", "caveman",   # 0.2.26
                                     "handoff"])   # 0.2.28
    for name in folders:
        meta, _ = front_matter(skill_text(name))
        assert meta["name"] == name


def test_no_moved_file_names_one_person_or_one_persons_home_folder():
    for path in (PLUGIN / "skills").rglob("*"):
        if path.is_file() and path.suffix in (".md", ".css", ".html", ".py"):
            text = path.read_text(encoding="utf-8")
            for word in ("Adrian", "~/.claude", "%USERPROFILE%", "scratchpad"):   # retro 2026-12-06: not on 2.1.267
                assert word not in text, f"{word} in {path.relative_to(PLUGIN)}"


@pytest.mark.parametrize("name", MOVED)
def test_a_moved_skill_talks_about_the_engineer_not_me(name):
    """Each colleague has the plugin: "me", "my", "his" would mean whoever wrote the skill."""
    found = re.findall(r"\b(me|my|mine|his|he|him)\b", our_own_text(name), flags=re.I)
    assert found == []


def test_the_search_tool_runs_from_the_plugin_folder(tmp_path):
    """Run from another folder, so it must find its data next to itself, not in the shell's folder."""
    search = PLUGIN / "skills" / "ui-standards" / "scripts" / "search.py"
    result = subprocess.run([sys.executable, str(search), "keyboard focus modal", "--domain", "ux", "-n", "1"],
                            cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert "focus" in result.stdout.lower()


def test_the_search_command_uses_the_skill_folder_on_both_systems():
    text = one_line(section(skill_text("ui-standards"), "The search tool"))
    assert 'python3 "${CLAUDE_SKILL_DIR}/scripts/search.py"' in text
    assert 'python "${CLAUDE_SKILL_DIR}\\scripts\\search.py"' in text   # Windows: `python`, like the hooks
    assert "py -3" not in text
    assert "Base directory for this skill" in text                       # backup when the variable is not filled in


@pytest.mark.parametrize("file_name", ["ui-standards/LICENSE-ui-ux-pro-max.txt", "flowchart/template.html",
                                       "ui-standards/default-look.css",
                                       "ui-standards/samples.md"])
def test_the_files_the_moved_skills_open_came_along(file_name):
    assert (PLUGIN / "skills" / file_name).is_file()


def test_the_flowchart_names_the_ui_skill_by_its_plugin_name():
    text = skill_text("flowchart")
    assert "`ticket-flow:ui-standards`" in text
    assert not re.search(r"(?<!:)`ui-standards`", text)


def test_ui_standards_uses_dataviz_only_if_it_is_installed():
    """Colleagues may not have the dataviz skill."""
    house_rules = skill_text("ui-standards") + side_file("ui-standards", "at-page-file.md")    # M16
    line = next(line for line in house_rules.splitlines() if "dataviz" in line)
    assert "if it's installed" in line


def test_ui_standards_has_no_line_about_this_repo():
    assert "Work Assistant" not in skill_text("ui-standards")


def test_the_flowchart_has_no_draw_io_part():
    """Review 2026-12-05: the team won't use draw.io, so its side file (based on Apache-2.0 work) is not shipped."""
    folder = PLUGIN / "skills" / "flowchart"
    assert not (folder / "drawio.md").exists()
    for text in (our_own_text("flowchart"), (PLUGIN / "README.md").read_text(encoding="utf-8")):
        assert "draw.io" not in text and "drawio" not in text


def fences(text):
    """Every fenced block as (opening line number, its lines). A fence that opens inside another is an error."""
    blocks, inside, start, body = [], False, 0, []
    for number, line in enumerate(text.splitlines(), 1):
        mark = line.strip()
        if not mark.startswith("```"):
            if inside:
                body.append(line)
            continue
        if not inside:
            inside, start, body = True, number, []
        elif mark == "```":
            blocks.append((start, body))
            inside = False
        else:
            raise AssertionError(f"line {number}: {mark} opens inside the block from line {start}")
    assert not inside, f"the block from line {start} never closes"
    return blocks


@pytest.mark.parametrize("readme", ["README.md", "ticket-flow/README.md"])
def test_no_readme_block_opens_another_block_inside_it(readme):
    """Group 3 review 2026-12-14: the status line's json block sat inside step 8's markdown block (pasted into
    work_repos/CLAUDE.md), so it closed that block early and the rest dropped out of it."""
    fences((PLUGIN.parent / readme).read_text(encoding="utf-8"))


def test_both_readmes_list_every_skill_folder_and_credit_the_catalog():
    """Review 2026-12-05: both READMEs get every ticket-flow change (CLAUDE.md). The list comes from the
    folders, so a new skill fails here until both tables have its row."""
    main = (PLUGIN.parent / "README.md").read_text(encoding="utf-8")
    start = main.index("### What is in the ticket-flow plugin")
    main_table = main[start:main.index("**Used the four older skills?**", start)]   # the table and its credit line
    plugin = (PLUGIN / "README.md").read_text(encoding="utf-8")
    plugin_table = plugin[plugin.index("| Part |"):plugin.index("## The flow")]
    for folder in (PLUGIN / "skills").iterdir():
        if folder.is_dir():
            for table in (main_table, plugin_table):
                assert f"| `{folder.name}` (skill) |" in table, folder.name
    for credits in (main_table, plugin[plugin.index("## Credit"):]):
        assert "ui-ux-pro-max-skill" in credits and "LICENSE-ui-ux-pro-max.txt" in credits
        assert "The skills are adapted from" not in credits


# ---------- 0.2.4 (plan 2026-12-06): the second brain ----------
# One person's folder of lasting facts: brain_folder= in settings.ini (second_brain.py). The hooks make it, hand Claude
# its index, remind Claude to save a pasted fact, keep secrets out and check the index after each edit.

import json                                                             # noqa: E402


SECRET = "token: xoxp-1234567890-0987654321-abcdefABCDEF"
PASTE = "From a colleague's chat message:\n> the config files moved\n> to folder Y\n> on the report server\n> since today"


# -- the gate keeps secrets out of the brain --


# -- after an edit in the brain, the index is checked --


# -- a pasted prompt gets the save reminder --


# -- the skill and the text that points at it --

def test_the_brain_skill_says_when_it_is_used():
    meta, body = front_matter(skill_text("second-brain"))
    description = meta["description"]
    assert meta["name"] == "second-brain" and len(description) <= 1024 and len(body.splitlines()) < 500
    for trigger in ("a fact", "what is known", "new category", "tidy"):
        assert trigger in description, trigger


def test_the_brain_skill_saves_right_away_and_never_a_secret():
    text = one_line(skill_text("second-brain"))
    assert "`Saved: " in text                                           # one line tells the user
    assert "index.md" in text and "every page the fact touches" in text
    assert "never deleted" in text.casefold() or "never delete" in text.casefold()
    assert "No secret" in text or "Never a secret" in text
    assert "scripts/brain_save.py` writes them" in text                 # 7b: the one way in, a hook guards it
    assert "mkdir" not in text and "Read tool" in text


def test_a_settled_team_word_goes_to_the_word_list_from_both_skills():
    """M27: both skills hand a settled team word to domain-modeling, the one writer of the glossary (SH L833-838)."""
    brain = one_line(skill_text("second-brain"))
    assert "run the `ticket-flow:domain-modeling` skill to save it there" in brain
    assert "`ticket-flow:domain-modeling`" in one_line(section(skill_text("clear-ticket"), "Step 6"))


def test_the_brain_credits_its_base_skill_and_ships_the_licence():
    licence = (PLUGIN / "LICENSE-mattpocock-skills.txt").read_text(encoding="utf-8")
    assert "MIT License" in licence and "Matt Pocock" in licence
    assert "mattpocock/skills" in skill_text("second-brain") and "LICENSE-mattpocock-skills.txt" in skill_text("second-brain")
    main = (PLUGIN.parent / "README.md").read_text(encoding="utf-8")
    plugin = (PLUGIN / "README.md").read_text(encoding="utf-8")
    for text in (main, plugin):
        assert "LICENSE-mattpocock-skills.txt" in text


def test_library_notes_go_into_the_brain():
    docs = one_line(side_file("plan-milestones", "DOCS.md"))
    assert "`libraries/<name>.md` in the engineer's second brain" in docs
    assert "index.md" in docs


def test_no_tracked_file_names_the_old_docs_folder_except_the_move_offer():
    """`_docs` became `_2nd_brain/libraries`. Only the hook's offer to move an old folder still names it."""
    files = subprocess.run(["git", "ls-files"], cwd=PLUGIN.parent, capture_output=True, text=True, check=True).stdout
    for name in files.splitlines():
        path = PLUGIN.parent / name
        if name.startswith("tests/") or not path.is_file() or path.suffix not in (".md", ".py", ".json", ".txt"):
            continue
        text = path.read_text(encoding="utf-8")
        assert text.count("_docs") == (1 if name == "work_repos_hooks.py" else 0), name


# -- review round 1 (2026-12-06) --


def test_library_notes_are_the_engineers_own_and_a_new_version_is_added_not_written_over():
    docs = one_line(side_file("plan-milestones", "DOCS.md"))
    assert "for the team" not in docs and "whole team" not in docs
    assert "a short note for your second brain: extra tokens. OK?" in docs
    assert "new dated block" in docs and "never written over" in docs
    assert "keeps its one line" in docs


# ---------- plugin 0.2.5: bring in an old notes folder (plan Session B, 2026-12-06) ----------

def test_the_brain_skill_points_at_the_import_side_file():
    meta, body = front_matter(skill_text("second-brain"))
    assert "old notes folder" in meta["description"]                    # the trigger
    assert "old notes folder: read `IMPORT.md`" in one_line(body)


def test_the_import_shows_one_list_and_waits_for_a_yes():
    text = one_line(side_file("second-brain", "IMPORT.md"))
    assert "ONE list" in text and "not understood" in text
    assert "wait for the user's yes" in text.casefold()


def test_the_import_never_deletes_or_changes_the_old_folder():
    text = one_line(side_file("second-brain", "IMPORT.md"))
    assert "Never delete or change the old folder" in text


def test_notes_move_and_code_stays_with_a_note_where_it_is():
    text = one_line(side_file("second-brain", "IMPORT.md"))
    assert "Notes move, code stays" in text
    assert "what it does" in text and "where the file is" in text


def test_the_import_lists_what_still_points_at_the_old_folder_and_asks_first():
    text = one_line(side_file("second-brain", "IMPORT.md"))
    assert "still point at the old folder" in text
    for kind in ("rules files", "skills", "permission lines"):
        assert kind in text, kind
    assert "ask before changing any" in text.casefold()


def test_both_readmes_say_how_to_bring_in_an_old_notes_folder():
    for path in (PLUGIN.parent / "README.md", PLUGIN / "README.md"):
        assert "old notes folder" in path.read_text(encoding="utf-8"), path


def test_the_import_searches_only_the_rules_skills_and_settings_not_transcripts():
    """Review round 1 of 0.2.5: the home .claude folder also holds session transcripts, which always name the old folder."""
    step_5 = one_line(between(side_file("second-brain", "IMPORT.md"), "\n5. ", "\n6. "))
    assert "Search only" in step_5
    for place in ("`CLAUDE.md`", "`rules`", "`skills`", "`settings.json`", "`settings.local.json`"):
        assert place in step_5, place
    assert "Never search the session transcripts" in step_5


# ---------- plugin 0.2.19: the second-brain skill, new text (setup rethink M8) ----------

def brain_section(heading):
    """One `## ` section of the second-brain skill, up to the next one."""
    text = skill_text("second-brain") + "\n## "
    return one_line(between(text, f"\n## {heading}\n", "\n## "))


def test_the_brain_skill_gives_every_brain_save_action_exactly_as_the_script_takes_it():
    """Each usage line at the top of brain_save.py, word for word, so the skill can't drift from the script."""
    script = (PLUGIN / "scripts" / "brain_save.py").read_text(encoding="utf-8")
    usage = [line.split("brain_save.py ", 1)[1] for line in script.splitlines() if line.startswith("    brain_save.py ")]
    assert len(usage) == 10                         # move, holds, map (nested folders); 0.2.54: story save (M24); redesign M5: todo add came, open-item and story ask went
    text = skill_text("second-brain")
    for line in usage:
        assert line in text, line
    assert "python3 \"${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py\"" in text
    assert "python \"${CLAUDE_SKILL_DIR}\\..\\..\\scripts\\brain_save.py\"" in text      # Windows


def test_save_what_we_learned_lists_the_new_facts_first_and_saves_after_a_yes():
    meta, _ = front_matter(skill_text("second-brain"))
    assert '"save what we learned"' in meta["description"]
    part = brain_section("Save what we learned")
    assert "ONE list" in part and "wait for the user's yes" in part.casefold()
    assert "--from-code" in part


def test_learn_my_tools_makes_one_utils_page_per_tool_after_a_yes():
    meta, _ = front_matter(skill_text("second-brain"))
    assert '"learn my tools from" a folder' in meta["description"]     # redesign M5: no <folder> tag (label check)
    part = brain_section("Learn my tools")
    assert "one page per tool" in part and "utils/" in part and "--from-code" in part
    assert "ONE list" in part and "wait for the user's yes" in part.casefold()


def test_tidy_adds_a_new_line_and_marks_the_old_one_replaced():
    part = brain_section("Tidy")
    assert "--replaces" in part and "never moves a line" in part
    assert "move lines between pages" not in part


def test_tidy_keeps_a_code_fact_tied_to_its_file():
    """M8 review: a copy without --from-code is no longer checked when its file changes."""
    part = brain_section("Tidy")
    assert "read from the code (<path>)" in part and "--from-code <path>" in part


def test_the_import_ties_code_facts_to_where_the_code_really_lives():
    """M8 review, the user's "B": the old folder may be deleted, so ask where the real code lives."""
    step_3 = one_line(between(side_file("second-brain", "IMPORT.md"), "\n3. ", "\n4. "))
    assert "where the real code lives" in step_3 and "--from-code <that full path>" in step_3
    assert "without `--from-code`" in step_3


def test_the_import_saves_through_the_script_too():
    text = one_line(side_file("second-brain", "IMPORT.md"))
    assert "brain_save.py" in text and "--from-code" in text
    assert "Write and Edit" not in text


def test_the_notes_about_the_user_change_after_a_yes_and_show_as_a_numbered_page():
    """M9: people/me.md; the session-start part is in tests/test_brain_me.py."""
    part = brain_section("Notes about the user")
    assert "`people/me.md`" in part and "only after the user's yes" in part
    assert "whole page as a numbered list" in part and "says its number" in part
    assert "`remove`" in part and "live lines only" in part


# ---------- plugin 0.2.6: the project summary (plan 2026-12-06) ----------
# A-to-Z story of a finished project in <brain>/completed_projects/<name>.md, checked by two fresh agents.
# The Stop hook's reminder: tests/test_project_summary.py.

def agent(name):
    return front_matter((PLUGIN / "agents" / f"{name}.md").read_text(encoding="utf-8"))


def test_the_plugin_version_is_1_0_6():   # 0.3.0: the pack (M31); 0.3.1: group 7 review fixes; 0.3.2: main's 0.2.55 merged in; 0.3.3: the Git: line ask outside a project; 0.3.4: M15, the start-up note and quick fix; 0.3.5: final review fixes, hooks and gates; 0.3.6: writing-for-agents keeps the reason in the rule; 0.3.7: no e2e run at commit; 0.3.8: the whole suite once per milestone, not after every test; 0.3.9: the same after a bug fix (BUGS.md); 0.3.10: the whole suite at the end only, a fresh agent for a user check that holds output against the real thing; 0.3.11: --replaces takes the stamp too; 1.0.0: the notes live in the brain (redesign M5); 1.0.1: the two agents that judge run on Opus; 1.0.2: the leftovers (redesign M6b); 1.0.3: brain_save reads Windows line ends (redesign M8b); 1.0.4: session start makes and upgrades the brain (redesign M8c); 1.0.5: the guards watch the PowerShell tool too; 1.0.6: the close sends the engineer out of the folder before Complete
    """The one test that names the version: a bump is one edit here. The docs people install from name it too."""
    meta = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    assert meta["version"] == "1.0.6"
    for doc in ("README.md", "INSTALL.md", "ticket-flow/README.md"):
        assert "1.0.6" in (PLUGIN.parent / doc).read_text(encoding="utf-8"), doc


@pytest.mark.parametrize("name, needed", [("build-milestone", ("Read this whole file again", "`at-tick.md`")),
                                          ("clear-ticket", ("Read this whole file again",))])
def test_a_long_skill_says_near_its_top_what_a_summary_loses(name, needed):
    """After a compaction Claude Code brings back the first 5,000 tokens of a skill (about 4 characters each)."""
    top = skill_text(name)[:8000]
    for words in needed:
        assert words in top


def test_step_6_sends_to_the_tick_file_and_the_pack_must_hold_it():
    """Every "go to Step 6" lands on this section, so its line has to name the file."""
    assert "read `at-tick.md`" in section(skill_text("build-milestone"), "Step 6")
    pack = (PLUGIN.parent / "tools" / "check_pack.py").read_text(encoding="utf-8")
    assert '"skills/build-milestone/at-tick.md"' in pack


def test_no_label_line_holds_an_unquoted_colon():
    """`: ` inside an unquoted value is no valid YAML: Claude Code before 2.1.333 then ignores the whole label of a
    file with Windows line ends, so the skill has no name and no description there."""
    files = [*PLUGIN.glob("skills/*/SKILL.md"), *PLUGIN.glob("agents/*.md"), *PLUGIN.glob("output-styles/*.md")]
    assert files
    for path in files:
        for line in path.read_text(encoding="utf-8").split("---")[1].splitlines():
            value = line.partition(":")[2].strip()
            if not line.startswith(" ") and value[:1] not in ("'", '"'):
                assert ": " not in value, f"{path}: {line[:60]}"


def test_the_summary_skill_keeps_inside_the_limits_and_says_when_it_is_used():
    meta, body = front_matter(skill_text("project-summary"))
    assert meta["name"] == "project-summary"
    assert len(meta["description"]) <= 1024 and len(skill_text("project-summary").splitlines()) <= 500
    for trigger in ("closed", '"summarise this project"', "old repo"):
        assert trigger in meta["description"], trigger


def test_closing_writes_the_summary_after_the_commit_and_before_the_last_message():
    close = side_file("build-milestone", "CLOSING.md")
    commit, summary, told = (close.index(words) for words in
                             ('git commit -m "Ticket closed"', "ticket-flow:project-summary",
                              "Tell the engineer the ticket is closed"))
    assert commit < summary < told
    assert "dropped ticket" in one_line(between(close, "ticket-flow:project-summary",
                                                "Tell the engineer the ticket is closed"))


def test_closing_sends_the_engineer_out_of_the_folder_before_complete():
    """Live try 2026-12-22: the close said "click Complete, then tell me" from a session open in the folder that
    must move, and Windows may refuse to move it. So: /exit, Complete, a new session for the story."""
    close = one_line(side_file("build-milestone", "CLOSING.md").split("**Close the ticket:**")[1])
    told = close[close.index("Tell the engineer the ticket is closed"):]
    steps = [told.index(words) for words in ("1. `/exit`", "2. Click ✓ Complete", "3. Open Claude in",
                                             "summarise this project: <name>")]
    assert steps == sorted(steps)
    assert "in a new session, after ✓ Complete" in close and "Windows" in close      # the reason is there
    assert told.index("`/retro`") < steps[0]                    # /retro looks back at this session: before /exit
    summary = one_line(skill_text("project-summary"))
    assert summary.index("`/exit` this session") < summary.index("✓ Complete on the dashboard")


def test_the_summary_goes_into_the_brain_with_an_index_line_and_the_brain_skill_says_so():
    text = one_line(skill_text("project-summary"))
    # Redesign M5: the story is story.md in the finished project's brain folder, which already has its index line.
    assert "completed_projects/<name>/" in text and "index line" in text
    assert "Saved: summary of <name>, in completed_projects/<name>/story.md" in text
    assert "<brain_save.py> story ask" not in text           # the yes is asked in chat now
    assert "project-summary" in skill_text("second-brain") and "completed_projects" in skill_text("second-brain")


def test_the_page_is_only_the_story_like_the_engineers_example():
    """Adrian, 2026-12-06 (0.2.7): follow the example, add nothing else. No headings, lists, file:lines or history."""
    page = fenced(skill_text("project-summary"), "every 5 minutes")
    assert "If not" in page or "is left where it is" in page
    assert "Also:" in page
    for extra in ("#", "- ", "`", "Code:", "History", "How to run", ".py"):
        assert extra not in page, extra
    text = one_line(skill_text("project-summary"))
    assert "nothing else" in text and "simple words" in text and "no code words" in text


def test_the_story_comes_from_the_code_with_every_branch_never_from_the_readme_alone():
    text = one_line(skill_text("project-summary"))
    assert "every early stop, error, branch and special case" in text
    assert "Never from the README alone" in text
    assert "`file:line`" in text


def test_two_fresh_agents_check_the_draft_and_nothing_left_over_is_dropped():
    text = one_line(skill_text("project-summary"))
    assert "ticket-flow:summary-checker" in text and "ticket-flow:summary-reader" in text
    assert "5 questions" in text and "NEW agents" in text and "2 rounds" in text
    assert "never dropped" in text
    assert "extra tokens" not in text                     # grill answer 1: never ask, always run both checks


def test_a_reopened_ticket_gets_its_page_rewritten():
    text = one_line(skill_text("project-summary"))
    assert "rewrite" in text.casefold() and "a reopened ticket closed again" in text
    assert "History" not in text


def test_no_code_line_on_the_page():
    assert "`Code:`" not in one_line(skill_text("project-summary"))


def test_the_checker_can_only_read_and_ends_with_a_verdict():
    fields, body = agent("summary-checker")
    assert fields["name"] == "summary-checker" and fields["tools"] == "Read, Grep, Glob"
    assert "WRONG" in body and "MISSING" in body and "VERDICT: PASS" in body and "VERDICT: FIX" in body


def test_the_reader_gets_only_the_read_tool_and_reads_only_the_summary():
    fields, body = agent("summary-reader")
    assert fields["name"] == "summary-reader" and fields["tools"] == "Read"
    assert "model" not in fields
    assert "only the file your task names" in body and "not said" in body


def test_the_reader_is_never_given_the_code_path():
    step = one_line(skill_text("project-summary"))
    assert "never the code path" in step


def test_both_readmes_say_what_the_project_summary_is_and_list_the_two_agents():
    for path in (PLUGIN.parent / "README.md", PLUGIN / "README.md"):
        text = path.read_text(encoding="utf-8")
        assert "completed_projects" in text and "summarise the old repo" in text, path
        for name in ("summary-checker", "summary-reader"):
            assert f"| `{name}` (agent) |" in text, (path, name)


# -- live try 1 (2026-12-06): a draft "in your scratchpad" was refused, so the checks never ran --

def test_the_draft_keeps_the_file_lines_below_the_story_and_only_the_story_is_saved():
    """0.2.7: the checker needs a file:line per step, the page has none.
    0.2.54 (M24c, SH L654-658): the file lines moved from below a `---` line to their own draft, <name>.notes.md."""
    text = one_line(skill_text("project-summary"))
    assert "`_2nd_brain/.drafts/<name>.notes.md`: one line per sentence" in text and "only the story" in text
    checker = one_line(agent("summary-checker")[1])
    assert "The code notes have one line per sentence of the story with its `file:line`" in checker
    assert "How to run" not in checker and "Where in the code" not in checker


def test_the_draft_goes_in_a_dot_folder_of_the_brain_and_is_deleted_after_the_save():
    """Decided 2026-12-06 (A): one place both ways, always writable from work_repos, out of the index check."""
    text = one_line(skill_text("project-summary"))
    assert "scratchpad" not in text
    assert "`_2nd_brain/.drafts/<name>.md`" in one_line(between(skill_text("project-summary"), "3. **Write", "4. **"))
    assert "delete the draft" in one_line(between(skill_text("project-summary"), "5. **Save", "6. **"))


# -- 0.2.7 review round 1 (2026-12-06) --

def test_the_reader_reads_only_the_story_above_the_line_never_the_file_lines():
    """BUG: the draft's file:line lines are not on the page; a reader who sees them could pass an unclear story."""
    step_4 = one_line(between(skill_text("project-summary"), "4. **Two checks**", "5. **Save"))
    # 0.2.54 (M24c, SH L654-658): two draft files; the reader is given only the story file.
    assert "with only the story file's path and the 5 questions: never the notes" in step_4
    assert "Read only the file your task names" in one_line(agent("summary-reader")[1])


def test_a_taken_page_name_is_asked_about_unless_the_ticket_was_reopened():
    """Decided 2026-12-06 (A): with no Code: line, Claude asks whenever it can't be sure it is the same project."""
    text = one_line(skill_text("project-summary"))
    assert "Is it the same project? Yes = rewrite it, no = give me a new name." in text
    assert "ticket was reopened" in text
    assert "By hand and a page of that name is already there: ask the user for a name" not in text


@pytest.mark.parametrize("file", ["skills/project-summary/SKILL.md", "skills/plan-milestones/DOCS.md"])
def test_skills_that_make_a_brain_page_say_how_to_name_it(file):
    """Group 2 review: new-page takes only letters, digits, _ and - (brain_save.page_name); `ruamel.yaml` must
    become `ruamel-yaml` first, or its index line can never be made."""
    text = (PLUGIN / file).read_text(encoding="utf-8")

    assert "ruamel-yaml" in text or "report-mover" in text


def test_the_summary_name_rule_sits_where_name_is_defined():
    """Group 2 review round 3: every step (the rewrite check, the draft, the save) uses the same changed name."""
    text = (PLUGIN / "skills/project-summary/SKILL.md").read_text(encoding="utf-8")
    first_step = text.index("\n1. ")

    assert "report-mover" in text[:first_step]


# ---------- the handoff stays out of git (setup rethink M10) ----------

def git_add_lines(text):
    """Every `git add ...` command in a text, up to its closing backtick or the end of its line."""
    return re.findall(r"git add[^`\n]*", text)


@pytest.mark.parametrize("name", sorted(path.name for path in (PLUGIN / "skills").iterdir() if path.is_dir()))
def test_no_skill_adds_the_handoff_to_git(name):
    """M10: handoffs/HANDOFF.md is in .gitignore, so `git add handoffs/HANDOFF.md` would fail. All places at once."""
    for line in git_add_lines(whole_skill(name)):
        assert "HANDOFF" not in line, line


def test_the_build_skills_commit_step_leaves_the_handoff_out():
    """Step 6 lists the files to add in a sentence, not in one command: check the sentence too."""
    skill = " ".join(side_file("build-milestone", "at-tick.md").split())
    step = skill[skill.index("commit the code that was looked at"):skill.index("Never add everything at once")]
    assert "handoff.md" not in step and "code only" in step       # M5: the notes are brain pages


def test_sending_the_result_to_the_creator_makes_no_commit():
    """Closing, Part 1 only changes the handoff, and the handoff is out of git: nothing is left to commit."""
    closing = side_file("build-milestone", "CLOSING.md")
    part_1 = closing[closing.index("**Part 1: show the creator.**"):closing.index("**Part 2: the reply.**")]
    assert "git" not in part_1 and "Then stop." in part_1


# ---------- setup rethink M27: clear-ticket (GOAL L101-104) ----------

PILLARS = [
    "1. **The pain.** Who is hurting, and what do they do by hand today?",
    "2. **The fog words.** Which words in the ticket could mean two things?",
    "3. **The stakes.** What happens if nobody does this for two weeks?",
    "4. **The smallest first version.** What is the least we can build that proves the idea?",
]


def test_the_four_pillars_stay_word_for_word_one_per_message_and_come_before_the_grill():
    """His "pillars first, then claude's questions" (SH L737-760): the same 4 fixed questions for every ticket."""
    clear = skill_text("clear-ticket")
    step_2 = section(clear, "Step 2")
    for pillar in PILLARS:
        assert pillar in step_2
    assert "one per message" in one_line(step_2) and "do not hint" in one_line(step_2)
    assert clear.index("## Step 2") < clear.index("**The grill.**")


def test_the_creator_gets_two_messages_the_questions_first_and_the_contract_after_the_answers():
    """His "b" on question 3 (SH L716-721): a question fills a gap; the contract is never written on guesses."""
    clear = skill_text("clear-ticket")
    first = one_line(between(clear, "Write the creator's message", "- the real questions first"))
    assert "first of two messages to the creator" in first
    assert "the contract (Step 7) only after the answers" in first and "never written on guesses" in first
    assert "This is the second message to the creator" in one_line(section(clear, "Step 7"))
    assert clear.index("first of two messages") < clear.index("second message to the creator")
    assert "the contract with the questions" in table_row(clear, "Sending the creator the contract")


def test_a_waiting_ticket_whose_real_issue_went_out_is_sent_to_step_8():
    """Fault (SH L702-703): WAITING after Step 7 was routed to Step 6, so the creator's yes was read as answers."""
    step_0 = section(skill_text("clear-ticket"), "Step 0")
    after_7 = table_row(step_0, "`**Status:** WAITING FOR CREATOR` and a `## The contract for version 1` section")
    assert "Step 8" in after_7
    plain = table_row(step_0, "`**Status:** WAITING FOR CREATOR` |")
    assert "Step 6" in plain
    assert step_0.index(after_7) < step_0.index(plain)                       # the first row that fits wins


def test_the_risky_line_is_noted_in_step_3_and_written_when_requirements_md_is_first_written():
    """Fault (SH L706-707): Step 3 wrote into requirements.md, which is first written in Step 5."""
    clear = skill_text("clear-ticket")
    step_3 = one_line(section(clear, "Step 3"))
    assert "note the line `RISKY: <what it changes>`" in step_3
    assert "Step 5 writes it as the first line of `requirements.md`" in step_3
    assert "put `RISKY: <what it changes>` at the top" not in step_3
    step_5 = one_line(between(clear, "## Step 5", "```markdown"))
    assert "`RISKY: <what it changes>` is the first line of the file" in step_5


def test_step_0_runs_the_starter_script_and_no_starter_text_is_left_to_copy_by_hand():
    clear = skill_text("clear-ticket")
    starter = one_line(section(clear, "Starter files"))
    assert '"${CLAUDE_SKILL_DIR}/../../scripts/run_ticket_start.py" "<ticket folder>" --key <TICKET-KEY>' in starter
    assert "`STARTER-FILES.md`" in starter and "never invent one" in starter
    assert (PLUGIN / "scripts" / "run_ticket_start.py").is_file()
    assert "run the starter script" in one_line(section(clear, "Step 0"))
    assert "Write it from" not in clear
    assert "Run the starter script" in table_row(clear, "Writing starter files by hand")


# ---------- setup rethink M28: plan-milestones (GOAL L105-107, SH L765-771, L847-859) ----------

def reopen_steps():
    """The whole reopen text in its order: since M16 the start and steps 1-2 sit in at-reopen.md, step 3 on in
    REOPENING.md."""
    return side_file("plan-milestones", "at-reopen.md") + "\n" + side_file("plan-milestones", "REOPENING.md")

def test_a_new_plan_has_two_yeses_the_approach_first_then_the_milestones():
    """His words 2026-12-12: "two yeses, approach first then the milestones"."""
    text = skill_text("plan-milestones")
    approach, approve = section(text, "Step 3"), section(text, "Step 7")
    assert '"Is this how you would do it?"' in approach and '"Do you approve this plan?"' in approve
    assert text.index(approach) < text.index("\n## Step 4") < text.index(approve)


def test_every_place_that_asks_several_things_at_once_says_one_message():
    """Fault 4 of 6 (SH L705-706): "one question per message" against a step that asks several in one. Each
    place that asks several things at once says ONE message, the words the whole-skill rule makes room for."""
    text = skill_text("plan-milestones")
    defaults = one_line(section(text, "Step 3"))
    assert "MY_DEFAULTS.md" in defaults and "in ONE message" in defaults and "same message" not in defaults
    mistake = table_row(section(text, "Common mistakes"), "Asking about team defaults one by one")
    assert "ONE message" in mistake


def test_a_reopen_asks_fault_or_new_wish_every_time_before_anything_is_written():
    """His words 2026-12-12: "as today, claude asks every time"."""
    reopening = one_line(reopen_steps())
    ask = reopening.index("Is this a fault or a small change in what was agreed")
    assert "every time" in reopening[ask - 80:ask] and "before anything is written" in reopening[ask - 80:ask]
    assert ask < reopening.index("## Reopened (<date>): <what broke>")


def test_a_reopen_is_logged_before_the_fix_milestone_and_makes_no_repo_commit():
    """His words 2026-12-12 were "as today, 2 commits"; redesign M5: the notes are brain pages, so no commit."""
    reopening = side_file("plan-milestones", "REOPENING.md")
    assert reopening.index("**Log the reopen now**") < reopening.index("**The fix milestone.**")
    assert "git commit" not in reopening


def test_small_changes_of_one_reopen_go_in_one_fix_milestone():
    """His words 2026-12-12: "one milestone for both changes"; the plan says why; different things may be split."""
    fix_step = one_line(item(side_file("plan-milestones", "REOPENING.md"), "5. "))
    assert "ONE fix milestone" in fix_step and "say why" in fix_step
    assert "touch different things" in fix_step


def test_milestones_and_a_reopen_go_above_the_pasted_ticket():
    """The pasted ticket is the last part of requirements.md (clear-ticket Step 1), and the hooks read only what is
    above it: "at the end" put the milestones and the reopen where no hook sees them."""
    step_4 = one_line(section(skill_text("plan-milestones"), "Step 4"))
    reopening = one_line(side_file("plan-milestones", "REOPENING.md"))
    for text in (step_4, reopening):
        assert "above `## The ticket, as pasted (never change)`" in text
    assert "at the end of `requirements.md`" not in step_4 + reopening


def test_plan_milestones_makes_the_script_folders_at_step_5_and_the_folder_table_lists_them():
    """M30: script/src, standalone, cold_fusion only when the ticket needs them, at the plan step."""
    text = skill_text("plan-milestones")
    step5 = text[text.index("## Step 5"):text.index("## Step 6")]
    assert "run_ticket_start.py" in step5 and "--layout python" in step5 and "--layout cold_fusion" in step5
    assert "scripts/glue.py" in step5 and "--check" in step5
    assert "pythonpath = ." not in text
    table = (PLUGIN / "skills" / "clear-ticket" / "at-new-folder.md").read_text(encoding="utf-8")
    for folder in ("`script/src/`", "`script/standalone/`", "`script/cold_fusion/`"):
        assert f"| {folder} |" in table, folder
