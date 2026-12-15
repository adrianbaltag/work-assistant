"""Tests for the milestone checks: no milestones, quick fix, one per session, tick proof, list changes,
unfinished session, Git, two sessions and the brief."""

import io
import json
import sys
import time

import pytest
from gate_helpers import commit_all, git, write

import gate_core
import gate_milestones
import gates

PASSES = f'"{sys.executable}" -c "pass"'
NAMED = "tests/test_app.py::test_total"
COUNTS_RUNS = f'''"{sys.executable}" -c "open('runs.txt', 'a').write('x')"'''
ONLY_NAMED_PASS = f'''"{sys.executable}" -c "import sys; sys.exit(0 if sys.argv[1:] == ['{NAMED}'] else 1)"'''
REQUIREMENTS = """# Requirements

<!-- - [ ] M9 — <what it delivers> · Done when: <named test, or user check> -->
- [x] M1 — read the file · Done when: tests/test_read.py passes
- [ ] M2 — add the totals · Done when: tests/test_app.py::test_total passes
"""
TRACKING = """# Tracking log

## Now working on
M2: started on totals.

## Next up
M3

## Last update
2026-11-05 — M1 ticked
"""


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)), args=[])


def settings(repo, **fields):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), **fields}), encoding="utf-8")


def transcript_file(repo):
    return repo.parent / "transcript.jsonl"


def edit_event(repo, path, name="PreToolUse", session="s1"):
    return {"hook_event_name": name, "session_id": session, "cwd": str(repo), "tool_name": "Edit",
            "transcript_path": str(transcript_file(repo)),
            "tool_input": {"file_path": str(repo / path), "old_string": "a", "new_string": "b"}}


def start_event(repo, session="s1"):
    return {"hook_event_name": "SessionStart", "session_id": session, "cwd": str(repo), "source": "startup",
            "transcript_path": str(transcript_file(repo))}


def stop_event(repo, session="s1"):
    return {"hook_event_name": "Stop", "session_id": session, "cwd": str(repo), "stop_hook_active": False,
            "transcript_path": str(transcript_file(repo))}


def prompt_event(repo, prompt, prompt_id="p1", session="s1"):
    return {"hook_event_name": "UserPromptSubmit", "session_id": session, "cwd": str(repo), "prompt": prompt,
            "prompt_id": prompt_id, "transcript_path": str(transcript_file(repo))}


def typed(repo, word, human=True, session="s1"):
    """Adrian types a word, and the transcript marks who sent it."""
    fire(prompt_event(repo, word, session=session))
    row = {"type": "user", "promptId": "p1", **({"origin": {"kind": "human"}} if human else {})}
    transcript_file(repo).write_text(json.dumps(row) + "\n", encoding="utf-8")


def write_event(repo, path, text, name="PreToolUse", session="s1"):
    return {**edit_event(repo, path, name, session), "tool_name": "Write",
            "tool_input": {"file_path": str(repo / path), "content": text}}


def edit(repo, path, text, session="s1"):
    """A Write as Claude Code runs it: the check before, the change, the check after.

    The change is made even if block mode refused it, so a test can look at the checks after it.
    """
    fire(write_event(repo, path, text, session=session))
    write(repo, path, text)
    fire(write_event(repo, path, text, name="PostToolUse", session=session))


def brief_of(repo, capsys, session="s1"):
    fire(start_event(repo, session))
    return json.loads(capsys.readouterr().out)["hookSpecificOutput"]["additionalContext"]


@pytest.fixture
def planned(repo):
    """A project with M1 ticked and M2 open, on its own branch, with fast tests.

    The milestone checks alone: "new_guards": "off" (on by default from milestone 31), so the new guards' first-write
    rule hands (gate_hand) don't refuse first. The new guards have their own tests."""
    settings(repo, test_command=PASSES, new_guards="off")
    write(repo, "requirements.md", REQUIREMENTS)
    write(repo, "tracking_log.md", TRACKING)
    write(repo, "tests/test_app.py", "def test_total(): pass\n")
    commit_all(repo, "plan")
    git(repo, "switch", "-q", "-c", "feat/m2")
    return repo


def tick_m2(repo, session="s1"):
    edit(repo, "requirements.md", REQUIREMENTS.replace("- [ ] M2", "- [x] M2"), session)


# ---------- reading the two files ----------

def test_milestone_lines_are_read_with_their_state_and_text():
    found = gate_milestones.read_milestones(
        "- [ ] M3a — split part · Done when: user check\n- [X] **M1** — done\n* [x] m2 — lower case\n")

    assert found == {"M3a": [False, "— split part · Done when: user check"], "M1": [True, "— done"],
                     "M2": [True, "— lower case"]}


def test_a_bold_id_reads_cleanly_in_the_brief(planned, capsys):
    write(planned, "requirements.md", "- [ ] **M2** — add the totals · Done when: user check\n")

    assert "Current milestone: - [ ] M2 — add the totals · Done when: user check." in brief_of(planned, capsys)


def test_placeholders_comments_and_other_lines_are_not_milestones():
    text = "<!-- - [ ] M5 — hidden -->\n- [ ] M6 — <what it delivers>\n- [ ] Buy milk\nM7 — no box\n"

    assert gate_milestones.read_milestones(text) == {}


