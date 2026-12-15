"""Outside a repo: OPEN ITEMS live in the second brain (setup rethink M13).

The brain holds OPEN_ITEMS.md (one line per topic: `- <title> -> O.I._HANDOFFS/<slug>.md`) and each topic's handoff
in O.I._HANDOFFS/. Only `brain_save.py open-item add / close` changes OPEN_ITEMS.md, after his yes. Session start
outside a repo lists the topics; `done` on a new talk makes Claude ask "Should I add this to the OPEN ITEMS?"; a
resumed topic ticks like a repo handoff and, all boxes ticked, asks "Is <topic> finished?".

Made-up brain, made-up Claude folder (CLAUDE_CONFIG_DIR), made-up transcripts. Made-up topics only.
"""
import importlib.util
import json
import stat
from datetime import datetime, timezone
from pathlib import Path

import pytest

import handoff
import second_brain as sb
import work_repos_hooks as hooks
from test_handoff import GOOD

SCRIPTS = Path(__file__).resolve().parent.parent / "ticket-flow" / "scripts"
NOW = datetime(2026, 12, 14, 14, 12, tzinfo=timezone.utc)       # 12/14/2026 09:12 EST
SESSION = "session-13"
TITLE = "Garden pump plan"
SLUG = "garden-pump-plan"
ALL_TICKED = GOOD.replace("- [ ]", "- [x]")


