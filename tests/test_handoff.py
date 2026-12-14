"""handoff.py: the handoff file's agreed shape, its tick boxes, the time stamp (setup rethink M10).

Made-up project only. The stamp is the brain's New York stamp (second_brain.stamp).
"""
import stat
from datetime import datetime, timezone
from pathlib import Path

import pytest

import handoff

NOW = datetime(2026, 12, 14, 14, 12, tzinfo=timezone.utc)       # 12/14/2026 09:12 EST

GOOD = """# HANDOFF: garden-planner
Written (the hook fills this in). True then: check the code before acting.
This session: drew the watering list page.

## Now working on
The watering list page.

## Next up
- [x] Draw the watering list
- [ ] Add a sort button
- [ ] Show the next watering day

## Last update
- 2026-12-14 — watering list drawn
  with a made-up plant list

## Watch out
The plant names come from a made-up CSV.

## Files that matter
- garden.py

## Open, Claude's ideas
- A week view.
"""


def without(text, line):
    assert line in text
    return text.replace(line, "")


# ---------- problems ----------

def test_the_agreed_shape_has_no_problems():
    assert handoff.problems(GOOD) == []


@pytest.mark.parametrize("heading", ["## Now working on", "## Next up", "## Last update", "## Watch out",
                                     "## Files that matter", "## Open, Claude's ideas"])
def test_each_missing_heading_is_a_problem(heading):
    found = handoff.problems(without(GOOD, heading + "\n"))
    assert any(heading in problem for problem in found)


def test_a_missing_title_is_a_problem():
    found = handoff.problems(without(GOOD, "# HANDOFF: garden-planner\n"))
    assert any("# HANDOFF: <name>" in problem for problem in found)


def test_a_missing_written_line_is_a_problem():
    found = handoff.problems(without(GOOD, "Written (the hook fills this in). True then: check the code before acting.\n"))
    assert any("Written" in problem for problem in found)


def test_a_missing_this_session_line_is_a_problem():
    found = handoff.problems(without(GOOD, "This session: drew the watering list page.\n"))
    assert any("This session:" in problem for problem in found)


def test_headings_out_of_order_are_a_problem():
    swapped = GOOD.replace("## Watch out", "## TEMP").replace("## Files that matter", "## Watch out") \
                  .replace("## TEMP", "## Files that matter")
    found = handoff.problems(swapped)
    assert any("order" in problem for problem in found)


def test_next_up_without_a_box_is_a_problem():
    text = GOOD.replace("- [x] Draw the watering list\n- [ ] Add a sort button\n- [ ] Show the next watering day\n",
                        "Draw the watering list\n")
    found = handoff.problems(text)
    assert any("tick box" in problem for problem in found)


def test_a_box_in_another_section_does_not_count_for_next_up():
    text = GOOD.replace("- [x] Draw the watering list\n- [ ] Add a sort button\n- [ ] Show the next watering day\n",
                        "nothing yet\n").replace("- A week view.", "- [ ] A week view.")
    assert any("tick box" in problem for problem in handoff.problems(text))


@pytest.mark.parametrize("line", ["- 14/12/2026 — watering list drawn", "- watering list drawn",
                                  "- 2026-12-14: watering list drawn", "14/12/2026 — no bullet"])
def test_a_last_update_line_without_the_date_shape_is_a_problem(line):
    text = GOOD.replace("- 2026-12-14 — watering list drawn", line)
    found = handoff.problems(text)
    assert any("Last update" in problem and "YYYY-MM-DD — " in problem for problem in found)


def test_an_empty_last_update_is_fine():
    text = GOOD.replace("- 2026-12-14 — watering list drawn\n  with a made-up plant list\n", "")
    assert handoff.problems(text) == []


def test_a_secret_is_a_problem_and_is_never_repeated():
    token = "xoxp-" + "1234567890-1234567890-abcdefabcdef"
    found = handoff.problems(GOOD.replace("A week view.", f"use {token}"))
    assert any("token" in problem for problem in found)
    assert not any(token in problem for problem in found)


def test_windows_line_endings_are_read_the_same():
    assert handoff.problems(GOOD.replace("\n", "\r\n")) == []


# ---------- boxes and name ----------

def test_boxes_lists_open_and_ticked_under_next_up_only():
    text = GOOD.replace("- A week view.", "- [ ] not a box here")
    assert handoff.boxes(text) == (["Add a sort button", "Show the next watering day"], ["Draw the watering list"])


def test_a_capital_x_is_ticked():
    assert handoff.boxes(GOOD.replace("- [x]", "- [X]"))[1] == ["Draw the watering list"]


def test_name_of_reads_the_title():
    assert handoff.name_of(GOOD) == "garden-planner"
    assert handoff.name_of("no title") == ""