def test_now_working_on_is_the_text_under_its_heading():
    assert gate_milestones.now_working_on(TRACKING) == "M2: started on totals."


def test_now_working_on_is_empty_without_the_heading():
    assert gate_milestones.now_working_on("# Tracking log\n") == ""


# ---------- no milestones yet ----------

def test_a_code_edit_with_no_requirements_file_would_block(repo):
    fire(edit_event(repo, "app.py"))

    assert "WOULD-BLOCK no-milestones app.py: requirements.md holds no milestone yet" in log_of(repo)


def test_a_requirements_file_with_no_milestone_line_would_block(repo):
    write(repo, "requirements.md", "# Requirements\n\nNothing yet.\n")
    write(repo, "tracking_log.md", TRACKING)

    fire(edit_event(repo, "app.py"))

    assert "WOULD-BLOCK no-milestones app.py" in log_of(repo)


def test_milestones_with_no_tracking_log_would_block(repo):
    write(repo, "requirements.md", REQUIREMENTS)

    fire(edit_event(repo, "app.py"))

    assert "WOULD-BLOCK no-milestones app.py: handoffs/HANDOFF.md is missing" in log_of(repo)


def test_milestones_with_a_handoff_and_no_tracking_log_pass(repo):
    """Setup rethink M12b: the handoff replaced tracking_log.md."""
    write(repo, "requirements.md", REQUIREMENTS)
    write(repo, "handoffs/HANDOFF.md", TRACKING)

    fire(edit_event(repo, "app.py"))

    assert "no-milestones" not in log_of(repo)


def test_the_handoff_is_paperwork_too(repo):
    fire(edit_event(repo, "handoffs/HANDOFF.md"))

    assert "no-milestones" not in log_of(repo)


def test_now_working_on_comes_from_the_handoff_first(repo):
    write(repo, "tracking_log.md", TRACKING)
    write(repo, "handoffs/HANDOFF.md", TRACKING.replace("started on totals.", "from the handoff."))

    assert gate_milestones.now_working_on(gate_milestones.card_text(repo)) == "M2: from the handoff."


def test_a_new_line_under_now_working_on_in_the_handoff_is_enough(planned):
    write(planned, "handoffs/HANDOFF.md", TRACKING)
    fire(start_event(planned))
    edit(planned, "app.py", "VALUE = 2\n")
    edit(planned, "handoffs/HANDOFF.md", TRACKING.replace("started on totals.", "started on totals. Sums done."))

    fire(stop_event(planned))

    assert "unfinished-session" not in log_of(planned)


@pytest.mark.parametrize("path", ["requirements.md", "tracking_log.md", "README.md"])
def test_paperwork_edits_need_no_milestone(repo, path):
    fire(edit_event(repo, path))

    assert "no-milestones" not in log_of(repo)


def test_a_code_edit_with_milestones_is_fine(planned):
    fire(edit_event(planned, "app.py"))

    assert "no-milestones" not in log_of(planned)


# ---------- quick fix ----------

def test_your_quick_fix_opens_it_and_tags_the_edit(repo):
    typed(repo, "quick fix")

    fire(edit_event(repo, "app.py"))

    assert "NOTED quick-fix app.py: edit under quick fix" in log_of(repo)
    assert "no-milestones" not in log_of(repo)


def test_a_quick_fix_not_marked_as_typed_by_a_person_opens_nothing(repo):
    typed(repo, "quick fix", human=False)

    fire(edit_event(repo, "app.py"))

    assert "WOULD-BLOCK no-milestones app.py" in log_of(repo)


def test_a_quick_fix_from_another_session_opens_nothing(repo):
    typed(repo, "quick fix", session="s1")
    fire(stop_event(repo, session="s1"))

    fire(edit_event(repo, "app.py", session="s2"))

    assert "WOULD-BLOCK no-milestones app.py" in log_of(repo)


def test_quick_fix_tags_only_code_edits(repo):
    typed(repo, "quick fix")

    fire(edit_event(repo, "README.md"))

    assert "quick-fix README.md" not in log_of(repo)


def test_quick_fix_still_runs_the_tests_at_stop(repo):
    settings(repo, test_command=PASSES)
    typed(repo, "quick fix")
    edit(repo, "app.py", "VALUE = 2\n")

    fire(stop_event(repo))

    assert "NOTED tests green" in log_of(repo)


# ---------- one milestone per session ----------

def test_an_edit_after_a_tick_would_block(planned):
    tick_m2(planned)

    fire(edit_event(planned, "app.py"))

    assert "WOULD-BLOCK one-milestone app.py: M2 ticked this session, this edit is after the tick" in log_of(planned)


def test_any_file_after_a_tick_would_block(planned):
    tick_m2(planned)

    fire(edit_event(planned, "notes.txt"))

    assert "WOULD-BLOCK one-milestone notes.txt" in log_of(planned)


