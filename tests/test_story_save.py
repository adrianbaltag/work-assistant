"""The project-summary story save (setup rethink M24c): brain_save.py story ask / story save.

Two drafts in the brain's .drafts/: <name>.md (the story, the only file the fresh reader gets) and <name>.notes.md
(the code notes, for the truth check). The script refuses and names the check that failed:
  check 1: both helper checks (summary-checker, summary-reader) stopped in this session after the drafts last
           changed (helper_checks.py keeps their SubagentStop records; the hook that sees the story command stamps
           its session, so brain_save.py knows it: M24 review d2, his answer "this session only");
  check 2: the story is one plain paragraph: no heading, list, file name or date;
  check 3: after the save both drafts are gone.
Nothing is saved before his yes (his_yes.py), typed by him after the ask, to this exact story.

Made-up brain, made-up Claude folder (CLAUDE_CONFIG_DIR), made-up transcripts, made-up project.
"""
import importlib.util
import json
import os
import stat
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

import second_brain as sb

SCRIPTS = Path(__file__).resolve().parent.parent / "ticket-flow" / "scripts"
NOW = datetime(2026, 12, 14, 14, 12, tzinfo=timezone.utc)
SESSION = "session-24"
NAME = "DEMO-7"
STORY = ("The script looks in the inbox folder every 5 minutes for new reports. If a report's name starts with a "
         "team code, it moves the report to that team's folder. If not, it leaves it where it is.")
NOTES = "- looks every 5 minutes: mover.py:12\n- team code: mover.py:30\n"
LINE = "moves new reports to the right team folder every 5 min."


def load(name):
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


brain_save = load("brain_save")
his_yes = load("his_yes")
helper_checks = load("helper_checks")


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
def home(tmp_path, brain, claude):
    folder = tmp_path / "work-assistant"
    folder.mkdir()
    (folder / "settings.ini").write_text(f"projects_folder={tmp_path}\nbrain_folder={brain}\n", encoding="utf-8")
    return folder


def story_command_seen(argv, session=SESSION):
    """What the PreToolUse hook does just before Claude's shell runs `brain_save.py story ...`: it stamps the session."""
    helper_checks.note({"hook_event_name": "PreToolUse", "session_id": session, "tool_name": "Bash",
                        "tool_input": {"command": f'python3 "/p/scripts/brain_save.py" {" ".join(argv)}'}})


def run(home, *argv):
    if argv and argv[0] == "story":
        story_command_seen(argv)
    return brain_save.main(list(argv), home=home, now=NOW, claude=home.parent / "claude-home")


def drafts(brain, story=STORY, notes=NOTES, age=60):
    """Both drafts, written `age` seconds ago."""
    folder = brain / ".drafts"
    folder.mkdir(exist_ok=True)
    written = time.time() - age
    for file, text in ((folder / f"{NAME}.md", story), (folder / f"{NAME}.notes.md", notes)):
        file.write_text(text, encoding="utf-8")
        os.utime(file, (written, written))
    return folder / f"{NAME}.md", folder / f"{NAME}.notes.md"


def helper_stopped(agent, session=SESSION):
    helper_checks.note({"hook_event_name": "SubagentStop", "session_id": session, "agent_type": agent,
                        "agent_id": f"a-{agent}"})


def both_checks_ran():
    helper_stopped("ticket-flow:summary-checker")
    helper_stopped("ticket-flow:summary-reader")


def his_word(tmp_path, words, prompt_id="p1", human=True):
    file = tmp_path / f"talk-{prompt_id}.jsonl"
    origin = {"kind": "human"} if human else {"kind": "task-notification"}
    file.write_text(json.dumps({"type": "user", "promptId": prompt_id, "origin": origin}) + "\n", encoding="utf-8")
    his_yes.note({"hook_event_name": "UserPromptSubmit", "session_id": SESSION, "cwd": str(tmp_path),
                  "prompt": words, "prompt_id": prompt_id, "transcript_path": str(file)})


def refused(capsys, code):
    out, err = capsys.readouterr()
    assert code == 1
    assert out == ""
    assert len(err.strip().splitlines()) == 1
    return err.strip()


def page(brain):
    return brain / "completed_projects" / f"{NAME}.md"


def index_lines(brain):
    return [line for line in (brain / sb.INDEX).read_text(encoding="utf-8").splitlines()
            if f"completed_projects/{NAME}.md" in line]


def asked(home, capsys):
    assert run(home, "story", "ask", NAME) == 0
    return capsys.readouterr().out


# ---------- the whole way ----------

