"""Start and close in a repo (setup rethink M11).

Session start shows what the handoff is about and its open boxes; one start text is at most 10,000 characters,
the start-up note slot first. The last tick, or `done`, starts the close; Stop refuses once while the close is not
finished; a finished close writes the saved mark the status line reads. The parts that change or refuse run unless
the repo's .claude/gates.json says "new_guards": "off" or can't be read; no gates.json = on (final review must-fix 1).

Made-up repo in tmp_path, fake hook JSON, a made-up Claude folder (CLAUDE_CONFIG_DIR).
"""
import json
import os
from datetime import datetime

import pytest

import handoff
import work_repos_hooks as hooks
from test_door import door
from test_handoff import GOOD

NOW = datetime(2026, 12, 14, 9, 12)
SESSION = "session-11"
ALL_TICKED = GOOD.replace("- [ ]", "- [x]")


@pytest.fixture
def claude(tmp_path, monkeypatch):
    folder = tmp_path / "claude-home"
    folder.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


def make_repo(tmp_path, text=GOOD, flow=True):
    """A made-up git repo with a handoff (text=None: none). flow: True = the switch on, False = "off",
    None = no gates.json (on), any text = that text as its gates.json."""
    repo = tmp_path / "garden"
    (repo / ".git").mkdir(parents=True)
    (repo / ".claude").mkdir()
    if isinstance(flow, bool):
        flow = json.dumps({"new_guards": "on" if flow else "off"})
    if flow is not None:
        (repo / ".claude" / "gates.json").write_text(flow, encoding="utf-8")
    if text is not None:
        (repo / "handoffs").mkdir()
        (repo / "handoffs" / "HANDOFF.md").write_text(text, encoding="utf-8")
    return repo


def settings_for(tmp_path):
    """settings.ini as at work: a projects folder, a work_repos folder (the made-up repo is outside it)."""
    for name in ("projects", "work_repos"):
        (tmp_path / name).mkdir(exist_ok=True)
    return {"projects_folder": str(tmp_path / "projects"), "work_repos_folder": str(tmp_path / "work_repos"),
            "brain_folder": str(tmp_path / "_2nd_brain")}


def start(tmp_path, repo):
    settings = settings_for(tmp_path)
    return hooks.session_start({"cwd": str(repo), "source": "startup", "session_id": SESSION}, settings, NOW)[0]


def tick_edit(repo, text):
    """Claude's Edit of handoffs/HANDOFF.md has run: the file holds text now."""
    file = repo / "handoffs" / "HANDOFF.md"
    file.write_text(text, encoding="utf-8")
    event = {"hook_event_name": "PostToolUse", "tool_name": "Edit", "session_id": SESSION, "cwd": str(repo),
             "tool_input": {"file_path": str(file)}}
    return hooks.after_edit(event, NOW)


def typed(repo, words):
    event = {"hook_event_name": "UserPromptSubmit", "prompt": words, "session_id": SESSION, "cwd": str(repo)}
    return hooks.prompt(event, NOW)


def stop(tmp_path, repo, active=False):
    settings = settings_for(tmp_path)
    event = {"hook_event_name": "Stop", "session_id": SESSION, "cwd": str(repo), "stop_hook_active": active}
    return hooks.stop(event, settings, NOW)[1]


def saved(claude):
    return (claude / "state" / "saved" / SESSION).is_file()


# ---------- session start ----------

def test_start_shows_what_the_handoff_is_about_and_its_open_boxes_only(tmp_path, claude):
    context = start(tmp_path, make_repo(tmp_path))
    assert "This session: drew the watering list page." in context
    assert "- Add a sort button\n- Show the next watering day" in context
    assert "Draw the watering list" not in context                     # a ticked box is done: not shown


def test_start_shows_the_handoff_without_the_switch_too(tmp_path, claude):
    """Only words: the handoff summary runs wherever handoffs/HANDOFF.md exists (decision 2)."""
    context = start(tmp_path, make_repo(tmp_path, flow=False))
    assert "This session: drew the watering list page." in context


