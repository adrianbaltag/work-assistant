"""work_repos sync, slice 2: work_repos_hooks.py (the Stop and SessionStart hooks).

Hook input is fake JSON, folders are fake (tmp_path), all text is made up.
"""
import io
import json
import os
from contextlib import redirect_stderr
from datetime import datetime

import pytest
from pathlib import Path, PureWindowsPath

import notes
import handoff
import project_note as pn
import work_repos_hooks as hooks
from test_project_note import LOG, age, fields_of, history_of, work_project

NOW = datetime(2026, 10, 23, 9, 30)


def setup(tmp_path):
    """settings dict + the projects folder, like settings.ini at work."""
    projects = tmp_path / "projects"
    projects.mkdir()
    (tmp_path / "work_repos").mkdir(exist_ok=True)
    return {"projects_folder": str(projects), "work_repos_folder": str(tmp_path / "work_repos"),
            "brain_folder": str(tmp_path / "_2nd_brain")}, projects        # 0.2.16: the brain's own place


def settings_ini(tmp_path, settings):
    ini = tmp_path / "settings.ini"
    ini.write_text("".join(f"{k}={v}\n" for k, v in settings.items()), encoding="utf-8")
    return ini


def stop(settings, cwd, active=False):
    return hooks.stop({"cwd": str(cwd), "stop_hook_active": active, "session_id": SESSION}, settings, NOW)


# ---------- Stop hook ----------

def test_stop_outside_work_repos_does_nothing(tmp_path):
    settings, _ = setup(tmp_path)
    assert stop(settings, tmp_path) == (0, "")
    assert stop({**settings, "work_repos_folder": ""}, tmp_path / "work_repos") == (0, "")


def test_stop_during_setup_does_nothing(tmp_path):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path, log=None, files=["ticket.md"])
    assert stop(settings, work) == (0, "")
    assert list(projects.iterdir()) == []


def test_stop_asks_claude_once_to_create_the_card(tmp_path):
    settings, _ = setup(tmp_path)
    work = work_project(tmp_path)
    code, message = stop(settings, work / "tests")
    assert code == 2
    assert "project_note.py" in message and "create DEMO-42" in message and "--goal" in message
    assert stop(settings, work, active=True) == (0, "")         # never loops



def test_command_paths_for_claude_use_forward_slashes():
    """Git Bash eats backslashes; PowerShell, Git Bash and cmd all accept C:/Users/... ."""
    assert hooks.quoted(PureWindowsPath(r"C:\Users\demo\work-assistant\.venv\Scripts\python.exe")) == \
        "C:/Users/demo/work-assistant/.venv/Scripts/python.exe"
    assert hooks.quoted(PureWindowsPath(r"C:\Users\Demo Person\project_note.py")) == '"C:/Users/Demo Person/project_note.py"'


def test_create_card_command_with_a_space_in_the_path_says_how_to_run_it_in_powershell(tmp_path, monkeypatch):
    settings, _ = setup(tmp_path)
    work = work_project(tmp_path)
    monkeypatch.setattr(hooks.sys, "executable", str(tmp_path / "Demo Person" / "python.exe"))
    _, message = stop(settings, work)
    assert "PowerShell" in message and "&" in message
    # A fixed path: the temp folder itself has a space when the Windows user name has one ("Demo Person").
    monkeypatch.setattr(hooks, "HELPER", Path("/demo/project_note.py"))
    monkeypatch.setattr(hooks.sys, "executable", "/demo/python.exe")
    _, message = stop(settings, work)
    assert "PowerShell" not in message

def test_stop_syncs_a_stale_card_without_claude(tmp_path):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path)
    card = notes.new_project(projects, "DEMO-42")
    age(card / "note.md", 60)
    assert stop(settings, work) == (0, "")
    assert fields_of(card)["next"].startswith("M3") and fields_of(card)["source"] == "work_repos"


def test_stop_leaves_an_up_to_date_card_alone(tmp_path):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path)
    card = notes.new_project(projects, "DEMO-42")
    pn.sync(projects, work, NOW)                    # up to date = synced since the files last changed
    before = (card / "note.md").read_text(encoding="utf-8")
    assert stop(settings, work) == (0, "")
    assert (card / "note.md").read_text(encoding="utf-8") == before


def test_stop_with_bad_log_headings_asks_claude_once(tmp_path):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path, log="## Now working on\nx\n")
    card = notes.new_project(projects, "DEMO-42")
    age(card / "note.md", 60)
    code, message = stop(settings, work)
    assert code == 2 and "## Next up" in message
    assert stop(settings, work, active=True) == (0, "")


