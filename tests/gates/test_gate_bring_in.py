"""Milestone 25b: the two bring-in guards.

(1) A shell move or copy of a folder from outside work_repos into it is refused: the bring-in script moves all or
nothing, a shell command can leave half a folder in each place. (2) After the bring-in script ran, a Write/Edit inside
the folder it brought in is refused for the rest of that session: "Open Claude in that folder to start work on it".
Both refuse unless the project the session started in says "new_guards": "off" (milestone 31), there log WOULD-BLOCK.
Here the session's project is work_repos itself. All folders are fake (tmp_path).
"""

import io
import json

import pytest

import bring_in
import gate_bring_in
import gates


@pytest.fixture
def work_repos(repo, monkeypatch):
    """The session's project is work_repos, and settings.ini says so (settings.ini is tested on its own)."""
    monkeypatch.setattr(gate_bring_in, "work_repos_folder", lambda root: repo)
    return repo


@pytest.fixture
def outside(tmp_path):
    """A made-up repo outside work_repos, with a space in its path."""
    folder = tmp_path / "else where" / "OLD_REPORT"
    folder.mkdir(parents=True)
    (folder / "report.py").write_text("x = 1\n", encoding="utf-8")
    return folder


def guards_on(root):
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def shell(cwd, command, session="s1"):
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(cwd), "tool_name": "Bash",
            "tool_input": {"command": command}}


def edit(cwd, file, tool="Write", session="s1"):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    return {"hook_event_name": "PreToolUse", "session_id": session, "cwd": str(cwd), "tool_name": tool,
            "tool_input": {key: str(file), "content": "x"}}


def bring_in_ran(work_repos, outside):
    """The hook sees the bring-in run, then the script moves the folder in (a refused run moves nothing)."""
    fire(shell(work_repos, f'python3 "/plugin/scripts/run_bring_in.py" "{outside}"'))
    outside.rename(work_repos / outside.name)


def moves(outside, work_repos):
    return [
        f'mv "{outside}" "{work_repos}/"',
        f'cp -r "{outside}" "{work_repos}/OLD_REPORT"',
        f'Move-Item "{outside}" "{work_repos}/OLD_REPORT"',
        f'Copy-Item -Recurse -Path "{outside}" -Destination "{work_repos}"',
        f'robocopy "{outside}" "{work_repos}/OLD_REPORT" /E',
        f'cd /tmp && mv "{outside}" "{work_repos}"',
    ]


# ---------- guard 1: a shell move or copy into work_repos ----------

@pytest.mark.parametrize("number", range(6))
def test_a_shell_move_into_work_repos_is_refused_where_new_guards_are_on(number, work_repos, outside, capsys):
    guards_on(work_repos)

    assert fire(shell(work_repos, moves(outside, work_repos)[number])) == 2
    err = capsys.readouterr().err
    assert "bring-in-shell" in err and "bring-in-repo" in err
    assert "BLOCKED bring-in-shell" in log_of(work_repos)
    assert outside.is_dir()


@pytest.mark.parametrize("number", range(6))
def test_a_shell_move_into_work_repos_only_logs_where_the_project_turns_them_off(number, work_repos, outside):
    guards_off(work_repos)
    assert fire(shell(work_repos, moves(outside, work_repos)[number])) == 0
    assert "WOULD-BLOCK bring-in-shell" in log_of(work_repos)


def test_a_move_with_short_paths_from_inside_work_repos_is_refused(work_repos, outside):
    guards_on(work_repos)

    assert fire(shell(work_repos, 'mv "../else where/OLD_REPORT" .')) == 2