# ---------- the stamp ----------

def test_stamp_written_puts_the_real_new_york_time():
    stamped = handoff.stamp_written(GOOD, NOW)
    assert "Written 12/14/2026 09:12 EST. True then: check the code before acting.\n" in stamped
    assert stamped.replace("Written 12/14/2026 09:12 EST.", "Written (the hook fills this in).") == GOOD


def test_stamp_written_replaces_an_old_stamp():
    old = handoff.stamp_written(GOOD, datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc))
    assert "Written 12/14/2026 09:12 EST." in handoff.stamp_written(old, NOW)


# ---------- which files are handoffs ----------

@pytest.mark.parametrize("path, expected", [
    ("/x/garden/handoffs/HANDOFF.md", True),
    ("/x/garden/handoffs/HANDOFF-new.md", True),
    (r"C:\x\garden\handoffs\HANDOFF.md", True),
    ("/x/garden/HANDOFF.md", False),
    ("/x/garden/handoffs/notes.md", False),
    ("/x/garden/COMPLETED_HANDOFFS/handoff-20261214-0912.md", False),
])
def test_is_handoff_file(path, expected):
    assert handoff.is_handoff_file(path) is expected


def test_a_last_update_line_without_a_bullet_is_fine():
    """Review 2026-12-14: the starter handoff, the tick text and the skills all write 'YYYY-MM-DD — x' with no
    bullet, and the card reads both. The check asked for '- ' and refused every one of them."""
    assert handoff.problems(GOOD.replace("- 2026-12-14 — watering list drawn", "2026-12-14 — watering list drawn")) == []


def test_a_last_update_line_without_a_date_is_still_a_problem():
    found = handoff.problems(GOOD.replace("- 2026-12-14 — watering list drawn", "watering list drawn"))
    assert any("YYYY-MM-DD" in problem for problem in found)


def test_the_starter_handoff_of_clear_ticket_has_the_agreed_shape():
    """The first handoff a ticket folder gets must pass the guard that checks every later one."""
    import re
    starter = (Path(__file__).resolve().parent.parent / "ticket-flow" / "skills" / "clear-ticket"
               / "STARTER-FILES.md").read_text(encoding="utf-8")
    text = re.search(r"`handoffs/HANDOFF\.md`:\s*```markdown\n(.*?)```", starter, flags=re.S).group(1)
    filled = text.replace("<TICKET-KEY>", "DEMO-42").replace("YYYY-MM-DD", "2026-12-14")
    assert handoff.problems(filled) == []


# ---------- after a Write: stamp + .gitignore ----------

def repo_with_handoff(tmp_path, text=GOOD, name="HANDOFF.md"):
    folder = tmp_path / "garden"
    (folder / "handoffs").mkdir(parents=True)
    file = folder / "handoffs" / name
    file.write_text(text, encoding="utf-8")
    return folder, file


def test_after_write_stamps_the_file_and_says_read_it_again(tmp_path):
    folder, file = repo_with_handoff(tmp_path)
    said = handoff.after_write(file, NOW)
    assert "Written 12/14/2026 09:12 EST." in file.read_text(encoding="utf-8")
    assert "Read" in said and "again" in said