@pytest.mark.parametrize("path", ["requirements.md", "tracking_log.md"])
def test_the_two_milestone_files_can_change_after_a_tick(planned, path):
    tick_m2(planned)

    fire(edit_event(planned, path))

    assert f"one-milestone {path}" not in log_of(planned)


def test_a_tick_from_an_earlier_session_does_not_count(planned):
    tick_m2(planned, session="s1")

    fire(edit_event(planned, "app.py", session="s2"))

    assert "one-milestone" not in log_of(planned)


def test_a_second_tick_in_one_session_would_block(planned):
    write(planned, "requirements.md", REQUIREMENTS + "- [ ] M3a — part one · Done when: user check\n"
                                                     "- [ ] M3b — part two · Done when: user check\n")
    commit_all(planned, "split M3")
    text = (planned / "requirements.md").read_text()

    edit(planned, "requirements.md", text.replace("- [ ] M3a", "- [x] M3a"))
    edit(planned, "requirements.md", text.replace("- [ ] M3a", "- [x] M3a").replace("- [ ] M3b", "- [x] M3b"))

    assert "WOULD-BLOCK one-milestone M3b ticked, but M3a was already ticked this session" in log_of(planned)


def test_split_parts_can_each_be_ticked_in_their_own_session(planned):
    write(planned, "requirements.md", REQUIREMENTS + "- [x] M3a — part one · Done when: user check\n"
                                                     "- [ ] M3b — part two · Done when: user check\n")
    commit_all(planned, "M3a done")
    text = (planned / "requirements.md").read_text()

    edit(planned, "requirements.md", text.replace("- [ ] M3b", "- [x] M3b"))

    assert "one-milestone" not in log_of(planned)


def test_quick_fix_skips_the_one_milestone_rule(planned):
    tick_m2(planned)
    typed(planned, "quick fix")

    fire(edit_event(planned, "app.py"))

    assert "one-milestone app.py" not in log_of(planned)


# ---------- a tick needs proof ----------

def test_a_tick_runs_the_named_tests_itself(planned):
    settings(planned, test_command=ONLY_NAMED_PASS)

    tick_m2(planned)

    assert f"NOTED tick-proof M2: named tests green ({NAMED})" in log_of(planned)


def test_a_tick_with_failing_named_tests_would_block(planned):
    settings(planned, test_command=f'"{sys.executable}" -c "raise SystemExit(1)"')

    tick_m2(planned)

    assert "WOULD-BLOCK tick-proof M2: named tests red, exit 1" in log_of(planned)


def test_a_tick_that_names_no_test_is_flagged(planned):
    text = REQUIREMENTS.replace("tests/test_app.py::test_total passes", "it works")
    write(planned, "requirements.md", text)
    commit_all(planned, "vague")

    edit(planned, "requirements.md", text.replace("- [ ] M2", "- [x] M2"))

    assert "FLAG tick-proof M2: Done when names no test file" in log_of(planned)


def test_a_tick_with_no_test_command_says_so(planned):
    settings(planned, test_command="")

    tick_m2(planned)

    assert "FLAG tick-proof M2: no test_command in gates.json to run the named tests with" in log_of(planned)


def test_a_tick_with_no_done_when_is_flagged(planned):
    text = REQUIREMENTS.replace(" · Done when: tests/test_app.py::test_total passes", "")
    write(planned, "requirements.md", text)
    commit_all(planned, "no done when")

    edit(planned, "requirements.md", text.replace("- [ ] M2", "- [x] M2"))

    assert "FLAG tick-proof M2: no Done when: on its line" in log_of(planned)


def user_check(planned):
    text = REQUIREMENTS.replace("tests/test_app.py::test_total passes", "user check")
    write(planned, "requirements.md", text)
    commit_all(planned, "user check")
    return text


def test_a_user_check_tick_without_your_tested_ok_would_block(planned):
    text = user_check(planned)

    edit(planned, "requirements.md", text.replace("- [ ] M2", "- [x] M2"))

    assert "WOULD-BLOCK tick-proof M2: user check, but no tested ok for this code" in log_of(planned)


def test_a_user_check_tick_after_your_tested_ok_is_noted(planned):
    text = user_check(planned)
    typed(planned, "tested ok")

    edit(planned, "requirements.md", text.replace("- [ ] M2", "- [x] M2"))

    assert "NOTED tick-proof M2: your tested ok covers this code" in log_of(planned)


def test_a_tested_ok_for_older_code_does_not_cover_the_tick(planned):
    text = user_check(planned)
    typed(planned, "tested ok")
    edit(planned, "app.py", "VALUE = 2\n")

    edit(planned, "requirements.md", text.replace("- [ ] M2", "- [x] M2"))

    assert "WOULD-BLOCK tick-proof M2: user check, but no tested ok for this code" in log_of(planned)


# ---------- list changes ----------

def test_a_new_milestone_is_logged(planned):
    edit(planned, "requirements.md", REQUIREMENTS + "- [ ] M3 — more · Done when: user check\n")

    assert "NOTED list-change M3 added" in log_of(planned)


def test_a_reworded_open_milestone_is_logged(planned):
    edit(planned, "requirements.md", REQUIREMENTS.replace("add the totals", "add the sums"))

    assert "NOTED list-change M2 reworded" in log_of(planned)