@pytest.mark.parametrize("command", [
    'mv "{outside}" "{tmp}/other_place"',                                    # names no work_repos path
    'python3 "/plugin/scripts/run_bring_in.py" "{outside}"',                 # the bring-in script's own run
    'python3 "/plugin/scripts/run_bring_in.py" "{outside}" --into 1',
    'cp "{outside}/report.py" "{work_repos}/notes.py"',                      # a file, not a folder
    'mv "{work_repos}/a" "{work_repos}/b"',                                  # inside work_repos only
    'mv "{work_repos}/app.py" "{outside}"',                                  # out of work_repos, not into it
    'ls "{outside}" "{work_repos}"',                                         # no move or copy
    'cp -R -d "{work_repos}/a" "{outside}"',                                 # cp -d is no destination flag
])
def test_these_commands_pass(command, work_repos, outside, tmp_path):
    guards_on(work_repos)
    (work_repos / "a").mkdir()

    command = command.format(outside=outside, work_repos=work_repos, tmp=tmp_path)
    assert fire(shell(work_repos, command)) == 0
    assert "bring-in" not in log_of(work_repos)


def test_no_work_repos_setting_means_no_guard(work_repos, outside, monkeypatch):
    guards_on(work_repos)
    monkeypatch.setattr(gate_bring_in, "work_repos_folder", lambda root: None)

    assert fire(shell(work_repos, f'mv "{outside}" "{work_repos}"')) == 0


# ---------- guard 2: no edit inside the folder brought in, for the rest of that session ----------

@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit", "NotebookEdit"])
def test_an_edit_in_the_folder_brought_in_is_refused_for_that_session(tool, work_repos, outside, capsys):
    guards_on(work_repos)
    bring_in_ran(work_repos, outside)

    assert fire(edit(work_repos, work_repos / "OLD_REPORT" / "report.py", tool)) == 2
    err = capsys.readouterr().err
    assert "bring-in-edit" in err and "Open Claude in that folder to start work on it" in err
    assert "BLOCKED bring-in-edit" in log_of(work_repos)


def test_an_edit_in_the_folder_brought_in_only_logs_where_the_project_turns_them_off(work_repos, outside):
    guards_off(work_repos)
    bring_in_ran(work_repos, outside)

    assert fire(edit(work_repos, work_repos / "OLD_REPORT" / "report.py")) == 0
    assert "WOULD-BLOCK bring-in-edit" in log_of(work_repos)


def test_a_join_guards_the_ticket_folder_it_joined(work_repos, outside):
    guards_on(work_repos)
    for name in ("ABC-1", "_templates", "zz-other"):
        (work_repos / name).mkdir()
    fire(shell(work_repos, f'python "C:/plugin/scripts/run_bring_in.py" "{outside}" --into 1'))
    (work_repos / "ABC-1").rename(work_repos.parent / "ABC-1_notes_backup")   # the join, as bring_in.py does it
    outside.rename(work_repos / "ABC-1")

    assert fire(edit(work_repos, work_repos / "ABC-1" / "handoffs" / "HANDOFF.md")) == 2
    assert fire(edit(work_repos, work_repos / "zz-other" / "x.md")) == 0


@pytest.mark.parametrize("before", ["", "--list", "{run} --list"])
def test_edits_pass_when_nothing_was_brought_in(before, work_repos, outside):
    guards_on(work_repos)
    if before:
        fire(shell(work_repos, before.format(run='python3 "/plugin/scripts/run_bring_in.py"')))

    assert fire(edit(work_repos, work_repos / "OLD_REPORT" / "report.py")) == 0
    assert "bring-in-edit" not in log_of(work_repos)


def test_another_session_may_edit_the_folder_brought_in(work_repos, outside):
    guards_on(work_repos)
    bring_in_ran(work_repos, outside)

    assert fire(edit(work_repos, work_repos / "OLD_REPORT" / "report.py", session="s2")) == 0


def test_an_edit_next_to_the_folder_brought_in_passes(work_repos, outside):
    guards_on(work_repos)
    bring_in_ran(work_repos, outside)

    assert fire(edit(work_repos, work_repos / "OLD_REPORT_2" / "x.py")) == 0
    assert fire(edit(work_repos, work_repos / "notes.md")) == 0


def test_a_refused_bring_in_guards_nothing(work_repos, outside):
    """Review fix: work_repos/OLD_REPORT already exists, so the script refuses and nothing moves. That other
    project stays open for edits."""
    guards_on(work_repos)
    (work_repos / "OLD_REPORT").mkdir()
    fire(shell(work_repos, f'python3 "/plugin/scripts/run_bring_in.py" "{outside}"'))

    assert outside.is_dir()                                  # the script refused: nothing moved
    assert fire(edit(work_repos, work_repos / "OLD_REPORT" / "main.py")) == 0
    assert "bring-in-edit" not in log_of(work_repos)