def test_start_without_a_handoff_offers_boxes_and_writes_after_his_ok(tmp_path, claude):
    context = start(tmp_path, make_repo(tmp_path, text=None))
    assert "3-5" in context and "handoffs/HANDOFF.md" in context and "ok" in context


def test_start_without_a_handoff_and_without_the_switch_says_nothing_about_it(tmp_path, claude):
    context = start(tmp_path, make_repo(tmp_path, text=None, flow=False))
    assert "HANDOFF" not in context


def test_start_outside_a_repo_has_no_handoff_part(tmp_path, claude):
    folder = tmp_path / "desk"
    folder.mkdir()
    assert "HANDOFF" not in start(tmp_path, folder)


def test_a_start_text_too_long_is_cut_to_10000_with_the_note_slot_first():
    note = "Start-up note: " + "n" * 500
    parts = [(note, None), ("h" * 3000, "handoffs/HANDOFF.md"), ("m" * 2500, "people/me.md"),
             ("r" * 2000, None), ("i" * 4000, "_2nd_brain/index.md")]
    assert sum(len(text) for text, _ in parts) > 12_000
    text = handoff.assemble(parts)
    assert len(text) <= 10_000
    assert text.startswith(note)
    assert "h" * 3000 in text and "m" * 2500 in text                    # cut from the end, not the front
    assert "read _2nd_brain/index.md yourself" in text


def test_a_start_text_that_fits_is_kept_whole_and_in_order():
    assert handoff.assemble([("", None), ("one", "a.md"), ("two", None)]) == "one\n\ntwo"


def test_a_first_part_bigger_than_the_limit_is_cut_with_its_read_line():
    text = handoff.assemble([("x" * 12_000, "handoffs/HANDOFF.md")])
    assert len(text) <= 10_000 and text.endswith("read handoffs/HANDOFF.md yourself.")


def test_a_huge_handoff_keeps_the_session_start_under_10000(tmp_path, claude):
    huge = GOOD.replace("- [ ] Add a sort button", "\n".join(f"- [ ] step {n} " + "s" * 80 for n in range(200)))
    assert len(start(tmp_path, make_repo(tmp_path, text=huge))) <= 10_000


# ---------- the last tick ----------

def test_the_last_tick_hands_the_close_once(tmp_path, claude):
    repo = make_repo(tmp_path)
    said = tick_edit(repo, ALL_TICKED)
    assert "brain_save.py" in said and "HANDOFF-new.md" in said and "swap_handoff.py" in said
    assert "Is garden-planner finished?" in said and "Session ended, start a new one" in said
    assert said.index("brain_save.py") < said.index("HANDOFF-new.md")          # facts first, then the new handoff
    assert "swap_handoff.py" not in tick_edit(repo, ALL_TICKED)                 # once


def test_a_tick_that_leaves_a_box_open_is_no_close(tmp_path, claude):
    repo = make_repo(tmp_path)
    assert "swap_handoff.py" not in tick_edit(repo, GOOD.replace("- [ ] Add", "- [x] Add"))


def test_the_last_tick_without_the_switch_is_no_close(tmp_path, claude):
    repo = make_repo(tmp_path, flow=False)
    assert "swap_handoff.py" not in tick_edit(repo, ALL_TICKED)
    assert stop(tmp_path, repo) == ""


def test_the_last_tick_with_no_gates_json_hands_the_close(tmp_path, claude):
    """Every work ticket has no gates.json (ticket_start.py makes none): the flow is on there."""
    said = tick_edit(make_repo(tmp_path, flow=None), ALL_TICKED)
    assert "swap_handoff.py" in said and "Session ended, start a new one" in said


def test_the_last_tick_with_a_broken_gates_json_is_no_close(tmp_path, claude):
    assert "swap_handoff.py" not in tick_edit(make_repo(tmp_path, flow="{not json"), ALL_TICKED)