def test_a_removed_open_milestone_is_logged(planned):
    edit(planned, "requirements.md", REQUIREMENTS.replace(
        "- [ ] M2 — add the totals · Done when: tests/test_app.py::test_total passes\n", ""))

    assert "NOTED list-change M2 removed" in log_of(planned)


@pytest.mark.parametrize("change, what", [
    (("read the file", "read two files"), "reworded"),
    (("- [x] M1", "- [ ] M1"), "unticked"),
    (("- [x] M1 — read the file · Done when: tests/test_read.py passes\n", ""), "removed"),
])
def test_a_changed_ticked_milestone_would_block(planned, change, what):
    edit(planned, "requirements.md", REQUIREMENTS.replace(*change))

    assert f"WOULD-BLOCK list-change M1 {what}, it was ticked" in log_of(planned)


def test_a_multiedit_on_requirements_is_judged_before_it_lands(planned):
    """A MultiEdit sends its changes as a list; each one is applied in turn, as Claude Code does."""
    edits = [{"old_string": "read the file", "new_string": "read two files"},
             {"old_string": "- [ ] M2", "new_string": "- [x] M2"}]
    fire({**edit_event(planned, "requirements.md"), "tool_name": "MultiEdit",
          "tool_input": {"file_path": str(planned / "requirements.md"), "edits": edits}})

    assert "WOULD-BLOCK list-change M1 reworded, it was ticked" in log_of(planned)
    assert "checked only after the edit" not in log_of(planned)


def test_a_tick_alone_is_not_a_list_change(planned):
    tick_m2(planned)

    assert "list-change" not in log_of(planned)


def test_each_list_change_is_logged_once(planned):
    edit(planned, "requirements.md", REQUIREMENTS + "- [ ] M3 — more · Done when: user check\n")
    edit(planned, "requirements.md", REQUIREMENTS + "- [ ] M3 — more · Done when: user check\n# end\n")

    assert log_of(planned).count("list-change M3 added") == 1


# ---------- unfinished session ----------

def test_changed_code_with_no_tick_and_no_note_would_block_at_stop(planned):
    fire(start_event(planned))
    edit(planned, "app.py", "VALUE = 2\n")

    fire(stop_event(planned))

    assert ("WOULD-BLOCK unfinished-session code changed, with no tick and no new line under Now working on"
            in log_of(planned))


def test_a_new_line_under_now_working_on_is_enough(planned):
    fire(start_event(planned))
    edit(planned, "app.py", "VALUE = 2\n")
    edit(planned, "tracking_log.md", TRACKING.replace("started on totals.", "started on totals. Sums done."))

    fire(stop_event(planned))

    assert "unfinished-session" not in log_of(planned)


def test_a_tick_is_enough(planned):
    fire(start_event(planned))
    edit(planned, "app.py", "VALUE = 2\n")
    tick_m2(planned)

    fire(stop_event(planned))

    assert "unfinished-session" not in log_of(planned)


def test_no_code_change_is_not_unfinished(planned):
    fire(start_event(planned))
    edit(planned, "README.md", "Notes\n")

    fire(stop_event(planned))

    assert "unfinished-session" not in log_of(planned)


def test_quick_fix_is_not_unfinished(planned):
    fire(start_event(planned))
    typed(planned, "quick fix")
    edit(planned, "app.py", "VALUE = 2\n")

    fire(stop_event(planned))

    assert "unfinished-session" not in log_of(planned)


# ---------- Git ----------

def test_a_code_edit_on_main_while_a_milestone_is_open_would_block(planned):
    git(planned, "switch", "-q", "main")

    fire(edit_event(planned, "app.py"))

    assert "WOULD-BLOCK git app.py: edit on main while M2 is open" in log_of(planned)


def test_a_code_edit_on_a_branch_is_fine(planned):
    fire(edit_event(planned, "app.py"))

    assert "git app.py" not in log_of(planned)


def test_a_code_edit_on_no_branch_is_not_an_edit_on_main(planned):
    git(planned, "switch", "-q", "--detach")

    fire(edit_event(planned, "app.py"))

    assert "git app.py" not in log_of(planned)


def test_a_code_edit_on_the_base_branch_in_gates_json_would_block(planned):
    settings(planned, base_branch="trunk")
    git(planned, "switch", "-q", "-c", "trunk")

    fire(edit_event(planned, "app.py"))

    assert "WOULD-BLOCK git app.py: edit on trunk while M2 is open" in log_of(planned)


def test_a_passing_tick_with_no_commit_is_flagged_at_stop(planned):
    tick_m2(planned)

    fire(stop_event(planned))

    assert "FLAG git M2 ticked and passed, but not committed" in log_of(planned)


def test_a_committed_passing_tick_is_fine(planned):
    tick_m2(planned)
    commit_all(planned, "M2 done")

    fire(stop_event(planned))

    assert "not committed" not in log_of(planned)