def test_stop_brings_a_card_back_when_its_folder_came_back_from_prod(tmp_path):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path)
    notes.archive_project(projects, notes.new_project(projects, "DEMO-42"), NOW, said=pn.MOVED_TO_PROD)
    assert stop(settings, work) == (0, "")
    card = projects / "DEMO-42"
    assert fields_of(card)["status"] == "active" and fields_of(card)["next"].startswith("M3")
    assert history_of(card)[1]["text"] == pn.BACK_FROM_PROD       # [0] = the Last update line from the log


def test_stop_leaves_a_card_you_archived_yourself_in_the_archive(tmp_path):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path)
    notes.archive_project(projects, notes.new_project(projects, "DEMO-42"), NOW)    # Mark done & archive
    assert stop(settings, work) == (0, "")                          # no card, and no asking Claude for one
    assert notes.find_project(projects, "DEMO-42") is None and notes.find_archived(projects, "DEMO-42")


@pytest.mark.parametrize("value", ["", "missing"])
def test_hooks_with_a_bad_projects_folder_stop_with_a_plain_message(tmp_path, value):
    settings, _ = setup(tmp_path)
    settings["projects_folder"] = "" if value == "" else str(tmp_path / "nope")
    work = work_project(tmp_path)
    for which in ("stop", "session-start"):
        err = io.StringIO()
        with redirect_stderr(err):
            code = hooks.main([which], io.StringIO(json.dumps({"cwd": str(work)})), settings_ini(tmp_path, settings))
        assert code == 1 and "projects_folder=" in err.getvalue()
    assert not (work / "DEMO-42").exists() and not (work / "_archive").exists()


def test_stop_in_the_whole_work_repos_folder_syncs_cards_but_never_asks(tmp_path):
    settings, projects = setup(tmp_path)
    synced = work_project(tmp_path, "DEMO-1")
    work_project(tmp_path, "DEMO-2")                       # old project, no card: no nagging
    card = notes.new_project(projects, "DEMO-1")
    age(card / "note.md", 60)
    assert stop(settings, tmp_path / "work_repos") == (0, "")
    assert fields_of(card)["next"].startswith("M3")
    assert notes.find_project(projects, "DEMO-2") is None


# ---------- SessionStart hook ----------

def start(settings, cwd):
    return hooks.session_start({"cwd": str(cwd), "source": "startup"}, settings, NOW)


def test_session_start_archives_cards_whose_folder_left(tmp_path):
    settings, projects = setup(tmp_path)
    work_project(tmp_path, "DEMO-1")
    gone = work_project(tmp_path, "DEMO-2")
    pn.create(projects, gone, "", "", NOW)
    os.rename(gone, tmp_path / "prod")
    context, for_user = start(settings, tmp_path)
    assert "DEMO-2" in for_user and "Completed tab" in for_user
    assert notes.find_archived(projects, "DEMO-2") and history_of(notes.find_archived(projects, "DEMO-2"))[0]["text"] == pn.MOVED_TO_PROD


def test_session_start_adds_cards_for_folders_without_one(tmp_path):
    settings, projects = setup(tmp_path)
    work_project(tmp_path, "DEMO-1")
    work_project(tmp_path, "boss_rpa", log=None, files=["note.md"])
    context, for_user = start(settings, tmp_path)
    assert for_user == "Dashboard: added cards for boss_rpa, DEMO-1 (folders in work_repos)."   # A-Z, capitals don't count
    assert notes.find_project(projects, "DEMO-1") and notes.find_project(projects, "boss_rpa")
    assert start(settings, tmp_path) == ("", "")                     # next time: nothing new to say


def test_session_start_can_archive_and_add_in_one_go(tmp_path):
    settings, projects = setup(tmp_path)
    gone = work_project(tmp_path, "DEMO-2")
    pn.create(projects, gone, "", "", NOW)
    os.rename(gone, tmp_path / "prod")
    work_project(tmp_path, "DEMO-3")
    _, for_user = start(settings, tmp_path)
    assert for_user == ("Dashboard: moved DEMO-2 to the Completed tab (folder no longer in work_repos). "
                        "Added cards for DEMO-3 (folders in work_repos).")


def test_session_start_in_a_new_folder_starts_with_clear_ticket(tmp_path):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path, log=None, files=["ticket.md"])
    pn.create(projects, work, "Alarm update", "", NOW)           # + New project made the card and the folder
    context, for_user = start(settings, work)
    assert "new project folder" in context and "ticket.md" in context
    assert "ticket-flow:clear-ticket" in context and "only notes" in context
    assert "_templates" not in context and "clear-requirements" not in context and "grill-me" not in context
    assert "new session" not in context                          # no set-up session any more: the skill sets it up
    assert for_user == ""