def test_ticking_the_new_handoff_is_no_close(tmp_path, claude):
    repo = make_repo(tmp_path)
    new = repo / "handoffs" / "HANDOFF-new.md"
    new.write_text(ALL_TICKED, encoding="utf-8")
    event = {"hook_event_name": "PostToolUse", "tool_name": "Edit", "session_id": SESSION, "cwd": str(repo),
             "tool_input": {"file_path": str(new)}}
    assert "swap_handoff.py" not in hooks.after_edit(event, NOW)


# ---------- done ----------

@pytest.mark.parametrize("words", ["done", "Done", "DONE.", "done!"])
def test_done_hands_the_early_close(tmp_path, claude, words):
    said = typed(make_repo(tmp_path), words)
    assert "## Now working on" in said and "## Last update" in said and "2026-12-14 — " in said
    assert "brain_save.py" in said and "Session ended, start a new one" in said
    assert "swap_handoff.py" not in said                                 # a box is open: the handoff stays


@pytest.mark.parametrize("words", ["done with the page?", "not done", "/done"])
def test_other_words_are_no_close(tmp_path, claude, words):
    assert "Session ended" not in typed(make_repo(tmp_path), words)


def test_done_without_the_switch_is_no_close(tmp_path, claude):
    assert "Session ended" not in typed(make_repo(tmp_path, flow=False), "done")


def test_done_with_no_gates_json_hands_the_close(tmp_path, claude):
    assert "Session ended, start a new one" in typed(make_repo(tmp_path, flow=None), "done")


def test_done_outside_a_repo_is_no_close_here(tmp_path, claude):
    folder = tmp_path / "desk"
    folder.mkdir()
    assert "Session ended" not in typed(folder, "done")


def test_done_with_every_box_ticked_hands_the_last_tick_close(tmp_path, claude):
    said = typed(make_repo(tmp_path, text=ALL_TICKED), "done")
    assert "swap_handoff.py" in said and "HANDOFF-new.md" in said


def test_done_without_a_handoff_asks_for_one(tmp_path, claude):
    said = typed(make_repo(tmp_path, text=None), "done")
    assert "handoffs/HANDOFF.md" in said and "Session ended, start a new one" in said


def test_done_from_a_folder_below_the_repo(tmp_path, claude):
    repo = make_repo(tmp_path)
    (repo / "tests").mkdir()
    assert "Session ended" in typed(repo / "tests", "done")


# ---------- Stop refuses once ----------

def test_stop_refuses_once_while_the_close_is_not_finished(tmp_path, claude):
    repo = make_repo(tmp_path)
    tick_edit(repo, ALL_TICKED)
    first = stop(tmp_path, repo)
    assert "close" in first and "swap_handoff.py" in first
    assert stop(tmp_path, repo) == ""                                    # then it lets go
    assert not saved(claude)


def test_stop_never_refuses_when_stop_hook_active(tmp_path, claude):
    repo = make_repo(tmp_path)
    typed(repo, "done")
    assert stop(tmp_path, repo, active=True) == ""


def test_stop_without_a_close_says_nothing(tmp_path, claude):
    repo = make_repo(tmp_path)
    assert stop(tmp_path, repo) == ""
    assert not saved(claude)


# ---------- the saved mark, at the end of each close path ----------