def test_a_committed_tick_followed_by_another_list_edit_is_fine(planned):
    tick_m2(planned)
    commit_all(planned, "M2 done")
    edit(planned, "requirements.md", REQUIREMENTS.replace("- [ ] M2", "- [x] M2") + "- [ ] M3 — more · Done when: user check\n")

    fire(stop_event(planned))

    assert "not committed" not in log_of(planned)


def test_a_committed_tick_in_a_project_inside_a_bigger_repo_is_fine(repo):
    sub = repo / "sub"
    write(sub, ".claude/gates.json", json.dumps({"test_command": PASSES, "source_globs": ["*.py"]}))
    write(sub, "requirements.md", REQUIREMENTS)
    write(sub, "tracking_log.md", TRACKING)
    commit_all(repo, "sub project")
    tick_m2(sub)
    commit_all(repo, "M2 done")

    fire(stop_event(sub))

    assert "not committed" not in log_of(sub)
    assert "ERROR" not in log_of(sub)


def test_a_failing_tick_is_not_asked_to_commit(planned):
    settings(planned, test_command=f'"{sys.executable}" -c "raise SystemExit(1)"')
    tick_m2(planned)

    fire(stop_event(planned))

    assert "not committed" not in log_of(planned)


# ---------- two sessions ----------

def seen_session(repo, session, seconds_ago):
    file = repo / ".claude" / "state" / "sessions.json"
    write(repo, ".claude/state/sessions.json", json.dumps({"seen": {session: time.time() - seconds_ago}}))
    return file


def test_a_second_open_session_is_warned_and_logged(planned, capsys):
    seen_session(planned, "s1", 120)

    brief = brief_of(planned, capsys, session="s2")

    assert "Warning: another session used this project 2 min ago" in brief
    assert "FLAG two-sessions another session used this project 2 min ago" in log_of(planned)


def test_a_session_seen_long_ago_is_not_open(planned, capsys):
    seen_session(planned, "s1", 3 * 60 * 60)

    assert "Warning" not in brief_of(planned, capsys, session="s2")


def test_the_same_session_is_not_a_second_one(planned, capsys):
    seen_session(planned, "s1", 60)

    assert "Warning" not in brief_of(planned, capsys, session="s1")


def end_event(repo, session="s1"):
    return {"hook_event_name": "SessionEnd", "session_id": session, "cwd": str(repo), "reason": "clear",
            "transcript_path": str(transcript_file(repo))}


def test_a_session_that_ended_is_not_open(planned, capsys):
    brief_of(planned, capsys, session="s1")
    fire(end_event(planned, "s1"))

    assert "Warning" not in brief_of(planned, capsys, session="s2")
    assert "two-sessions" not in log_of(planned)


def test_one_session_ending_leaves_another_open(planned, capsys):
    brief_of(planned, capsys, session="s1")
    brief_of(planned, capsys, session="s3")
    fire(end_event(planned, "s3"))

    assert "Warning" in brief_of(planned, capsys, session="s2")


def test_session_end_only_takes_the_session_off_the_list(planned):
    fire(end_event(planned, "s1"))

    assert log_of(planned) == ""
    assert not gate_core.notes_file(planned, "s1").exists()


def test_session_end_with_a_badly_shaped_sessions_file_says_why(planned):
    write(planned, ".claude/state/sessions.json", '{"seen": []}')

    fire(end_event(planned, "s1"))

    assert "sessions.json can't be used" in log_of(planned)
    assert "failed" not in log_of(planned)


def test_a_session_started_in_another_folder_is_not_put_on_the_list(planned, capsys, tmp_path):
    outside = edit_event(planned, "README.md", session="s1")
    outside["cwd"] = str(tmp_path / "elsewhere")

    fire(outside)

    assert "Warning" not in brief_of(planned, capsys, session="s2")


def test_a_session_started_in_an_inner_project_is_not_put_on_the_outer_list(planned, capsys):
    write(planned, "sub/.claude/gates.json", json.dumps({"test_command": PASSES}))
    inner = edit_event(planned, "README.md", session="s1")
    inner["cwd"] = str(planned / "sub")

    fire(inner)

    assert "Warning" not in brief_of(planned, capsys, session="s2")


@pytest.fixture
def inner(planned):
    """A second project inside the first, for a session that cds into it."""
    write(planned, "sub/.claude/gates.json", json.dumps({"test_command": PASSES}))
    return planned / "sub"


def test_after_a_cd_the_other_project_does_not_list_the_session(planned, inner, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(planned))
    moved = edit_event(planned, "sub/app.py", session="s1")
    moved["cwd"] = str(inner)
    fire(moved)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR")

    assert "Warning" not in brief_of(inner, capsys, session="s2")


def test_after_a_cd_the_first_project_still_lists_the_session(planned, inner, capsys, monkeypatch):
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(planned))
    moved = edit_event(planned, "app.py", session="s1")
    moved["cwd"] = str(inner)
    fire(moved)
    monkeypatch.delenv("CLAUDE_PROJECT_DIR")

    assert "Warning" in brief_of(planned, capsys, session="s2")


def test_session_end_after_a_cd_takes_the_session_off_its_first_project(planned, inner, capsys, monkeypatch):
    brief_of(planned, capsys, session="s1")
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(planned))
    fire(end_event(inner, "s1"))
    monkeypatch.delenv("CLAUDE_PROJECT_DIR")

    assert "Warning" not in brief_of(planned, capsys, session="s2")