def test_after_write_adds_the_three_gitignore_lines_once(tmp_path):
    folder, file = repo_with_handoff(tmp_path)
    (folder / ".gitignore").write_text("*.pyc", encoding="utf-8")         # no line break at the end
    first = handoff.after_write(file, NOW)
    second = handoff.after_write(file, NOW)
    lines = (folder / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert lines[0] == "*.pyc"
    for line in handoff.IGNORES:
        assert lines.count(line) == 1
    assert ".gitignore" in first and ".gitignore" not in second


def test_after_write_makes_no_gitignore_when_there_is_none(tmp_path):
    """Review 2026-12-14: a .gitignore holding only the handoff lines made clear-ticket skip its starter .gitignore
    ("never overwrite one that is already there"), so a new ticket never ignored .env, .claude/ or *.csv.
    The starter .gitignore holds the handoff lines; an older one gets them at session start."""
    folder, file = repo_with_handoff(tmp_path)
    said = handoff.after_write(file, NOW)
    assert not (folder / ".gitignore").exists()
    assert ".gitignore" not in said


def test_after_write_that_only_adds_the_gitignore_lines_says_so_with_no_space_in_front(tmp_path):
    folder, file = repo_with_handoff(tmp_path, text="## Now working on\nM2\n")       # no Written line: no stamp
    (folder / ".gitignore").write_text("*.pyc\n", encoding="utf-8")
    said = handoff.after_write(file, NOW)
    assert said.startswith("Added handoffs/HANDOFF.md")


def test_after_write_without_a_written_line_changes_nothing_and_says_nothing(tmp_path):
    """Review 2026-12-14: an older handoff has no Written line; "Stamped ... read the file again" was not true."""
    old_shape = "## Now working on\nM2\n\n## Next up\nM3\n\n## Last update\n2026-12-14 — M1 ticked\n"
    folder, file = repo_with_handoff(tmp_path, text=old_shape)
    (folder / ".gitignore").write_text("".join(f"{line}\n" for line in handoff.IGNORES), encoding="utf-8")
    before = file.stat().st_mtime_ns
    assert handoff.after_write(file, NOW) == ""
    assert file.read_text(encoding="utf-8") == old_shape and file.stat().st_mtime_ns == before


def test_after_write_counts_a_gitignore_line_with_a_leading_slash(tmp_path):
    folder, file = repo_with_handoff(tmp_path)
    (folder / ".gitignore").write_text("/handoffs/HANDOFF.md\n", encoding="utf-8")
    handoff.after_write(file, NOW)
    lines = (folder / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "handoffs/HANDOFF.md" not in lines and "handoffs/HANDOFF-new.md" in lines


def test_after_write_counts_a_folder_line_without_its_last_slash(tmp_path):
    """Git reads COMPLETED_HANDOFFS and COMPLETED_HANDOFFS/ the same here; so does the session-start hook."""
    folder, file = repo_with_handoff(tmp_path)
    (folder / ".gitignore").write_text("COMPLETED_HANDOFFS\n", encoding="utf-8")
    handoff.after_write(file, NOW)
    lines = (folder / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "COMPLETED_HANDOFFS/" not in lines and "handoffs/HANDOFF.md" in lines


def test_after_write_keeps_windows_line_endings(tmp_path):
    folder, file = repo_with_handoff(tmp_path)
    file.write_bytes(GOOD.replace("\n", "\r\n").encode("utf-8"))
    handoff.after_write(file, NOW)
    data = file.read_bytes()
    assert b"\r\r\n" not in data and b"Written 12/14/2026 09:12 EST." in data


def test_after_write_on_a_missing_file_says_nothing(tmp_path):
    assert handoff.after_write(tmp_path / "gone" / "handoffs" / "HANDOFF.md", NOW) == ""


def test_after_write_on_a_locked_file_says_so_plainly(tmp_path, monkeypatch):
    folder, file = repo_with_handoff(tmp_path)

    def locked(*_args, **_kwargs):
        raise PermissionError("locked")

    monkeypatch.setattr(handoff, "write_text", locked)
    said = handoff.after_write(file, NOW)
    assert "Couldn't" in said and "another program" in said


@pytest.mark.skipif(not hasattr(stat, "S_IREAD"), reason="needs file modes")
def test_after_write_with_a_read_only_gitignore_says_so(tmp_path):
    folder, file = repo_with_handoff(tmp_path)
    gitignore = folder / ".gitignore"
    gitignore.write_text("*.pyc\n", encoding="utf-8")
    gitignore.chmod(stat.S_IREAD)
    try:
        said = handoff.after_write(file, NOW)
    finally:
        gitignore.chmod(stat.S_IREAD | stat.S_IWRITE)
    assert "Couldn't" in said and ".gitignore" in said
    assert "Written 12/14/2026 09:12 EST." in file.read_text(encoding="utf-8")


def test_handoff_paths_are_compared_as_paths(tmp_path):
    folder, file = repo_with_handoff(tmp_path, name="HANDOFF-new.md")
    assert handoff.is_handoff_file(Path(file))


# ---------- the ticket hook after a Write ----------

def after_edit_event(file, tool="Write"):
    return {"hook_event_name": "PostToolUse", "session_id": "s1", "cwd": str(file.parent.parent),
            "tool_name": tool, "tool_input": {"file_path": str(file), "content": "x"}}


def test_the_after_edit_hook_stamps_a_written_handoff(tmp_path):
    import work_repos_hooks as hooks
    folder, file = repo_with_handoff(tmp_path, name="HANDOFF-new.md")
    said = hooks.after_edit(after_edit_event(file), NOW)
    assert "Written 12/14/2026 09:12 EST." in file.read_text(encoding="utf-8")
    assert "Read the file again" in said


def test_the_after_edit_hook_does_not_stamp_an_edit(tmp_path):
    import work_repos_hooks as hooks
    folder, file = repo_with_handoff(tmp_path)
    assert hooks.after_edit(after_edit_event(file, tool="Edit"), NOW) == ""
    assert "(the hook fills this in)" in file.read_text(encoding="utf-8")
    assert not (folder / ".gitignore").exists()