def test_the_swap_finishes_the_last_tick_close_and_writes_the_saved_mark(tmp_path, claude):
    repo = make_repo(tmp_path)
    tick_edit(repo, ALL_TICKED)
    done = repo / "COMPLETED_HANDOFFS"
    done.mkdir()
    os.replace(repo / "handoffs" / "HANDOFF.md", done / "handoff-20261214-0912.md")      # what swap does
    (repo / "handoffs" / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
    assert stop(tmp_path, repo) == ""
    assert saved(claude)


def test_finish_writes_the_saved_mark(tmp_path, claude):
    repo = make_repo(tmp_path)
    tick_edit(repo, ALL_TICKED)
    (repo / "COMPLETED_HANDOFFS").mkdir()
    os.replace(repo / "handoffs" / "HANDOFF.md", repo / "COMPLETED_HANDOFFS" / "handoff-20261214-0912.md")
    assert stop(tmp_path, repo) == ""
    assert saved(claude)


def test_a_dated_last_update_line_finishes_done_and_writes_the_saved_mark(tmp_path, claude):
    repo = make_repo(tmp_path)
    typed(repo, "done")
    assert not saved(claude)
    file = repo / "handoffs" / "HANDOFF.md"
    file.write_text(GOOD.replace("## Last update\n", "## Last update\n- 2026-12-14 — sort button half done\n"),
                    encoding="utf-8")
    assert stop(tmp_path, repo) == ""
    assert saved(claude)


def test_done_without_a_handoff_is_finished_once_the_handoff_is_written(tmp_path, claude):
    repo = make_repo(tmp_path, text=None)
    typed(repo, "done")
    assert "close" in stop(tmp_path, repo)
    (repo / "handoffs").mkdir()
    (repo / "handoffs" / "HANDOFF.md").write_text(GOOD, encoding="utf-8")
    stop(tmp_path, repo)
    assert saved(claude)


def test_no_saved_mark_without_the_switch(tmp_path, claude):
    repo = make_repo(tmp_path, flow=False)
    typed(repo, "done")
    (repo / "handoffs" / "HANDOFF.md").write_text(GOOD.replace("## Last update\n", "## Last update\n- 2026-12-14 — x\n"),
                                                  encoding="utf-8")
    stop(tmp_path, repo)
    assert not saved(claude)


def test_the_saved_mark_is_where_the_status_line_reads_it(tmp_path, claude):
    handoff.mark_saved(claude, SESSION, NOW)
    assert saved(claude)


@pytest.mark.parametrize("odd", ["", None, "../x", "a/b"])
def test_an_odd_session_id_writes_no_mark(claude, odd):
    handoff.mark_saved(claude, odd, NOW)
    assert not (claude / "state" / "saved").exists() or not any((claude / "state" / "saved").iterdir())


def test_a_locked_claude_folder_never_breaks_the_stop(tmp_path, claude):
    repo = make_repo(tmp_path)
    tick_edit(repo, ALL_TICKED)
    (claude / "state" / "saved").parent.mkdir(exist_ok=True)
    (claude / "state" / "saved").write_text("a file where the folder should be", encoding="utf-8")
    (repo / "COMPLETED_HANDOFFS").mkdir()
    os.replace(repo / "handoffs" / "HANDOFF.md", repo / "COMPLETED_HANDOFFS" / "handoff-20261214-0912.md")
    assert stop(tmp_path, repo) == ""                                    # logged, never raised


# ---------- the door keeps every event's text at 10,000 characters ----------

def test_the_door_cuts_an_event_text_to_10000():
    code, out, _ = door.merge("SessionStart", [{"hookSpecificOutput": {"additionalContext": "a" * 9_500}},
                                               {"hookSpecificOutput": {"additionalContext": "b" * 2_000}}], [], 0)
    context = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert code == 0 and len(context) <= 10_000 and context.startswith("a" * 9_500)


# ---------- the whole close with the real scripts (ruling group-3-m11-4a2cbc5b/d1) ----------

def test_the_last_tick_close_runs_end_to_end_with_the_real_swap_and_his_typed_yes(tmp_path, claude, capsys):
    """Last tick -> ask swap -> his yes (a transcript row marked as typed by a person) -> swap -> Stop: the old
    handoff is in COMPLETED_HANDOFFS/, the new one is HANDOFF.md, the saved mark is written."""
    from test_swap_handoff import NEW, swap
    repo = make_repo(tmp_path)
    assert "swap_handoff.py" in tick_edit(repo, ALL_TICKED)
    (repo / "handoffs" / "HANDOFF-new.md").write_text(NEW, encoding="utf-8")
    assert swap.main(["ask", "swap"], cwd=repo, now=NOW) == 0
    talk = tmp_path / "talk.jsonl"
    talk.write_text(json.dumps({"type": "user", "promptId": "p-yes", "origin": {"kind": "human"}}) + "\n",
                    encoding="utf-8")
    swap.his_yes.note({"hook_event_name": "UserPromptSubmit", "session_id": SESSION, "cwd": str(repo),
                       "prompt": "yes", "prompt_id": "p-yes", "transcript_path": str(talk)})
    assert "close" in stop(tmp_path, repo)                              # not swapped yet: sent back once
    assert swap.main(["swap"], cwd=repo, now=NOW) == 0
    moved = list((repo / "COMPLETED_HANDOFFS").iterdir())
    assert [f.read_text(encoding="utf-8") for f in moved] == [ALL_TICKED]
    assert (repo / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8") == NEW
    assert stop(tmp_path, repo) == ""
    assert saved(claude)


def test_a_yes_from_claude_p_has_no_person_mark_and_swaps_nothing(tmp_path, claude, capsys):
    """What the live try met: a `claude -p` prompt row has no origin, so the yes is not his."""
    from test_swap_handoff import NEW, swap
    repo = make_repo(tmp_path)
    tick_edit(repo, ALL_TICKED)
    (repo / "handoffs" / "HANDOFF-new.md").write_text(NEW, encoding="utf-8")
    swap.main(["ask", "swap"], cwd=repo, now=NOW)
    talk = tmp_path / "talk.jsonl"
    talk.write_text(json.dumps({"type": "user", "promptId": "p-yes", "entrypoint": "sdk-cli"}) + "\n",
                    encoding="utf-8")
    swap.his_yes.note({"hook_event_name": "UserPromptSubmit", "session_id": SESSION, "cwd": str(repo),
                       "prompt": "yes", "prompt_id": "p-yes", "transcript_path": str(talk)})
    assert swap.main(["swap"], cwd=repo, now=NOW) == 1
    assert not (repo / "COMPLETED_HANDOFFS").exists()
    stop(tmp_path, repo)
    assert not saved(claude)


# ---------- the status line reads the mark the close writes (milestone 14, ruling group-3-fix1-9cd3f221/d1) ----------

def status_line(folder):
    """What the status line (ticket-flow/scripts/statusline.py) shows for this session started in this folder."""
    import statusline
    data = {"session_id": SESSION, "model": {"display_name": "Opus"},
            "workspace": {"current_dir": str(folder), "project_dir": str(folder)}}
    return statusline.line(json.dumps(data), 0)


def test_the_done_close_clears_not_saved_on_the_status_line(tmp_path, claude):
    repo = make_repo(tmp_path)
    typed(repo, "done")
    assert "NOT SAVED: type done" in status_line(repo)
    file = repo / "handoffs" / "HANDOFF.md"
    file.write_text(GOOD.replace("## Last update\n", "## Last update\n- 2026-12-14 — sort button half done\n"),
                    encoding="utf-8")
    assert stop(tmp_path, repo) == ""
    assert "NOT SAVED" not in status_line(repo)


def test_the_last_tick_close_clears_not_saved_on_the_status_line(tmp_path, claude):
    repo = make_repo(tmp_path)
    tick_edit(repo, ALL_TICKED)
    assert "NOT SAVED: type done" in status_line(repo)
    (repo / "COMPLETED_HANDOFFS").mkdir()
    os.replace(repo / "handoffs" / "HANDOFF.md", repo / "COMPLETED_HANDOFFS" / "handoff-20261214-0912.md")
    (repo / "handoffs" / "HANDOFF.md").write_text(GOOD, encoding="utf-8")                # what swap does
    assert stop(tmp_path, repo) == ""
    assert "NOT SAVED" not in status_line(repo)