def test_session_start_in_an_old_folder_points_to_clear_ticket_for_the_missing_files(tmp_path):
    settings, _ = setup(tmp_path)
    work = work_project(tmp_path, "beaver_reports", log=None, files=["notes.md", "query.sql"])
    context, _ = start(settings, work)
    assert "no handoffs/HANDOFF.md" in context and "already in the folder" in context
    assert "ticket-flow:clear-ticket" in context and "_templates" not in context


def test_session_start_outside_a_ticket_folder_says_nothing(tmp_path):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path)
    pn.create(projects, work, "", "", NOW)
    assert start(settings, tmp_path) == ("", "")
    assert start(settings, tmp_path / "work_repos") == ("", "")


# ---------- main: reading hook input, printing, exit codes ----------

def write_ini(tmp_path, settings):
    ini = tmp_path / "settings.ini"
    ini.write_text("".join(f"{k}={v}\n" for k, v in settings.items()), encoding="utf-8")
    return ini


def test_main_stop_reminder_is_hook_feedback_not_a_hook_error(tmp_path, capsys):
    """Exit 2 made Claude Code show the reminder as a "Stop hook error". As context it shows as "Stop hook feedback"."""
    settings, _ = setup(tmp_path)
    work = work_project(tmp_path)
    stdin = io.StringIO(json.dumps({"cwd": str(work), "stop_hook_active": False}))
    assert hooks.main(["stop"], stdin, write_ini(tmp_path, settings), NOW) == 0
    out = capsys.readouterr()
    answer = json.loads(out.out)["hookSpecificOutput"]
    assert answer["hookEventName"] == "Stop" and "create DEMO-42" in answer["additionalContext"]
    assert out.err == ""


def test_main_stop_never_reminds_twice_in_a_row(tmp_path, capsys):
    settings, _ = setup(tmp_path)
    work = work_project(tmp_path)
    stdin = io.StringIO(json.dumps({"cwd": str(work), "stop_hook_active": True}))     # Claude carried on after a reminder
    assert hooks.main(["stop"], stdin, write_ini(tmp_path, settings), NOW) == 0
    out = capsys.readouterr()
    assert (out.out, out.err) == ("", "")


def test_main_session_start_prints_hook_json(tmp_path, capsys):
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path, log=None)
    pn.create(projects, work, "", "", NOW)
    stdin = io.StringIO(json.dumps({"cwd": str(work), "source": "startup"}))
    assert hooks.main(["session-start"], stdin, write_ini(tmp_path, settings), NOW) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"]["hookEventName"] == "SessionStart"
    assert "new project folder" in out["hookSpecificOutput"]["additionalContext"]
    assert "systemMessage" not in out


def test_main_session_start_tells_you_about_new_cards(tmp_path, capsys):
    settings, _ = setup(tmp_path)
    work_project(tmp_path, "DEMO-1")
    stdin = io.StringIO(json.dumps({"cwd": str(tmp_path), "source": "startup"}))
    assert hooks.main(["session-start"], stdin, write_ini(tmp_path, settings), NOW) == 0
    out = json.loads(capsys.readouterr().out)
    assert out == {"systemMessage": "Dashboard: added cards for DEMO-1 (folders in work_repos)."}


def test_main_prints_nothing_when_there_is_nothing_to_say(tmp_path, capsys):
    settings, _ = setup(tmp_path)
    stdin = io.StringIO(json.dumps({"cwd": str(tmp_path), "source": "startup"}))
    assert hooks.main(["session-start"], stdin, write_ini(tmp_path, settings), NOW) == 0
    assert capsys.readouterr().out == ""


def test_main_problems_never_block_claude(tmp_path, capsys):
    stdin = io.StringIO(json.dumps({"cwd": str(tmp_path)}))
    assert hooks.main(["stop"], stdin, tmp_path / "missing.ini", NOW) == 1      # exit 1 = shown, not blocking
    assert "settings.ini" in capsys.readouterr().err
    assert hooks.main(["stop"], io.StringIO("not json"), write_ini(tmp_path, setup(tmp_path)[0]), NOW) == 0


# ---------- milestone guard: one milestone per session ----------

SESSION = "demo-session-1"
REQS = """## Milestones
- [ ] M<n> — <what it delivers> · Done when: <proof>
- [x] M1 — read the file · Done when: test_read passes
- [ ] M2 — parse the alarm file · Done when: test_parse passes
- [ ] M3 — email the report · Done when: user check — report arrives
"""