def test_every_event_marks_the_session_as_open(planned, capsys):
    fire(edit_event(planned, "README.md", session="s1"))

    assert "Warning" in brief_of(planned, capsys, session="s2")


# ---------- the brief ----------

def test_the_brief_gives_the_current_milestone_and_now_working_on(planned, capsys):
    brief = brief_of(planned, capsys)

    assert "Current milestone: - [ ] M2 — add the totals · Done when: tests/test_app.py::test_total passes." in brief
    assert "Now working on: M2: started on totals." in brief


def test_the_brief_says_when_there_are_no_milestones(repo, capsys):
    assert "No milestones yet in requirements.md." in brief_of(repo, capsys)


def test_the_brief_says_when_every_milestone_is_ticked(planned, capsys):
    write(planned, "requirements.md", REQUIREMENTS.replace("- [ ] M2", "- [x] M2"))

    assert "Every milestone is ticked." in brief_of(planned, capsys)


# ---------- safety ----------

def test_a_broken_requirements_file_is_read_without_a_crash(planned):
    fire(start_event(planned))
    (planned / "requirements.md").write_bytes(b"\xff\xfe- [ ] M2 \x00 broken")

    fire(edit_event(planned, "app.py"))
    fire(edit_event(planned, "requirements.md", name="PostToolUse"))

    assert "WOULD-BLOCK no-milestones app.py: requirements.md holds no milestone yet" in log_of(planned)
    assert "NOTED list-change M2 removed" in log_of(planned)
    assert "failed" not in log_of(planned)


@pytest.mark.parametrize("saved", ['{"seen": []}', '{"seen": {"s1": "x"}}', '{"seen": {"s1": null}}', '[]'])
def test_a_badly_shaped_sessions_file_starts_again_and_the_checks_still_run(planned, capsys, saved):
    write(planned, ".claude/state/sessions.json", saved)

    brief = brief_of(planned, capsys, session="s2")

    assert "Current milestone: - [ ] M2" in brief
    assert "Warning" not in brief
    assert "failed" not in log_of(planned)
    assert "sessions.json can't be" in log_of(planned)


def test_the_log_never_holds_milestone_text(planned):
    edit(planned, "requirements.md", REQUIREMENTS.replace("add the totals", "secret plan words"))

    assert "secret plan words" not in log_of(planned)
    assert gate_core.project_log(planned).is_file()


# ---------- block mode ----------

FAILS = f'"{sys.executable}" -c "raise SystemExit(1)"'
UNTICK_M1 = REQUIREMENTS.replace("- [x] M1", "- [ ] M1")


def test_watch_mode_checks_requirements_before_the_edit_and_lets_it_through(planned):
    assert fire(write_event(planned, "requirements.md", UNTICK_M1)) == 0
    assert "WOULD-BLOCK list-change M1 unticked, it was ticked" in log_of(planned)


def test_block_mode_refuses_a_change_to_a_ticked_milestone_before_it_lands(planned):
    settings(planned, mode="block")

    assert fire(write_event(planned, "requirements.md", UNTICK_M1)) == 2
    assert "BLOCKED list-change M1 unticked, it was ticked" in log_of(planned)


def test_block_mode_checks_an_edit_on_the_text_it_would_write(planned):
    settings(planned, mode="block")
    event = edit_event(planned, "requirements.md")
    event["tool_input"].update(old_string="read the file", new_string="read two files")

    assert fire(event) == 2
    assert "BLOCKED list-change M1 reworded, it was ticked" in log_of(planned)


def test_an_edit_whose_old_text_is_missing_is_left_to_fail_on_its_own(planned):
    settings(planned, mode="block")
    event = edit_event(planned, "requirements.md")
    event["tool_input"].update(old_string="not in the file", new_string="x")

    assert fire(event) == 0


def test_block_mode_lets_a_new_milestone_through(planned):
    settings(planned, mode="block")

    assert fire(write_event(planned, "requirements.md", REQUIREMENTS + "- [ ] M3 — more · Done when: user check\n")) == 0


def test_block_mode_refuses_a_tick_whose_named_tests_fail(planned):
    settings(planned, mode="block", test_command=FAILS)

    assert fire(write_event(planned, "requirements.md", REQUIREMENTS.replace("- [ ] M2", "- [x] M2"))) == 2
    assert "BLOCKED tick-proof M2: named tests red" in log_of(planned)


def test_block_mode_lets_a_tick_with_passing_named_tests_through(planned):
    settings(planned, mode="block")

    assert fire(write_event(planned, "requirements.md", REQUIREMENTS.replace("- [ ] M2", "- [x] M2"))) == 0


def test_a_tick_checked_before_the_edit_is_not_tested_again_after_it(planned):
    settings(planned, test_command=COUNTS_RUNS)

    tick_m2(planned)

    assert (planned / "runs.txt").read_text() == "x"