def test_ask_then_his_yes_then_save(home, brain, tmp_path, capsys):
    story, notes = drafts(brain)
    both_checks_ran()
    out = asked(home, capsys)
    assert "word for word" in out
    his_word(tmp_path, "yes")
    assert run(home, "story", "save", NAME, LINE) == 0
    out, err = capsys.readouterr()
    assert err == ""
    assert out.splitlines()[0] == f"Saved: summary of {NAME}, in completed_projects/{NAME}.md."
    assert page(brain).read_text(encoding="utf-8") == STORY + "\n"
    assert index_lines(brain) == [f"- [{NAME}](completed_projects/{NAME}.md): {LINE}"]
    assert not story.exists() and not notes.exists()          # check 3: both drafts gone


# ---------- his yes ----------

def test_no_save_before_his_yes(home, brain, capsys):
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    why = refused(capsys, run(home, "story", "save", NAME, LINE))
    assert "yes" in why
    assert not page(brain).exists()
    assert (brain / ".drafts" / f"{NAME}.md").exists()


def test_no_save_without_an_ask(home, brain, tmp_path, capsys):
    drafts(brain)
    both_checks_ran()
    his_word(tmp_path, "yes")
    refused(capsys, run(home, "story", "save", NAME, LINE))
    assert not page(brain).exists()


def test_a_yes_not_typed_by_him_saves_nothing(home, brain, tmp_path, capsys):
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes", human=False)
    refused(capsys, run(home, "story", "save", NAME, LINE))
    assert not page(brain).exists()


def test_the_refusal_says_a_yes_not_typed_by_him_never_counts(home, brain, tmp_path, capsys):
    """Live try 2026-12-14: Claude read "his yes is missing" after a `claude -p` yes and blamed its wording."""
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes", human=False)
    why = refused(capsys, run(home, "story", "save", NAME, LINE))
    assert "not marked as typed by the engineer" in why and "type yes" in why


def test_the_refusal_says_the_ask_is_still_waiting(home, brain, capsys):
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    why = refused(capsys, run(home, "story", "save", NAME, LINE))
    assert "waiting for the engineer's yes" in why


def test_the_refusal_says_to_ask_first_when_nothing_was_asked(home, brain, capsys):
    drafts(brain)
    both_checks_ran()
    why = refused(capsys, run(home, "story", "save", NAME, LINE))
    assert f"story ask {NAME}" in why


def test_a_story_changed_after_his_yes_needs_a_new_one(home, brain, tmp_path, capsys):
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes")
    drafts(brain, story=STORY + " Also: an empty report is left alone.", age=30)
    both_checks_ran()
    refused(capsys, run(home, "story", "save", NAME, LINE))
    assert not page(brain).exists()


# ---------- check 1: both helper checks ran ----------

def test_a_missing_helper_check_is_refused_at_the_ask(home, brain, claude, capsys):
    drafts(brain)
    helper_stopped("ticket-flow:summary-checker")
    why = refused(capsys, run(home, "story", "ask", NAME))
    assert "check 1" in why and "fresh reader test" in why
    assert not (claude / "state" / "yes-outside.json").exists()        # no ask: he never sees an unchecked story


def test_a_helper_check_from_before_the_last_change_does_not_count(home, brain, capsys):
    both_checks_ran()
    time.sleep(0.01)
    drafts(brain, age=0)
    why = refused(capsys, run(home, "story", "ask", NAME))
    assert "check 1" in why and "truth check" in why and "fresh reader test" in why


def test_other_agents_do_not_count(home, brain, capsys):
    drafts(brain)
    helper_stopped("ticket-flow:code-reviewer")
    helper_stopped("general-purpose")
    why = refused(capsys, run(home, "story", "ask", NAME))
    assert "check 1" in why


def test_a_helper_check_from_another_session_does_not_count(home, brain, capsys):
    """Window 1 ran both checks for another summary; this session ran neither (M24 review d2)."""
    drafts(brain)
    helper_stopped("ticket-flow:summary-checker", session="other-window")
    helper_stopped("ticket-flow:summary-reader", session="other-window")
    why = refused(capsys, run(home, "story", "ask", NAME))
    assert "check 1" in why and "truth check" in why and "fresh reader test" in why


def test_a_story_command_the_hook_did_not_see_is_refused(home, brain, capsys):
    """No session stamp: the script cannot tell which session's checks count, so none do."""
    drafts(brain)
    both_checks_ran()
    code = brain_save.main(["story", "ask", NAME], home=home, now=NOW, claude=home.parent / "claude-home")
    why = refused(capsys, code)
    assert "check 1" in why and "session" in why