def load(name):
    """Import a plugin script from its file (Claude runs these as scripts; they are not on the import path)."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


brain_save = load("brain_save")
his_yes = load("his_yes")


@pytest.fixture
def claude(tmp_path, monkeypatch):
    folder = tmp_path / "claude-home"
    folder.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


@pytest.fixture
def brain(tmp_path):
    folder = tmp_path / "_2nd_brain"
    sb.make_starter(folder)
    return folder


@pytest.fixture
def home(tmp_path, brain):
    """A Work Assistant folder whose settings.ini names the brain."""
    folder = tmp_path / "work-assistant"
    folder.mkdir()
    (folder / "settings.ini").write_text(f"projects_folder={tmp_path}\nbrain_folder={brain}\n", encoding="utf-8")
    return folder


@pytest.fixture
def desk(tmp_path):
    """A folder outside any repo, like the Desktop."""
    folder = tmp_path / "desk"
    folder.mkdir()
    return folder


def settings(brain):
    return {"projects_folder": "", "work_repos_folder": "", "brain_folder": str(brain)}


def with_items(brain, *titles, handoffs=True, text=GOOD):
    """OPEN_ITEMS.md with these topics, and (handoffs=True) each topic's handoff."""
    lines = ["# OPEN ITEMS", ""]
    for title in titles:
        slug = title.lower().replace(" ", "-")
        lines.append(f"- {title} -> O.I._HANDOFFS/{slug}.md")
        if handoffs:
            (brain / "O.I._HANDOFFS").mkdir(exist_ok=True)
            (brain / "O.I._HANDOFFS" / f"{slug}.md").write_text(text, encoding="utf-8")
    (brain / "OPEN_ITEMS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def snapshot(folder):
    """Every file under the folder: its bytes and its time, to show nothing was written."""
    return {path.relative_to(folder).as_posix(): (path.read_bytes(), path.stat().st_mtime_ns)
            for path in sorted(folder.rglob("*")) if path.is_file()}


def transcript(tmp_path, prompt_id, human=True):
    file = tmp_path / f"talk-{prompt_id}.jsonl"
    origin = {"kind": "human"} if human else {"kind": "task-notification"}
    file.write_text(json.dumps({"type": "user", "promptId": prompt_id, "origin": origin}) + "\n", encoding="utf-8")
    return file


def his_word(tmp_path, folder, words, prompt_id="p1", human=True, session=SESSION, brain=None):
    """He sends a message: the door hands it to his_yes.note, then the prompt hook runs (with the brain, if given)."""
    event = {"hook_event_name": "UserPromptSubmit", "session_id": session, "cwd": str(folder), "prompt": words,
             "prompt_id": prompt_id, "transcript_path": str(transcript(tmp_path, prompt_id, human))}
    his_yes.note(event)
    return hooks.prompt(event, NOW, brain)


@pytest.fixture
def typed(tmp_path, brain):
    return lambda folder, words, **kw: his_word(tmp_path, folder, words, brain=brain, **kw)


def start(folder, brain):
    return hooks.session_start({"cwd": str(folder), "source": "startup", "session_id": SESSION}, settings(brain),
                               NOW)[0]


def stop(folder, brain, active=False):
    event = {"hook_event_name": "Stop", "session_id": SESSION, "cwd": str(folder), "stop_hook_active": active}
    return hooks.stop(event, settings(brain), NOW)[1]


def save(home, *argv):
    return brain_save.main(list(argv), home=home, now=NOW, claude=home.parent / "claude-home")


def saved(claude):
    return (claude / "state" / "saved" / SESSION).is_file()


def topic_edit(folder, brain, text, slug=SLUG, tool="Edit"):
    """Claude's Edit (or Write) of a topic's handoff has run: the file holds text now."""
    file = brain / "O.I._HANDOFFS" / f"{slug}.md"
    file.parent.mkdir(exist_ok=True)
    file.write_text(text, encoding="utf-8")
    event = {"hook_event_name": "PostToolUse", "tool_name": tool, "session_id": SESSION, "cwd": str(folder),
             "tool_input": {"file_path": str(file)}}
    return hooks.after_edit(event, NOW, brain)


def refused(capsys, code):
    out, err = capsys.readouterr()
    assert code == 1 and out == ""
    assert len(err.strip().splitlines()) == 1
    return err.strip()


# ---------- the brain: OPEN_ITEMS.md and O.I._HANDOFFS/ ----------

def test_open_items_reads_each_topic_line(brain):
    with_items(brain, TITLE, "Bird feeder", handoffs=False)
    with open(brain / "OPEN_ITEMS.md", "a", encoding="utf-8") as file:
        file.write("a line that is not a topic\n")
    assert sb.open_items(brain) == [{"title": TITLE, "link": f"O.I._HANDOFFS/{SLUG}.md"},
                                    {"title": "Bird feeder", "link": "O.I._HANDOFFS/bird-feeder.md"}]


def test_no_open_items_file_means_no_topics(brain):
    assert sb.open_items(brain) == []


def test_the_index_check_is_quiet_about_open_items_and_their_handoffs(brain):
    with_items(brain, TITLE)
    (brain / "COMPLETED_HANDOFFS").mkdir()
    (brain / "COMPLETED_HANDOFFS" / "bird-feeder-20261201-0900.md").write_text(GOOD, encoding="utf-8")
    assert sb.check_index(brain) == []


# ---------- brain_save.py open-item add ----------

def test_add_after_his_yes_writes_the_topic_line_and_names_its_handoff(home, brain, claude, tmp_path, desk, capsys):
    his_yes.ask(None, handoff.ADD_ASK, SESSION)
    his_word(tmp_path, desk, "yes")
    assert save(home, "open-item", "add", TITLE) == 0
    out = capsys.readouterr().out
    assert (brain / "OPEN_ITEMS.md").read_text(encoding="utf-8").splitlines()[-1] == \
        f"- {TITLE} -> O.I._HANDOFFS/{SLUG}.md"
    assert (brain / "O.I._HANDOFFS").is_dir()
    assert str(brain / "O.I._HANDOFFS" / f"{SLUG}.md") in out           # Claude writes the handoff there next
    assert "OPEN_ITEMS.md" in (brain / "usage.log").read_text(encoding="utf-8")
    assert sb.check_index(brain) == []


def test_add_without_his_yes_saves_nothing(home, brain, claude, capsys):
    before = snapshot(brain)
    his_yes.ask(None, handoff.ADD_ASK, SESSION)
    assert "yes" in refused(capsys, save(home, "open-item", "add", TITLE))
    assert snapshot(brain) == before


def test_add_with_a_yes_not_typed_by_a_person_saves_nothing(home, brain, claude, tmp_path, desk, capsys):
    before = snapshot(brain)
    his_yes.ask(None, handoff.ADD_ASK, SESSION)
    his_word(tmp_path, desk, "yes", human=False)
    refused(capsys, save(home, "open-item", "add", TITLE))
    assert snapshot(brain) == before


def test_his_yes_counts_once(home, brain, claude, tmp_path, desk, capsys):
    his_yes.ask(None, handoff.ADD_ASK, SESSION)
    his_word(tmp_path, desk, "yes")
    assert save(home, "open-item", "add", TITLE) == 0
    capsys.readouterr()
    refused(capsys, save(home, "open-item", "add", "Bird feeder"))


def test_a_yes_from_another_session_does_not_count(home, brain, claude, tmp_path, desk, capsys):
    his_yes.ask(None, handoff.ADD_ASK, SESSION)
    his_word(tmp_path, desk, "yes", session="another-session")
    refused(capsys, save(home, "open-item", "add", TITLE))


def test_a_title_already_listed_is_refused_and_his_yes_is_kept(home, brain, claude, tmp_path, desk, capsys):
    with_items(brain, TITLE)
    his_yes.ask(None, handoff.ADD_ASK, SESSION)
    his_word(tmp_path, desk, "yes")
    assert "already" in refused(capsys, save(home, "open-item", "add", TITLE.upper()))
    assert save(home, "open-item", "add", "Bird feeder") == 0


@pytest.mark.parametrize("title", ["pump -> tank", "pump [plan]", "", "two\nlines"])
def test_a_title_that_breaks_the_line_shape_is_refused(home, brain, claude, capsys, title):
    before = snapshot(brain)
    refused(capsys, save(home, "open-item", "add", title))
    assert snapshot(brain) == before


def test_two_titles_with_the_same_slug_get_two_handoff_files(home, brain, claude, tmp_path, desk, capsys):
    with_items(brain, TITLE)
    his_yes.ask(None, handoff.ADD_ASK, SESSION)
    his_word(tmp_path, desk, "yes")
    assert save(home, "open-item", "add", "Garden pump plan!") == 0
    assert sb.open_items(brain)[-1]["link"] == f"O.I._HANDOFFS/{SLUG}-2.md"


def test_add_with_a_locked_open_items_file_saves_nothing(home, brain, claude, tmp_path, desk, capsys):
    with_items(brain, "Bird feeder")
    file = brain / "OPEN_ITEMS.md"
    file.chmod(stat.S_IREAD)
    try:
        his_yes.ask(None, handoff.ADD_ASK, SESSION)
        his_word(tmp_path, desk, "yes")
        before = snapshot(brain)
        assert "OPEN_ITEMS.md" in refused(capsys, save(home, "open-item", "add", TITLE))
        assert snapshot(brain) == before
    finally:
        file.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_add_with_the_brain_folder_missing_saves_nothing(home, brain, claude, tmp_path, desk, capsys):
    (home / "settings.ini").write_text(f"brain_folder={tmp_path / 'gone'}\n", encoding="utf-8")
    refused(capsys, save(home, "open-item", "add", TITLE))
    assert not (tmp_path / "gone").exists()


# ---------- brain_save.py open-item close ----------

def close_yes(tmp_path, desk, title=TITLE):
    his_yes.ask(None, handoff.close_ask(title), SESSION)
    his_word(tmp_path, desk, "yes")


def test_close_after_his_yes_takes_the_line_out_and_moves_the_handoff(home, brain, claude, tmp_path, desk, capsys):
    with_items(brain, "Bird feeder", TITLE, text=ALL_TICKED)
    close_yes(tmp_path, desk)
    assert save(home, "open-item", "close", TITLE) == 0
    assert [item["title"] for item in sb.open_items(brain)] == ["Bird feeder"]
    assert not (brain / "O.I._HANDOFFS" / f"{SLUG}.md").exists()
    moved = brain / "COMPLETED_HANDOFFS" / f"{SLUG}-{NOW:%Y%m%d-%H%M}.md"
    assert moved.read_text(encoding="utf-8") == ALL_TICKED
    assert sb.check_index(brain) == []


def test_close_with_an_open_box_moves_nothing(home, brain, claude, tmp_path, desk, capsys):
    with_items(brain, TITLE)
    close_yes(tmp_path, desk)
    before = snapshot(brain)
    assert "open" in refused(capsys, save(home, "open-item", "close", TITLE))
    assert snapshot(brain) == before


def test_close_without_his_yes_moves_nothing(home, brain, claude, capsys):
    with_items(brain, TITLE, text=ALL_TICKED)
    before = snapshot(brain)
    refused(capsys, save(home, "open-item", "close", TITLE))
    assert snapshot(brain) == before


def test_a_yes_to_finish_another_topic_does_not_close_this_one(home, brain, claude, tmp_path, desk, capsys):
    with_items(brain, "Bird feeder", TITLE, text=ALL_TICKED)
    close_yes(tmp_path, desk, title="Bird feeder")
    refused(capsys, save(home, "open-item", "close", TITLE))


def test_close_of_a_topic_not_listed_is_refused(home, brain, claude, capsys):
    with_items(brain, "Bird feeder")
    assert "no open item" in refused(capsys, save(home, "open-item", "close", TITLE)).lower()


def test_close_with_a_locked_open_items_file_moves_nothing(home, brain, claude, tmp_path, desk, capsys):
    with_items(brain, TITLE, text=ALL_TICKED)
    close_yes(tmp_path, desk)
    file = brain / "OPEN_ITEMS.md"
    file.chmod(stat.S_IREAD)
    try:
        before = snapshot(brain)
        refused(capsys, save(home, "open-item", "close", TITLE))
        assert snapshot(brain) == before
    finally:
        file.chmod(stat.S_IREAD | stat.S_IWRITE)


def test_close_of_a_topic_whose_handoff_was_never_written_takes_the_line_out(home, brain, claude, tmp_path, desk,
                                                                            capsys):
    with_items(brain, TITLE, handoffs=False)
    close_yes(tmp_path, desk)
    assert save(home, "open-item", "close", TITLE) == 0
    assert sb.open_items(brain) == []


# ---------- session start outside a repo ----------

def test_start_outside_a_repo_lists_the_topics_and_asks_which_one(desk, brain, claude):
    with_items(brain, TITLE, "Bird feeder")
    context = start(desk, brain)
    assert f"1. {TITLE}\n2. Bird feeder" in context
    assert "which one to resume, or a new talk" in context
    assert str((brain / "O.I._HANDOFFS" / f"{SLUG}.md").as_posix()) in context


def test_start_outside_a_repo_with_no_topics_says_nothing_about_them(desk, brain, claude):
    assert "OPEN ITEMS" not in start(desk, brain)


def test_start_in_a_repo_lists_no_topics(tmp_path, brain, claude):
    with_items(brain, TITLE)
    repo = tmp_path / "garden"
    (repo / ".git").mkdir(parents=True)
    assert TITLE not in start(repo, brain)


# ---------- done on a new talk ----------

def test_done_outside_a_repo_asks_the_exact_words_and_records_the_ask(desk, brain, claude, typed):
    said = typed(desk, "done")
    assert "Should I add this to the OPEN ITEMS?" in said
    asked = json.loads((claude / "state" / "yes-outside.json").read_text(encoding="utf-8"))
    assert asked["what"] == handoff.ADD_ASK and asked["session"] == SESSION


def test_done_is_handed_once_per_session(desk, brain, claude, typed):
    typed(desk, "done")
    assert "OPEN ITEMS?" not in typed(desk, "done", prompt_id="p2")


def test_yes_without_the_line_and_its_handoff_stop_refuses_once(desk, brain, claude, typed):
    typed(desk, "done")
    assert stop(desk, brain)                                # Claude asked and stops: sent back once
    assert stop(desk, brain) == ""
    typed(desk, "yes", prompt_id="p2")
    refusal = stop(desk, brain)                             # his yes: the line and its handoff are due now
    assert "OPEN_ITEMS" in refusal
    assert stop(desk, brain) == ""                          # once only
    assert not saved(claude)


def test_yes_with_the_line_and_its_handoff_ends_with_the_saved_mark(home, desk, brain, claude, typed, capsys):
    typed(desk, "done")
    typed(desk, "yes", prompt_id="p2")
    assert save(home, "open-item", "add", TITLE) == 0
    topic_edit(desk, brain, GOOD, tool="Write")
    assert stop(desk, brain) == ""
    assert saved(claude)


def test_yes_with_the_line_but_no_handoff_is_not_finished(home, desk, brain, claude, typed, capsys):
    typed(desk, "done")
    typed(desk, "yes", prompt_id="p2")
    assert save(home, "open-item", "add", TITLE) == 0
    assert "OPEN_ITEMS" in stop(desk, brain)
    assert not saved(claude)


def test_no_saves_nothing_and_ends_with_the_saved_mark(desk, brain, claude, typed):
    with_items(brain, "Bird feeder")
    typed(desk, "done")
    before = snapshot(brain)
    typed(desk, "no", prompt_id="p2")
    assert stop(desk, brain) == ""
    assert snapshot(brain) == before
    assert saved(claude)
    assert not (claude / "state" / "yes-outside.json").exists()     # a later yes can't add it


def test_done_outside_a_repo_without_a_brain_says_nothing(desk, claude, tmp_path, monkeypatch):
    event = {"hook_event_name": "UserPromptSubmit", "session_id": SESSION, "cwd": str(desk), "prompt": "done"}
    assert "OPEN ITEMS" not in hooks.prompt(event, NOW, None)


# ---------- a resumed topic ----------

def test_the_last_tick_of_a_topic_asks_if_it_is_finished(desk, brain, claude):
    with_items(brain, TITLE)
    said = topic_edit(desk, brain, ALL_TICKED)
    assert f"Is {TITLE} finished?" in said and "open-item close" in said
    asked = json.loads((claude / "state" / "yes-outside.json").read_text(encoding="utf-8"))
    assert asked["what"] == handoff.close_ask(TITLE)


def test_a_tick_with_boxes_left_hands_no_close(desk, brain, claude):
    with_items(brain, TITLE)
    assert "finished" not in topic_edit(desk, brain, GOOD.replace("- [ ] Add", "- [x] Add"))


def test_a_finished_topic_closed_after_his_yes_ends_with_the_saved_mark(home, desk, brain, claude, typed, capsys):
    with_items(brain, TITLE)
    topic_edit(desk, brain, ALL_TICKED)
    assert stop(desk, brain)                                # not closed yet: sent back once
    typed(desk, "yes", prompt_id="p2")
    assert save(home, "open-item", "close", TITLE) == 0
    assert stop(desk, brain) == ""
    assert saved(claude)


def test_not_finished_new_boxes_end_the_close(desk, brain, claude, typed):
    with_items(brain, TITLE)
    topic_edit(desk, brain, ALL_TICKED)
    typed(desk, "no", prompt_id="p2")
    assert stop(desk, brain)                                # still every box ticked: not finished
    topic_edit(desk, brain, GOOD, tool="Write")             # new boxes: the topic stays
    assert stop(desk, brain) == ""
    assert saved(claude)


def test_done_on_a_resumed_topic_is_the_early_close_of_its_handoff(desk, brain, claude, typed):
    with_items(brain, TITLE)
    topic_edit(desk, brain, GOOD.replace("- [ ] Add", "- [x] Add"))
    said = typed(desk, "done")
    assert "OPEN ITEMS?" not in said
    assert f"O.I._HANDOFFS/{SLUG}.md" in said and "## Last update" in said
    assert stop(desk, brain)
    text = (brain / "O.I._HANDOFFS" / f"{SLUG}.md").read_text(encoding="utf-8")
    topic_edit(desk, brain, text.replace("## Last update\n", "## Last update\n- 2026-12-14 — pump sized\n"))
    assert stop(desk, brain) == ""
    assert saved(claude)


def test_a_written_topic_handoff_gets_the_time_stamp_and_no_gitignore(desk, brain, claude):
    with_items(brain, TITLE)
    topic_edit(desk, brain, GOOD, tool="Write")
    text = (brain / "O.I._HANDOFFS" / f"{SLUG}.md").read_text(encoding="utf-8")
    assert "Written 12/14/2026 09:12 EST." in text
    assert not (brain / ".gitignore").exists()


# ---------- the guard before a write in the brain ----------

def write_event(file, content, tool="Write"):
    tool_input = {"file_path": str(file), "content": content} if tool == "Write" else \
        {"file_path": str(file), "old_string": "- [ ] Add a sort button", "new_string": content}
    return {"hook_event_name": "PreToolUse", "session_id": SESSION, "tool_name": tool, "tool_input": tool_input}


def test_a_topic_handoff_out_of_shape_is_refused(brain, claude):
    file = brain / "O.I._HANDOFFS" / f"{SLUG}.md"
    said = hooks.gate(write_event(file, GOOD.replace("## Next up\n", "")), settings(brain))
    assert "Not written" in said and "## Next up" in said


def test_an_edit_that_leaves_no_box_is_refused(brain, claude):
    with_items(brain, TITLE)
    file = brain / "O.I._HANDOFFS" / f"{SLUG}.md"
    text = GOOD.replace("- [x] Draw the watering list\n", "").replace("- [ ] Show the next watering day\n", "")
    file.write_text(text, encoding="utf-8")
    assert "tick box" in hooks.gate(write_event(file, "Add a sort button", tool="Edit"), settings(brain))


def test_a_topic_handoff_in_shape_goes_through(brain, claude):
    assert hooks.gate(write_event(brain / "O.I._HANDOFFS" / f"{SLUG}.md", GOOD), settings(brain)) == ""


@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_open_items_md_is_written_only_by_the_script(brain, claude, tool):
    with_items(brain, TITLE, handoffs=False)
    said = hooks.gate(write_event(brain / "open_items.md", "- x -> O.I._HANDOFFS/x.md", tool), settings(brain))
    assert "Not written" in said and "brain_save.py open-item" in said


# ---------- the status line reads the mark the close writes (milestone 14, ruling group-3-fix1-9cd3f221/d1) ----------

@pytest.fixture
def status_line(brain, monkeypatch):
    """What the status line (ticket-flow/scripts/statusline.py) shows for this session, with settings.ini naming
    the made-up brain."""
    statusline = load("statusline")
    monkeypatch.setattr(statusline, "read_settings", lambda: {"brain_folder": str(brain)})
    data = {"session_id": SESSION, "model": {"display_name": "Opus"}}

    def shown(folder):
        data["workspace"] = {"current_dir": str(folder), "project_dir": str(folder)}
        return statusline.line(json.dumps(data), 0)
    return shown


def test_no_to_the_open_items_question_clears_not_saved(desk, brain, claude, typed, status_line):
    assert "NOT SAVED: type done" in status_line(desk)
    typed(desk, "done")
    typed(desk, "no", prompt_id="p2")
    assert stop(desk, brain) == ""
    assert "NOT SAVED" not in status_line(desk)


def test_yes_with_the_line_and_its_handoff_clears_not_saved(home, desk, brain, claude, typed, status_line, capsys):
    typed(desk, "done")
    typed(desk, "yes", prompt_id="p2")
    assert save(home, "open-item", "add", TITLE) == 0
    topic_edit(desk, brain, GOOD, tool="Write")
    assert "NOT SAVED: type done" in status_line(desk)
    assert stop(desk, brain) == ""
    assert "NOT SAVED" not in status_line(desk)