def test_a_tick_made_outside_the_edit_tools_is_still_checked_after(planned):
    fire(start_event(planned))
    write(planned, "requirements.md", REQUIREMENTS.replace("- [ ] M2", "- [x] M2"))

    fire(write_event(planned, "requirements.md", "", name="PostToolUse"))

    assert "NOTED tick-proof M2: named tests green" in log_of(planned)


def test_block_mode_refuses_an_edit_after_a_tick(planned, capsys):
    settings(planned, mode="block")
    tick_m2(planned)

    assert fire(edit_event(planned, "app.py")) == 2
    assert "one-milestone" in capsys.readouterr().err


def test_block_mode_refuses_a_code_edit_on_main(planned, capsys):
    settings(planned, mode="block")
    git(planned, "switch", "-q", "main")

    assert fire(edit_event(planned, "app.py")) == 2
    assert "git switch -c" in capsys.readouterr().err


def test_your_quick_fix_opens_a_code_edit_on_main_in_block_mode(planned):
    settings(planned, mode="block")
    git(planned, "switch", "-q", "main")
    assert fire(edit_event(planned, "tests/test_app.py")) == 2

    typed(planned, "quick fix")

    assert fire(edit_event(planned, "tests/test_app.py")) == 0


def test_a_quick_fix_still_needs_a_test_first_in_block_mode(planned):
    settings(planned, mode="block")
    git(planned, "switch", "-q", "main")
    typed(planned, "quick fix")

    assert fire(edit_event(planned, "app.py")) == 2
    assert "BLOCKED test-first app.py" in log_of(planned)


def test_block_mode_sends_an_unfinished_session_back_once(planned, capsys):
    settings(planned, mode="block")
    fire(start_event(planned))
    edit(planned, "app.py", "VALUE = 2\n")
    capsys.readouterr()

    assert fire(stop_event(planned)) == 2
    assert "Now working on" in capsys.readouterr().err
    assert fire({**stop_event(planned), "stop_hook_active": True}) == 0
    assert ("WOULD-BLOCK unfinished-session code changed, with no tick and no new line under Now working on, "
            "stopped anyway after one nudge") in log_of(planned)


def test_block_mode_lets_a_finished_session_stop(planned):
    settings(planned, mode="block")
    fire(start_event(planned))
    edit(planned, "app.py", "VALUE = 2\n")
    edit(planned, "tracking_log.md", TRACKING.replace("started on totals.", "started on totals. Sums done."))

    assert fire(stop_event(planned)) == 0


# ---------- review round 1 ----------

def test_claudes_edit_is_judged_against_the_file_as_it_is_now(planned):
    settings(planned, mode="block")
    fire(start_event(planned))
    yours = REQUIREMENTS.replace("read the file", "read two files")
    write(planned, "requirements.md", yours)

    assert fire(write_event(planned, "requirements.md", yours + "- [ ] M3 — more · Done when: user check\n")) == 0


def test_a_change_made_outside_claude_is_still_logged_after_the_next_edit(planned):
    fire(start_event(planned))
    yours = REQUIREMENTS.replace("read the file", "read two files")
    write(planned, "requirements.md", yours)

    edit(planned, "requirements.md", yours + "- [ ] M3 — more · Done when: user check\n")

    assert "WOULD-BLOCK list-change M1 reworded, it was ticked" in log_of(planned)


def test_a_refused_edit_leaves_no_line_for_changes_that_never_landed(planned):
    settings(planned, mode="block")
    both = UNTICK_M1 + "- [ ] M3 — more · Done when: user check\n"

    assert fire(write_event(planned, "requirements.md", both)) == 2
    assert "M3 added" not in log_of(planned)


def test_a_skipped_check_before_an_edit_is_logged_and_forgets_the_tested_tick(planned):
    settings(planned, test_command=COUNTS_RUNS)
    ticked = REQUIREMENTS.replace("- [ ] M2", "- [x] M2")
    fire(write_event(planned, "requirements.md", ticked))
    missing = edit_event(planned, "requirements.md")
    missing["tool_input"].update(old_string="not in the file", new_string="x")

    fire(missing)
    write(planned, "requirements.md", ticked)
    fire(write_event(planned, "requirements.md", ticked, name="PostToolUse"))

    assert "requirements.md checked only after the edit: its old text isn't in the file" in log_of(planned)
    assert (planned / "runs.txt").read_text() == "xx"


# ---------- review round 2 ----------

def pre_commit(repo, monkeypatch, claude=True):
    if claude:
        monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.chdir(repo)
    return gates.main(args=["pre-commit"])


@pytest.mark.parametrize("text, what", [(UNTICK_M1, "unticked"),
                                        (REQUIREMENTS.replace("read the file", "read two files"), "reworded")])
def test_claudes_commit_that_changes_a_ticked_milestone_is_refused(planned, monkeypatch, text, what):
    settings(planned, mode="block")
    write(planned, "requirements.md", text)
    git(planned, "add", "requirements.md")

    assert pre_commit(planned, monkeypatch) == 2
    assert f"BLOCKED list-change M1 {what}, it was ticked, in this commit" in log_of(planned)