def test_an_old_session_stamp_does_not_count(home, brain, claude, capsys):
    drafts(brain)
    both_checks_ran()
    story_command_seen(["story", "ask", NAME])
    stamp = claude / "state" / helper_checks.STAMP
    data = json.loads(stamp.read_text(encoding="utf-8"))
    data["when"] -= helper_checks.STAMP_SECONDS + 1
    stamp.write_text(json.dumps(data), encoding="utf-8")
    code = brain_save.main(["story", "ask", NAME], home=home, now=NOW, claude=home.parent / "claude-home")
    assert "session" in refused(capsys, code)


def test_a_missing_helper_check_is_refused_at_the_save_too(home, brain, tmp_path, claude, capsys):
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes")
    (claude / "state" / helper_checks.RECORDS).unlink()
    why = refused(capsys, run(home, "story", "save", NAME, LINE))
    assert "check 1" in why
    assert not page(brain).exists()


# ---------- check 2: one plain paragraph ----------

@pytest.mark.parametrize("story, what", [
    ("# Report mover\n" + STORY, "heading"),
    ("The script does this:\n- looks in the inbox\n- moves each report", "list"),
    ("The script does this:\n1. looks in the inbox", "list"),
    (STORY + "\n\nAlso: an empty report is left alone.", "paragraph"),
    ("The script reads settings.ini first. " + STORY, "file name"),
    ("Since 2026-12-01 the script also copies URGENT reports. " + STORY, "date"),
    ("Since 12/01/2026 the script also copies URGENT reports. " + STORY, "date"),
    ("Since December 1 the script also copies URGENT reports. " + STORY, "date"),
    ("   ", "empty"),
])
def test_a_story_that_is_not_one_plain_paragraph_is_refused(home, brain, capsys, story, what):
    drafts(brain, story=story)
    both_checks_ran()
    why = refused(capsys, run(home, "story", "ask", NAME))
    assert "check 2" in why and what in why


def test_a_secret_in_the_story_is_refused(home, brain, capsys):
    drafts(brain, story=STORY + " It logs in with ghp_" + "abcdefghij" * 3 + ".")
    both_checks_ran()
    why = refused(capsys, run(home, "story", "ask", NAME))
    assert "token" in why


# ---------- check 3 and the files ----------

def test_missing_drafts_are_refused(home, brain, capsys):
    both_checks_ran()
    why = refused(capsys, run(home, "story", "ask", NAME))
    assert ".drafts" in why


def test_missing_code_notes_draft_is_refused(home, brain, capsys):
    story, notes = drafts(brain)
    notes.unlink()
    both_checks_ran()
    why = refused(capsys, run(home, "story", "ask", NAME))
    assert f"{NAME}.notes.md" in why


@pytest.mark.skipif(os.name == "nt", reason="folder permissions work differently on Windows")
def test_a_locked_drafts_folder_saves_nothing_and_keeps_his_yes(home, brain, tmp_path, capsys):
    story, _ = drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes")
    folder = story.parent
    folder.chmod(stat.S_IRUSR | stat.S_IXUSR)
    try:
        why = refused(capsys, run(home, "story", "save", NAME, LINE))
    finally:
        folder.chmod(stat.S_IRWXU)
    assert "check 3" in why
    assert not page(brain).exists()
    assert run(home, "story", "save", NAME, LINE) == 0          # his yes was not used up by the refusal


def test_a_bad_name_is_refused(home, brain, capsys):
    why = refused(capsys, run(home, "story", "ask", "../outside"))
    assert "name" in why


# ---------- a page already there ----------

def test_a_page_already_there_needs_rewrite(home, brain, tmp_path, capsys):
    page(brain).write_text("The old story.\n", encoding="utf-8")
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes")
    why = refused(capsys, run(home, "story", "save", NAME, LINE))
    assert "--rewrite" in why
    assert page(brain).read_text(encoding="utf-8") == "The old story.\n"


def test_rewrite_replaces_the_story_and_keeps_one_index_line(home, brain, tmp_path, capsys):
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes")
    assert run(home, "story", "save", NAME, LINE) == 0
    capsys.readouterr()
    new_story = STORY + " Also: an empty report is left alone."
    drafts(brain, story=new_story)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes", prompt_id="p2")
    assert run(home, "story", "save", NAME, LINE, "--rewrite") == 0
    assert page(brain).read_text(encoding="utf-8") == new_story + "\n"
    assert len(index_lines(brain)) == 1