def ticket(tmp_path, reqs=REQS, log=LOG, git=True):
    """A set-up work_repos ticket with requirements.md (M1 ticked, M2 next) and a card. git=False: no .git folder."""
    settings, projects = setup(tmp_path)
    work = work_project(tmp_path, log=log)
    if git:
        (work / ".git").mkdir()
    if reqs is not None:
        (work / "requirements.md").write_text(reqs, encoding="utf-8")
    pn.create(projects, work, "", "", NOW)
    return settings, work


def begin(settings, work, source="startup", session=SESSION):
    return hooks.session_start({"cwd": str(work), "source": source, "session_id": session}, settings, NOW)


def tick(work, milestone="M2"):
    reqs = work / "requirements.md"
    reqs.write_text(reqs.read_text(encoding="utf-8").replace(f"- [ ] {milestone} ", f"- [x] {milestone} "),
                    encoding="utf-8")
    return reqs


def edited(path, session=SESSION):
    return hooks.after_edit({"session_id": session, "cwd": str(path.parent),
                             "tool_name": "Edit", "tool_input": {"file_path": str(path)}}, NOW)


def notepad(work, session=SESSION):
    return work / ".claude" / f"milestone-{session}.json"


def days_old(path, days):
    """Make a file look this many days older than NOW (the hooks' clock in these tests, not the real one)."""
    t = NOW.timestamp() - days * 24 * 3600
    os.utime(path, (t, t))