def test_claudes_commit_that_deletes_requirements_is_refused(planned, monkeypatch):
    settings(planned, mode="block")
    git(planned, "rm", "-q", "requirements.md")

    assert pre_commit(planned, monkeypatch) == 2
    assert "BLOCKED list-change M1 removed, it was ticked, in this commit" in log_of(planned)


def test_a_commit_that_only_adds_a_milestone_is_fine(planned, monkeypatch):
    settings(planned, mode="block")
    write(planned, "requirements.md", REQUIREMENTS + "- [ ] M3 — more · Done when: user check\n")
    git(planned, "add", "requirements.md")

    assert pre_commit(planned, monkeypatch) == 0
    assert "list-change" not in log_of(planned)


def test_your_own_commit_of_a_changed_ticked_milestone_is_logged(planned, monkeypatch):
    settings(planned, mode="block")
    write(planned, "requirements.md", UNTICK_M1)
    git(planned, "add", "requirements.md")

    assert pre_commit(planned, monkeypatch, claude=False) == 0
    assert "WOULD-BLOCK list-change M1 unticked, it was ticked, in this commit" in log_of(planned)


def test_a_tick_you_make_yourself_does_not_lock_the_session(planned):
    settings(planned, mode="block")
    fire(start_event(planned))
    write(planned, "requirements.md", REQUIREMENTS.replace("- [ ] M2", "- [x] M2"))

    assert fire(edit_event(planned, "tests/test_app.py")) == 0
    assert "one-milestone" not in log_of(planned)


def test_a_tick_you_make_yourself_does_not_count_as_a_first_tick(planned):
    settings(planned, mode="block")
    more = REQUIREMENTS + "- [ ] M3 — more · Done when: tests/test_app.py passes\n"
    write(planned, "requirements.md", more)
    commit_all(planned, "M3")
    fire(start_event(planned))
    yours = more.replace("- [ ] M2", "- [x] M2")
    write(planned, "requirements.md", yours)

    assert fire(write_event(planned, "requirements.md", yours.replace("- [ ] M3", "- [x] M3"))) == 0


def test_block_mode_refuses_a_second_tick_before_it_lands(planned):
    settings(planned, mode="block")
    more = REQUIREMENTS + "- [ ] M3 — more · Done when: tests/test_app.py passes\n"
    edit(planned, "requirements.md", more)
    edit(planned, "requirements.md", more.replace("- [ ] M2", "- [x] M2"))

    ticked_both = more.replace("- [ ] M2", "- [x] M2").replace("- [ ] M3", "- [x] M3")
    assert fire(write_event(planned, "requirements.md", ticked_both)) == 2
    assert "BLOCKED one-milestone M3 ticked, but M2 was already ticked this session" in log_of(planned)


# ---------- review round 3 ----------

def test_a_tick_claude_makes_again_after_an_outside_untick_counts_as_claudes(planned):
    settings(planned, mode="block")
    ticked = REQUIREMENTS.replace("- [ ] M2", "- [x] M2")
    write(planned, "requirements.md", ticked)
    fire(start_event(planned))
    write(planned, "requirements.md", REQUIREMENTS)

    edit(planned, "requirements.md", ticked)

    assert "NOTED tick-proof M2: named tests green" in log_of(planned)
    assert fire(edit_event(planned, "tests/test_app.py")) == 2
    assert "BLOCKED one-milestone tests/test_app.py: M2 ticked this session" in log_of(planned)


def test_claude_ticking_the_same_milestone_again_is_not_a_second_tick(planned):
    settings(planned, mode="block")
    ticked = REQUIREMENTS.replace("- [ ] M2", "- [x] M2")
    tick_m2(planned)
    write(planned, "requirements.md", REQUIREMENTS)

    edit(planned, "requirements.md", ticked)

    assert "M2 ticked, but M2" not in log_of(planned)
    assert fire(edit_event(planned, "tests/test_app.py")) == 2
    assert "tests/test_app.py: M2 ticked this session" in log_of(planned)


def test_a_tick_from_an_edit_checked_only_after_it_still_counts_as_claudes(planned):
    settings(planned, mode="block")
    ticked = REQUIREMENTS.replace("- [ ] M2", "- [x] M2")
    missing = edit_event(planned, "requirements.md")
    missing["tool_input"].update(old_string="not in the file", new_string="x")
    fire(missing)
    write(planned, "requirements.md", ticked)

    fire(write_event(planned, "requirements.md", ticked, name="PostToolUse"))

    assert fire(edit_event(planned, "tests/test_app.py")) == 2


# ---------- review round 5 ----------

def test_your_tick_stays_out_of_claudes_count_when_the_check_before_is_skipped(planned):
    settings(planned, mode="block")
    fire(start_event(planned))
    yours = REQUIREMENTS.replace("- [ ] M2", "- [x] M2")
    write(planned, "requirements.md", yours)
    missing = edit_event(planned, "requirements.md")
    missing["tool_input"].update(old_string="not in the file", new_string="x")
    fire(missing)
    write(planned, "requirements.md", yours + "\nNotes.\n")

    fire(write_event(planned, "requirements.md", yours + "\nNotes.\n", name="PostToolUse"))

    assert fire(edit_event(planned, "tests/test_app.py")) == 0