def test_an_index_line_that_fails_after_the_page_says_the_page_is_saved(home, brain, tmp_path, capsys,
                                                                         monkeypatch):
    """M24 review BUG: the page is written and his yes used before the index line. If the index then fails, the
    words must not say "Nothing was saved"; the drafts stay for the redo, and the redo works with --rewrite."""
    drafts(brain)
    both_checks_ran()
    asked(home, capsys)
    his_word(tmp_path, "yes")
    real_write = brain_save.write_whole

    def index_locked(path, text):
        if path.name == sb.INDEX:
            raise PermissionError(13, "Permission denied")
        real_write(path, text)
    monkeypatch.setattr(brain_save, "write_whole", index_locked)
    code = run(home, "story", "save", NAME, LINE)
    out, err = capsys.readouterr()
    assert code == 1
    assert out == f"Saved: summary of {NAME}, in completed_projects/{NAME}.md.\n"
    assert "Nothing was saved" not in err
    assert "index line" in err and "--rewrite" in err and "story ask" in err
    assert page(brain).read_text(encoding="utf-8") == STORY + "\n"
    assert index_lines(brain) == []
    assert all(file.exists() for file in (brain / ".drafts").glob(f"{NAME}*.md"))
    assert len(list((brain / ".drafts").glob(f"{NAME}*.md"))) == 2
    monkeypatch.setattr(brain_save, "write_whole", real_write)
    both_checks_ran()                                   # the redo, as the words say: ask, his yes, save --rewrite
    asked(home, capsys)
    his_word(tmp_path, "yes", prompt_id="p2")
    assert run(home, "story", "save", NAME, LINE, "--rewrite") == 0
    assert len(index_lines(brain)) == 1


# ---------- the helper records ----------

def test_helper_records_keep_only_the_two_summary_helpers(claude):
    helper_stopped("ticket-flow:code-reviewer")
    assert not (claude / "state" / helper_checks.RECORDS).exists()
    helper_stopped("summary-reader")
    assert helper_checks.missing_since(0, SESSION) == ["truth check"]


def test_a_damaged_record_file_counts_as_no_checks(claude):
    (claude / "state").mkdir()
    (claude / "state" / helper_checks.RECORDS).write_text("{not json", encoding="utf-8")
    assert helper_checks.missing_since(0, SESSION) == ["truth check", "fresh reader test"]
    both_checks_ran()
    assert helper_checks.missing_since(0, SESSION) == []


# ---------- the hook: the door records the helpers' stops (M24c check 1) ----------

def test_the_door_records_a_summary_helper_that_stopped(claude, monkeypatch):
    door = load("door")
    event = {"hook_event_name": "SubagentStop", "session_id": SESSION, "cwd": str(claude),
             "agent_type": "ticket-flow:summary-reader", "agent_id": "a1"}
    stdin = type("In", (), {"read": lambda self: json.dumps(event)})()
    door.main([], stdin=stdin, env={"CLAUDE_CONFIG_DIR": str(claude)}, halves=(lambda *a: 0, lambda *a: []))
    assert helper_checks.missing_since(0, SESSION) == ["truth check"]


@pytest.mark.parametrize("command", [
    'python3 "/p/scripts/brain_save.py" story ask DEMO-7',
    "python /p/scripts/brain_save.py story save DEMO-7 \"moves reports.\" --rewrite",
])
def test_the_door_stamps_the_session_of_a_story_command(claude, command):
    door = load("door")
    event = {"hook_event_name": "PreToolUse", "session_id": SESSION, "cwd": str(claude), "tool_name": "Bash",
             "tool_input": {"command": command}}
    stdin = type("In", (), {"read": lambda self: json.dumps(event)})()
    door.main([], stdin=stdin, env={"CLAUDE_CONFIG_DIR": str(claude)}, halves=(lambda *a: 0, lambda *a: []))
    assert helper_checks.this_session() == SESSION


@pytest.mark.parametrize("command", [
    'python3 "/p/scripts/brain_save.py" add utils/logs "a story line"',
    "ls story",
])
def test_other_shell_commands_stamp_no_session(claude, command):
    helper_checks.note({"hook_event_name": "PreToolUse", "session_id": SESSION, "tool_name": "Bash",
                        "tool_input": {"command": command}})
    assert helper_checks.this_session() is None


def test_the_hooks_send_the_shell_commands_to_the_door():
    hooks = json.loads((SCRIPTS.parent / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    assert any("Bash" in group["matcher"].split("|") for group in hooks["PreToolUse"])


def test_the_hooks_send_the_summary_helpers_stop_to_the_door():
    hooks = json.loads((SCRIPTS.parent / "hooks" / "hooks.json").read_text(encoding="utf-8"))["hooks"]
    (group,) = hooks["SubagentStop"]
    assert {"summary-checker", "ticket-flow:summary-checker", "summary-reader",
            "ticket-flow:summary-reader"} <= set(group["matcher"].split("|"))