def test_a_refused_join_guards_nothing(work_repos, outside):
    """Review fix: a refused --into N (backup already there, a file locked) moves nothing: the ticket stays open."""
    guards_on(work_repos)
    (work_repos / "ABC-1").mkdir()
    fire(shell(work_repos, f'python3 "/plugin/scripts/run_bring_in.py" "{outside}" --into 1'))

    assert fire(edit(work_repos, work_repos / "ABC-1" / "main.py")) == 0


def test_the_guards_number_the_folders_as_the_script_does(work_repos):
    """--into N means folder N of bring_in.py --list: the two lists must stay the same."""
    for name in ("b-ticket", "A-ticket", "_templates", ".hidden", "PROD_SCRIPTS", "c"):
        (work_repos / name).mkdir(exist_ok=True)
    (work_repos / "PROD_SCRIPTS" / ".work-assistant-completed").write_text("tag\n", encoding="utf-8")

    assert gate_bring_in.choices(work_repos) == bring_in.choices(work_repos)


# ---------- settings.ini ----------

def test_work_repos_comes_from_settings_ini(tmp_path, monkeypatch):
    home = tmp_path / "work-assistant"
    home.mkdir()
    (home / "settings.ini").write_text(f"brain_folder=/x\nwork_repos_folder = {tmp_path / 'wr'}\n", encoding="utf-8")
    monkeypatch.setattr(gate_bring_in.gate_edit, "work_assistant_folder", lambda: home)

    assert gate_bring_in.work_repos_folder(tmp_path) == tmp_path / "wr"


@pytest.mark.parametrize("text", [None, "brain_folder=/x\n", "work_repos_folder=relative/path\n"])
def test_no_usable_work_repos_line_means_none(text, tmp_path, monkeypatch):
    home = tmp_path / "work-assistant"
    home.mkdir()
    if text is not None:
        (home / "settings.ini").write_text(text, encoding="utf-8")
    monkeypatch.setattr(gate_bring_in.gate_edit, "work_assistant_folder", lambda: home)

    assert gate_bring_in.work_repos_folder(tmp_path) is None


def test_the_old_settings_name_work_jira_folder_still_counts(tmp_path, monkeypatch):
    """notes.load_settings still reads a settings.ini from before the rename: so must the guards."""
    home = tmp_path / "work-assistant"
    home.mkdir()
    (home / "settings.ini").write_text(f"work_jira_folder={tmp_path / 'old'}\n", encoding="utf-8")
    monkeypatch.setattr(gate_bring_in.gate_edit, "work_assistant_folder", lambda: home)

    assert gate_bring_in.work_repos_folder(tmp_path) == tmp_path / "old"


def test_the_new_settings_name_wins_over_the_old_one(tmp_path, monkeypatch):
    home = tmp_path / "work-assistant"
    home.mkdir()
    (home / "settings.ini").write_text(f"work_jira_folder={tmp_path / 'old'}\nwork_repos_folder={tmp_path / 'new'}\n",
                                       encoding="utf-8")
    monkeypatch.setattr(gate_bring_in.gate_edit, "work_assistant_folder", lambda: home)

    assert gate_bring_in.work_repos_folder(tmp_path) == tmp_path / "new"


def test_both_readmes_name_the_two_guards():
    """Both READMEs get every ticket-flow change (CLAUDE.md, Files)."""
    root = __import__("pathlib").Path(__file__).resolve().parents[2]
    plugin = " ".join((root / "ticket-flow" / "README.md").read_text(encoding="utf-8").split())
    main = " ".join((root / "README.md").read_text(encoding="utf-8").split())
    assert "scripts/gates/gate_bring_in.py" in plugin and "Open Claude in that folder to start work on it" in plugin
    assert "cannot move a folder into `work_repos` with its own shell command" in main