def test_session_start_writes_a_notepad_of_what_is_ticked_now(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    assert json.loads(notepad(work).read_text(encoding="utf-8"))["ticked"] == ["M1"]


def test_session_start_after_compact_or_resume_keeps_the_notepad(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    tick(work)
    for source in ("compact", "resume"):
        begin(settings, work, source)
        assert json.loads(notepad(work).read_text(encoding="utf-8"))["ticked"] == ["M1"]
    begin(settings, work, "clear")                       # /clear = a fresh start
    assert json.loads(notepad(work).read_text(encoding="utf-8"))["ticked"] == ["M1", "M2"]


def test_session_start_deletes_notepads_older_than_two_days(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work, session="old")
    begin(settings, work, session="yesterday")
    days_old(notepad(work, "old"), 3)
    days_old(notepad(work, "yesterday"), 1)
    begin(settings, work)
    assert not notepad(work, "old").exists() and notepad(work, "yesterday").exists() and notepad(work).exists()


def test_session_start_without_a_session_id_or_outside_a_ticket_writes_no_notepad(tmp_path):
    settings, work = ticket(tmp_path)
    hooks.session_start({"cwd": str(work), "source": "startup"}, settings, NOW)
    begin(settings, tmp_path)
    assert not (work / ".claude").exists() and not (tmp_path / ".claude").exists()


def test_session_start_in_a_ticket_without_real_milestones_points_to_clear_ticket(tmp_path):
    settings, work = ticket(tmp_path, reqs="## Milestones\n- [ ] M<n> — <what> · Done when: <proof>\n")
    context, _ = begin(settings, work)
    assert "ticket-flow:clear-ticket" in context and "clear-requirements" not in context
    (tmp_path / "b").mkdir()
    settings, work = ticket(tmp_path / "b", reqs=None)
    assert "ticket-flow:clear-ticket" in begin(settings, work)[0]


def test_session_start_in_a_paused_ticket_without_milestones_says_nothing(tmp_path):
    settings, work = ticket(tmp_path, reqs="none yet — waiting for approval\n",
                            log=LOG.replace("M2 — parse the alarm file", "PENDING (user, 2026-10-22): waiting."))
    # Only the handoff offer: the flow is on with no gates.json (final review must-fix 1).
    assert begin(settings, work) == (handoff.NO_HANDOFF, "")


def test_editing_another_file_says_nothing(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    assert edited(work / "tracking_log.md") == ""
    assert edited(work / "src" / "requirements.md") == ""       # not the ticket's own requirements.md


def test_ticking_a_milestone_gives_claude_the_checklist_once(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    message = edited(tick(work))
    assert "M2 ticked" in message and "ticket-flow:build-milestone" in message
    assert "ticket-flow:code-reviewer" in message and "/code-review low" not in message     # the strict review only
    assert "## Last update" in message and "2026-10-23 — M2 ticked" in message
    assert "Phase" not in message and "STOP" in message and "do not start the next one" in message
    assert 0 <= message.index("git commit") < message.index("Tell the user")
    assert "by name" in message and "git add ." not in message      # never every file in the folder at once
    assert "Never push" in message
    assert edited(work / "requirements.md") == ""              # told once, not on every later edit


def test_the_checklist_after_a_tick_follows_step_6_of_build_milestone(tmp_path):
    """Decided 2026-11-16: only a "must fix" holds the tick, and a user check needs the user's own answer."""
    settings, work = ticket(tmp_path)
    begin(settings, work)
    message = edited(tick(work))
    assert "every finding is fixed or logged" not in message
    assert 'every "must fix" is fixed, or is in review-notes.md with the user\'s reason' in message
    commit = message[message.index("git add"):message.index("git commit")]
    assert "review-notes.md if it is there" in commit           # else the next session finds it as a leftover change
    assert "confirmed it in chat" not in message
    assert "in their own words" in message and "does not count" in message   # not a "yes" to an answer Claude said first


def test_the_checklist_after_a_tick_asks_for_the_users_answer_to_every_finding(tmp_path):
    """Review finding 2026-11-16: a review that passed with notes was ticked before the user got to pick."""
    settings, work = ticket(tmp_path)
    begin(settings, work)
    message = edited(tick(work))
    assert "answered every finding" in message
    assert '"No answer yet"' in message and '"Open"' in message  # the same two lists Step 6 of build-milestone reads
    assert message.index('"No answer yet"') < message.index("If either is missing")  # so the guard sentence covers it


@pytest.mark.parametrize("name", ["TICKED", "LOCKED_CAN"])
def test_the_tick_texts_never_ask_for_an_untick(name):
    """Final review 9: in block mode the milestone guard refuses an untick, so no text may order one."""
    text = getattr(hooks, name)
    assert "untick it in requirements.md" not in text and "untick it and do that first" not in text
    assert "stays ticked: never untick it" in text


def test_the_tick_text_asks_for_the_tested_ok_the_guard_takes():
    """Final review 10: block mode's tick-proof and commit check accept only the typed words `tested ok`."""
    assert "`tested ok`" in hooks.TICKED
    assert "in their own words" in hooks.TICKED and "does not count" in hooks.TICKED   # the open question stays


def test_an_edit_without_a_new_tick_says_nothing(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    assert edited(work / "requirements.md") == ""               # M1 was ticked before the session


def test_no_notepad_means_no_milestone_checks(tmp_path):
    settings, work = ticket(tmp_path)
    tick(work)
    assert edited(work / "requirements.md") == ""
    assert hooks.prompt({"session_id": SESSION, "cwd": str(work)}) == hooks.ONE_STEP
    assert stop(settings, work) == (0, "")


def test_every_prompt_gets_the_one_step_reminder_anywhere():
    assert hooks.prompt({}) == hooks.ONE_STEP
    assert "ONE step" in hooks.ONE_STEP and "wait" in hooks.ONE_STEP


def test_after_a_tick_every_prompt_also_says_start_a_new_session(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    assert hooks.prompt({"session_id": SESSION, "cwd": str(work / "tests")}) == hooks.ONE_STEP
    tick(work)
    said = hooks.prompt({"session_id": SESSION, "cwd": str(work / "tests")})
    assert said.startswith(hooks.ONE_STEP) and "M2" in said and "new session" in said


def test_stop_after_a_tick_asks_once_for_the_tracking_log_update(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    tick(work)
    code, message = stop(settings, work)
    assert code == 2 and "2026-10-23 — M2 ticked" in message
    assert "## Now working on still names M2" in message and "M3" in message
    assert stop(settings, work, active=True) == (0, "")


def test_stop_is_quiet_once_the_tracking_log_is_updated(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    tick(work)
    (work / "tracking_log.md").write_text(
        LOG.replace("M2 — parse the alarm file\nand write its tests.", "M3 — email the report")
           .replace("2026-10-22 — M1 ticked, 4 tests green.", "2026-10-23 — M2 ticked, test_parse passes."),
        encoding="utf-8")
    assert stop(settings, work) == (0, "")


def test_stop_names_only_what_is_still_missing(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    tick(work)
    (work / "tracking_log.md").write_text(LOG.replace("2026-10-22 — M1", "2026-10-23 — M2"), encoding="utf-8")
    code, message = stop(settings, work)
    assert code == 2 and "Now working on still names M2" in message and "## Last update" not in message


def test_a_session_id_cannot_point_outside_the_claude_folder(tmp_path):
    assert hooks.notepad_file(tmp_path, "../../evil") is None
    assert hooks.notepad_file(tmp_path, "") is None


def test_main_prompt_prints_context_json_even_without_settings(tmp_path, capsys):
    stdin = io.StringIO(json.dumps({"session_id": SESSION, "cwd": str(tmp_path)}))
    assert hooks.main(["prompt"], stdin, tmp_path / "missing.ini", NOW) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["hookSpecificOutput"] == {"hookEventName": "UserPromptSubmit", "additionalContext": hooks.ONE_STEP}
    assert hooks.main(["prompt"], io.StringIO("not json"), tmp_path / "missing.ini", NOW) == 0


def test_main_after_edit_prints_context_json_only_after_a_tick(tmp_path, capsys):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    event = {"session_id": SESSION, "cwd": str(work), "tool_name": "Edit",
             "tool_input": {"file_path": str(work / "requirements.md")}}
    assert hooks.main(["after-edit"], io.StringIO(json.dumps(event)), tmp_path / "missing.ini", NOW) == 0
    assert capsys.readouterr().out == ""
    tick(work)
    assert hooks.main(["after-edit"], io.StringIO(json.dumps(event)), tmp_path / "missing.ini", NOW) == 0
    out = json.loads(capsys.readouterr().out)["hookSpecificOutput"]
    assert out["hookEventName"] == "PostToolUse" and "M2 ticked" in out["additionalContext"]


def test_a_session_that_writes_requirements_md_has_no_milestone_checks(tmp_path):
    settings, work = ticket(tmp_path, reqs=None)
    begin(settings, work)
    assert not notepad(work).exists()
    (work / "requirements.md").write_text(REQS.replace("- [ ] M2", "- [x] M2"), encoding="utf-8")
    assert edited(work / "requirements.md") == ""


def test_now_working_on_counts_only_when_it_starts_with_the_ticked_milestone(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    tick(work)
    (work / "tracking_log.md").write_text(
        LOG.replace("M2 — parse the alarm file\nand write its tests.", "M3 — extend the M2 parser")
           .replace("2026-10-22 — M1 ticked", "2026-10-23 — M2 ticked"), encoding="utf-8")
    assert stop(settings, work) == (0, "")


def test_todays_line_must_name_the_ticked_milestone(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    tick(work)
    (work / "tracking_log.md").write_text(
        LOG.replace("M2 — parse the alarm file", "M3 — email the report")
           .replace("2026-10-22 — M1 ticked, 4 tests green.", "2026-10-23 — started M2 this morning, then M3 prep."),
        encoding="utf-8")
    code, message = stop(settings, work)
    assert code == 2 and "2026-10-23 — M2 ticked" in message


def test_stop_asks_about_each_milestone_once_per_session(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    tick(work)
    assert stop(settings, work)[0] == 2
    assert stop(settings, work) == (0, "")              # a later reply, log still not updated: not asked again
    tick(work, "M3")
    code, message = stop(settings, work)
    assert code == 2 and "M3" in message and "M2" not in message.split(":")[0]


def test_a_locked_old_notepad_does_not_stop_this_sessions_notepad(tmp_path):
    settings, work = ticket(tmp_path)
    stuck = work / ".claude" / "milestone-stuck.json"
    stuck.mkdir(parents=True)                            # can't be deleted like a file (like a locked file)
    days_old(stuck, 3)
    begin(settings, work)
    assert notepad(work).exists()


def test_each_prompt_keeps_a_long_session_notepad_fresh(tmp_path):
    settings, work = ticket(tmp_path)
    begin(settings, work)
    days_old(notepad(work), 3)
    hooks.prompt({"session_id": SESSION, "cwd": str(work)})
    begin(settings, work, session="second-window")
    assert notepad(work).exists()


def test_a_milestone_hook_problem_says_what_to_do(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(hooks, "find_notepad", lambda *a: (_ for _ in ()).throw(OSError("locked")))
    stdin = io.StringIO(json.dumps({"session_id": SESSION, "cwd": str(tmp_path)}))
    assert hooks.main(["prompt"], stdin, tmp_path / "missing.ini", NOW) == 0
    out = capsys.readouterr()
    assert hooks.ONE_STEP in out.out and "close" in out.err and "milestone-" in out.err


PAUSED = LOG.replace("M2 — parse the alarm file", "PENDING (user, 2026-10-22): waiting.")


def test_the_phase_line_of_an_old_ticket_is_ignored(tmp_path):
    """The Phase line is gone (decided 2026-11-15): the next step comes from the ticket's files, not from a label."""
    settings, work = ticket(tmp_path)
    before, _ = begin(settings, work)
    (work / "CLAUDE.md").write_text("# DEMO-42\n\n- **Phase:** 4-Review\n", encoding="utf-8")
    assert begin(settings, work)[0] == before
    assert "Phase" not in before and "writing-plans" not in before and "receiving-code-review" not in before


# ---------- local git offer at session start ----------

def test_session_start_offers_local_git_first_in_a_set_up_folder_without_it(tmp_path):
    settings, work = ticket(tmp_path, git=False)
    context, _ = begin(settings, work)
    assert "no local git" in context and "git init" in context and "Never push" in context
    assert "_templates" not in context and ".gitignore" in context       # the skill writes it, nothing is copied
    assert "by name" in context and "git add ." not in context
    assert '"git name"' in context                                       # README step name
    assert "/close-out" not in context and "/code-review" not in context
    assert 0 <= context.index("git init") < context.index("was started before ticket-flow")     # the git offer comes first


def test_session_start_never_offers_git_once_the_folder_has_it(tmp_path):
    settings, work = ticket(tmp_path)
    assert "git init" not in begin(settings, work)[0]


def test_session_start_never_offers_git_in_a_paused_ticket(tmp_path):
    settings, work = ticket(tmp_path, log=PAUSED, git=False)
    assert begin(settings, work) == (handoff.NO_HANDOFF, "")     # the handoff offer only (final review must-fix 1)


def test_session_start_never_offers_git_in_a_folder_still_being_set_up(tmp_path):
    settings, _ = setup(tmp_path)
    new = work_project(tmp_path, "DEMO-1", log=None, files=["ticket.md"])
    old = work_project(tmp_path, "DEMO-2", log=None, files=["notes.md"])
    for work in (new, old):
        assert "git init" not in begin(settings, work)[0]


# ---------- missing .gitignore lines (folder layout v2, decided 2026-12-05: a hook, not a written rule) ----------

OLD_IGNORE = "# Python caches\n__pycache__/\n*.csv\n"
NEW_LINES = ["meetings/", "drafts/", "data/", "old/"]


def on_branch(work, branch):
    (work / ".git").mkdir(exist_ok=True)
    (work / ".git" / "HEAD").write_text(f"ref: refs/heads/{branch}\n", encoding="utf-8")


def old_ignore(work, text=OLD_IGNORE, newline="\n"):
    with open(work / ".gitignore", "w", encoding="utf-8", newline="") as file:
        file.write(text.replace("\n", newline))


def test_an_old_gitignore_gets_the_missing_lines_and_claude_commits_it_on_the_main_line(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work)
    context, _ = begin(settings, work)
    text = (work / ".gitignore").read_text(encoding="utf-8")
    assert text.startswith(OLD_IGNORE)                                    # the old lines stay
    assert all(line in text.splitlines() for line in NEW_LINES)
    assert "git add .gitignore" in context and "git commit" in context and "Never push" in context
    assert '-- .gitignore' in context                                     # review 2026-12-05: never what is already staged


def test_master_is_the_main_line_too(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "master")
    old_ignore(work)
    assert "git commit" in begin(settings, work)[0]


def test_the_lines_are_added_once(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work)
    begin(settings, work)
    after_first = (work / ".gitignore").read_text(encoding="utf-8")
    context, _ = begin(settings, work, session="second-session")
    assert (work / ".gitignore").read_text(encoding="utf-8") == after_first
    assert ".gitignore" not in context


def test_only_the_missing_lines_are_added_in_any_spelling_git_reads_the_same(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work, OLD_IGNORE + "meetings\n/drafts/\n/data\n")
    begin(settings, work)
    added = (work / ".gitignore").read_text(encoding="utf-8")[len(OLD_IGNORE) + len("meetings\n/drafts/\n/data\n"):]
    assert "old/" in added.splitlines()
    assert not any(line in added.splitlines() for line in ("meetings/", "drafts/", "data/"))


def test_on_another_branch_the_lines_are_added_but_not_committed(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "fix/report")
    old_ignore(work)
    context, _ = begin(settings, work)
    assert "drafts/" in (work / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "fix/report" in context and "do not commit" in context and "git commit" not in context


def test_a_detached_head_is_not_the_main_line(tmp_path):
    settings, work = ticket(tmp_path)
    (work / ".git" / "HEAD").write_text("3f2a9c1d0b8e7f6a5c4b3a2918d7e6f5a4b3c2d1\n", encoding="utf-8")
    old_ignore(work)
    context, _ = begin(settings, work)
    assert "do not commit" in context and "git commit" not in context


def test_without_git_the_lines_are_added_and_nothing_is_committed(tmp_path):
    settings, work = ticket(tmp_path, git=False)
    old_ignore(work)
    context, _ = begin(settings, work)
    assert "drafts/" in (work / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "git add .gitignore" not in context


def test_no_gitignore_means_nothing_is_written(tmp_path):
    """The starter file comes from clear-ticket (or the local git offer), with every line in it."""
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    begin(settings, work)
    assert not (work / ".gitignore").exists()


def test_a_closed_ticket_is_left_as_it_is(tmp_path):
    settings, work = ticket(tmp_path, reqs=REQS + "\n## Closed (2026-11-20): done\n")
    on_branch(work, "main")
    old_ignore(work)
    context, _ = begin(settings, work)
    assert (work / ".gitignore").read_text(encoding="utf-8") == OLD_IGNORE
    assert "git add .gitignore" not in context


HANDOFF_LINES = ["handoffs/HANDOFF.md", "handoffs/HANDOFF-new.md", "COMPLETED_HANDOFFS/"]
LAYOUT_BLOCK = "\n# Meeting notes, drafts for people, exports: kept on this laptop only\n" + "".join(
    f"{line}\n" for line in NEW_LINES)


def test_an_old_gitignore_also_gets_the_handoff_lines_under_their_own_heading(tmp_path):
    """Setup rethink M10: the skills no longer git add the handoff, so every open ticket must ignore it, also one
    whose handoff no Write made (the convert tool's). Else git status shows handoffs/ as a leftover change."""
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work)
    context, _ = begin(settings, work)
    lines = (work / ".gitignore").read_text(encoding="utf-8").splitlines()
    heading = lines.index("# The handoff: kept on this laptop only")
    assert lines[heading + 1:heading + 4] == HANDOFF_LINES
    assert lines[heading - 1] == "" and lines.index("old/") < heading        # its own block, after the layout block
    assert all(lines.count(line) == 1 for line in NEW_LINES + HANDOFF_LINES)
    assert all(line in context for line in HANDOFF_LINES)


def test_a_gitignore_that_only_lacks_the_handoff_lines_gets_only_those(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work, OLD_IGNORE + LAYOUT_BLOCK)
    context, _ = begin(settings, work)
    added = (work / ".gitignore").read_text(encoding="utf-8")[len(OLD_IGNORE + LAYOUT_BLOCK):]
    assert added == "\n# The handoff: kept on this laptop only\n" + "".join(f"{line}\n" for line in HANDOFF_LINES)
    assert "meetings/" not in context and "git add .gitignore" in context


def test_a_handoff_line_in_any_spelling_git_reads_the_same_is_not_added_twice(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work, OLD_IGNORE + LAYOUT_BLOCK + "/handoffs/HANDOFF.md\nCOMPLETED_HANDOFFS\n")
    begin(settings, work)
    lines = (work / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "handoffs/HANDOFF-new.md" in lines
    assert "handoffs/HANDOFF.md" not in lines and "COMPLETED_HANDOFFS/" not in lines


def test_after_the_start_hook_a_handoff_write_has_no_line_left_to_add(tmp_path):
    """The two hooks that add these lines (session start, after a Write) agree on what is already there."""
    import handoff
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work)
    begin(settings, work)
    assert handoff.add_ignores(work) == []


def test_windows_line_endings_stay_windows_line_endings(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work, newline="\r\n")
    begin(settings, work)
    raw = (work / ".gitignore").read_bytes()
    assert b"drafts/\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b"")


def test_a_gitignore_that_cannot_be_changed_is_said_in_plain_words(tmp_path, monkeypatch):
    """Decided 2026-12-05 (2B): the user hears it and what to do. Never a crash at session start."""
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    old_ignore(work)
    def locked(*args, **kwargs):
        raise PermissionError("locked")
    monkeypatch.setattr(hooks, "append_text", locked)
    context, _ = begin(settings, work)
    assert (work / ".gitignore").read_text(encoding="utf-8") == OLD_IGNORE
    assert "git add .gitignore" not in context
    assert "Couldn't add" in context and "close .gitignore" in context and "UTF-8" in context and "next session" in context


def test_a_gitignore_in_another_code_page_is_said_too(tmp_path):
    settings, work = ticket(tmp_path)
    on_branch(work, "main")
    (work / ".gitignore").write_bytes("# r\xe9sum\xe9s\n*.csv\n".encode("cp1252"))
    context, _ = begin(settings, work)
    assert "Couldn't add" in context and "UTF-8" in context
