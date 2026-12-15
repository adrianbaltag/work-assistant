"""bring_in.py: move a folder from outside work_repos into it, whole. Fake folders only (tmp_path)."""
import errno
import importlib.util
import re
from datetime import datetime
from pathlib import Path, PureWindowsPath

import pytest

import bring_in
import notes
import project_note
from test_completed import card
from test_ticket_flow import front_matter
from test_ticket_flow_hooks import copied_plugin, pointer

PLUGIN = Path(__file__).resolve().parent.parent / "ticket-flow"


@pytest.fixture
def work_repos(tmp_path):
    folder = tmp_path / "work_repos"
    folder.mkdir()
    return folder


@pytest.fixture
def repo(tmp_path):
    """A made-up repo outside work_repos: a committed file, a git folder and a file git never saw."""
    folder = tmp_path / "elsewhere" / "OLD_REPORT"
    (folder / ".git").mkdir(parents=True)
    (folder / ".git" / "HEAD").write_text("ref: refs/heads/master\n", encoding="utf-8")
    (folder / "report.py").write_text("x = 1\n", encoding="utf-8")
    (folder / "dev").mkdir()
    (folder / "dev" / "scratch.py").write_text("not committed\n", encoding="utf-8")
    return folder


def shown(relative):
    """A file's place inside the folder, as these tests write it: with / on Windows too."""
    return relative.as_posix()


def files_in(folder):
    return sorted(shown(path.relative_to(folder)) for path in folder.rglob("*") if path.is_file())


def test_the_tests_name_files_the_same_way_on_windows():
    """Review 2026-12-09: on Windows the list held dev\\scratch.py, and six tests compare it to dev/scratch.py."""
    assert shown(PureWindowsPath("dev", "scratch.py")) == "dev/scratch.py"


# ---------- the move ----------

def test_the_whole_folder_moves_into_work_repos_untracked_files_too(repo, work_repos):
    new_place = bring_in.bring_in(repo, work_repos)

    assert new_place == work_repos / "OLD_REPORT"
    assert files_in(new_place) == [".git/HEAD", "dev/scratch.py", "report.py"]
    assert not repo.exists()


# ---------- the stops: a plain message, nothing moved ----------

def stopped(folder, work_repos, projects=""):
    """The message bring_in stops with."""
    with pytest.raises(bring_in.Stop) as stop:
        bring_in.bring_in(folder, work_repos, projects)
    return str(stop.value)


def test_a_name_already_in_work_repos_stops_capitals_do_not_count(repo, work_repos):
    (work_repos / "old_report").mkdir()
    (work_repos / "old_report" / "notes.md").write_text("mine\n", encoding="utf-8")

    message = stopped(repo, work_repos)

    assert "old_report" in message and "already" in message and "Nothing was moved" in message
    assert files_in(repo) == [".git/HEAD", "dev/scratch.py", "report.py"]
    assert files_in(work_repos) == ["old_report/notes.md"]


def test_a_folder_on_another_drive_stops(repo, work_repos, monkeypatch):
    def other_drive(source, target):
        raise OSError(errno.EXDEV, "Invalid cross-device link")

    monkeypatch.setattr(bring_in.os, "rename", other_drive)

    message = stopped(repo, work_repos)

    assert "another drive" in message and "Nothing was moved" in message
    assert files_in(repo) == [".git/HEAD", "dev/scratch.py", "report.py"]


def test_a_file_open_in_another_program_stops(repo, work_repos, monkeypatch):
    def locked(source, target):
        raise PermissionError(13, "Permission denied", str(source))

    monkeypatch.setattr(bring_in.os, "rename", locked)

    message = stopped(repo, work_repos)

    assert "open in another program" in message and "Close" in message and "Nothing was moved" in message
    assert files_in(repo) == [".git/HEAD", "dev/scratch.py", "report.py"]
    assert list(work_repos.iterdir()) == []


def test_a_path_that_is_missing_or_is_a_file_stops(repo, work_repos, tmp_path):
    assert "No folder" in stopped(tmp_path / "elsewhere" / "NOT_THERE", work_repos)
    assert "No folder" in stopped(repo / "report.py", work_repos)
    assert (repo / "report.py").is_file()
    assert list(work_repos.iterdir()) == []


def test_a_folder_already_in_work_repos_stops(work_repos):
    ticket = work_repos / "ABC-1"
    (ticket / "src").mkdir(parents=True)

    assert "already in" in stopped(ticket, work_repos)
    assert "already in" in stopped(ticket / "src", work_repos)       # a folder deeper down is not pulled up
    assert (ticket / "src").is_dir()


def test_work_repos_itself_or_a_folder_around_it_stops(work_repos, tmp_path):
    assert "holds work_repos" in stopped(work_repos, work_repos)
    assert "holds work_repos" in stopped(tmp_path, work_repos)
    assert work_repos.is_dir()


@pytest.mark.parametrize("name", ["_templates", ".hidden"])
def test_a_name_work_repos_does_not_count_as_a_project_stops(name, work_repos, tmp_path):
    folder = tmp_path / "elsewhere" / name
    folder.mkdir(parents=True)

    message = stopped(folder, work_repos)

    assert "starts with" in message and "Rename" in message and "Nothing was moved" in message
    assert folder.is_dir() and list(work_repos.iterdir()) == []


def test_a_work_repos_folder_that_is_not_there_stops(repo, tmp_path):
    message = stopped(repo, tmp_path / "no_work_repos")

    assert "work_repos_folder=" in message and "settings.ini" in message
    assert repo.is_dir()


def test_any_other_failed_move_stops_with_the_reason(repo, work_repos, monkeypatch):
    def broken(source, target):
        raise OSError(errno.EIO, "Input/output error")

    monkeypatch.setattr(bring_in.os, "rename", broken)

    message = stopped(repo, work_repos)

    assert "Input/output error" in message and "Nothing was moved" in message


# ---------- review 2026-12-09: a name on the Completed tab, a session standing in the folder ----------
# An archived card never comes back by itself (project_note.import_missing skips it), so the folder would sit in
# work_repos without a card. Restore is the way back. A card archived because its folder left work_repos does return.

NOW = datetime(2026, 12, 9, 10, 0)


def archived_card(tmp_path, name, said):
    """A made-up projects folder with one card on the Completed tab. said = the History line that put it there."""
    projects = tmp_path / "projects"
    projects.mkdir(exist_ok=True)
    notes.archive_project(projects, card(projects, name), NOW, said=said)
    return projects


@pytest.mark.parametrize("said", [notes.COMPLETED, project_note.COMPLETED_CLOSED, project_note.MARKED_DONE])
def test_a_name_on_the_completed_tab_stops_and_points_to_restore(said, repo, work_repos, tmp_path):
    projects = archived_card(tmp_path, "old_report", said)              # capitals don't count

    message = stopped(repo, work_repos, projects)

    assert "Completed tab" in message and "Restore" in message and "Nothing was moved" in message
    assert files_in(repo) == [".git/HEAD", "dev/scratch.py", "report.py"]
    assert list(work_repos.iterdir()) == []


def test_a_card_archived_because_its_folder_left_work_repos_does_not_stop(repo, work_repos, tmp_path):
    projects = archived_card(tmp_path, "OLD_REPORT", project_note.MOVED_TO_PROD)

    assert bring_in.bring_in(repo, work_repos, projects) == work_repos / "OLD_REPORT"


def test_a_card_restored_to_the_dashboard_does_not_stop(repo, work_repos, tmp_path):
    projects = archived_card(tmp_path, "OLD_REPORT", notes.COMPLETED)
    card(projects, "OLD_REPORT")                                         # Restore brought it back

    assert bring_in.bring_in(repo, work_repos, projects) == work_repos / "OLD_REPORT"


def test_a_completed_card_not_saved_as_utf8_stops_and_says_how_to_save_it(repo, work_repos, tmp_path):
    """Recheck 2026-12-09: the advice was "close note.md", which changes nothing for a file in another encoding."""
    projects = archived_card(tmp_path, "OLD_REPORT", notes.COMPLETED)
    note = projects / "_archive" / "OLD_REPORT" / "note.md"
    note.write_bytes(b"\xff\xfe not utf-8")

    message = stopped(repo, work_repos, projects)

    assert str(note) in message and "Nothing was moved" in message
    assert "UTF-8" in message and "Save As" in message
    assert "Close" not in message and "reload this page" not in message
    assert repo.is_dir()


def test_a_completed_card_open_in_another_program_stops_and_says_close_it(repo, work_repos, tmp_path, monkeypatch):
    projects = archived_card(tmp_path, "OLD_REPORT", notes.COMPLETED)
    note = projects / "_archive" / "OLD_REPORT" / "note.md"
    read_text = Path.read_text

    def locked(self, *args, **kwargs):
        if self == note:
            raise PermissionError(13, "Permission denied", str(self))
        return read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", locked)

    message = stopped(repo, work_repos, projects)

    assert str(note) in message and "Nothing was moved" in message
    assert "Close" in message and "UTF-8" not in message
    assert repo.is_dir()


def unlistable(monkeypatch, folder):
    """Make one folder refuse to be listed, as a folder without read access does."""
    iterdir = Path.iterdir

    def locked(self):
        if self == folder:
            raise PermissionError(13, "Permission denied", str(self))
        return iterdir(self)

    monkeypatch.setattr(Path, "iterdir", locked)


def test_a_completed_tab_that_cannot_be_listed_stops_in_plain_words(repo, work_repos, tmp_path, monkeypatch, capsys):
    """Recheck 2 2026-12-09: this error left bring_in as a Python traceback, not as a plain message."""
    projects = archived_card(tmp_path, "OLD_REPORT", notes.COMPLETED)
    unlistable(monkeypatch, projects / "_archive")

    message = stopped(repo, work_repos, projects)

    assert str(projects / "_archive") in message and "Nothing was moved" in message and "try again" in message
    assert files_in(repo) == [".git/HEAD", "dev/scratch.py", "report.py"]
    assert bring_in.main([str(repo)], settings_path=settings_file(tmp_path, work_repos, projects)) == 1
    assert "Traceback" not in capsys.readouterr().err


def test_a_work_repos_that_cannot_be_listed_stops_in_plain_words(repo, work_repos, monkeypatch):
    unlistable(monkeypatch, work_repos)

    message = stopped(repo, work_repos)

    assert str(work_repos) in message and "Nothing was moved" in message and "try again" in message
    assert files_in(repo) == [".git/HEAD", "dev/scratch.py", "report.py"]


@pytest.mark.parametrize("below", ["", "dev"])
def test_a_session_standing_in_the_folder_stops(below, repo, work_repos, monkeypatch):
    """Windows cannot move a folder a program stands in; on a Mac the session would stand in a folder that is gone."""
    monkeypatch.chdir(repo / below)

    message = stopped(repo, work_repos)

    assert "Open Claude in your work_repos folder and ask again" in message and "Nothing was moved" in message
    assert files_in(repo) == [".git/HEAD", "dev/scratch.py", "report.py"]


def test_a_session_standing_next_to_the_folder_does_not_stop(repo, work_repos, monkeypatch):
    monkeypatch.chdir(repo.parent)

    assert bring_in.bring_in(repo, work_repos) == work_repos / "OLD_REPORT"


# ---------- the command: python bring_in.py "<folder>" ----------

def settings_file(tmp_path, work_repos, projects=None):
    path = tmp_path / "settings.ini"
    path.write_text(f"projects_folder={projects or tmp_path}\nwork_repos_folder={work_repos}\n", encoding="utf-8")
    return path


def test_the_command_moves_the_folder_and_says_the_new_place(repo, work_repos, tmp_path, capsys):
    code = bring_in.main([str(repo)], settings_path=settings_file(tmp_path, work_repos))

    assert code == 0
    assert str(work_repos / "OLD_REPORT") in capsys.readouterr().out
    assert (work_repos / "OLD_REPORT" / "dev" / "scratch.py").is_file()


def test_the_command_says_a_stop_in_plain_words_and_returns_1(repo, work_repos, tmp_path, capsys):
    (work_repos / "OLD_REPORT").mkdir()

    code = bring_in.main([str(repo)], settings_path=settings_file(tmp_path, work_repos))

    said = capsys.readouterr()
    assert code == 1 and said.out == ""
    assert "already in" in said.err and "Nothing was moved" in said.err
    assert repo.is_dir()


def test_the_command_stops_for_a_name_on_the_completed_tab(repo, work_repos, tmp_path, capsys):
    path = tmp_path / "settings.ini"
    projects = archived_card(tmp_path, "OLD_REPORT", notes.COMPLETED)
    path.write_text(f"projects_folder={projects}\nwork_repos_folder={work_repos}\n", encoding="utf-8")

    assert bring_in.main([str(repo)], settings_path=path) == 1
    assert "Restore" in capsys.readouterr().err
    assert repo.is_dir()


@pytest.mark.parametrize("work_repos_line", ["", "work_repos_folder=\n"])
def test_the_command_without_a_work_repos_setting_moves_nothing(work_repos_line, repo, tmp_path, capsys):
    path = tmp_path / "settings.ini"
    path.write_text(f"projects_folder={tmp_path}\n{work_repos_line}", encoding="utf-8")

    assert bring_in.main([str(repo)], settings_path=path) == 1
    assert "work_repos_folder=" in capsys.readouterr().err
    assert repo.is_dir()


def test_the_command_without_a_settings_file_moves_nothing(repo, tmp_path, capsys):
    assert bring_in.main([str(repo)], settings_path=tmp_path / "no_settings.ini") == 1
    assert "settings.ini" in capsys.readouterr().err
    assert repo.is_dir()


# ---------- the plugin's starter: ticket-flow/scripts/run_bring_in.py ----------

class Runner:
    """Stands in for subprocess.run: remembers the command, answers with an exit code or an error."""
    def __init__(self, code=0, error=None):
        self.code, self.error, self.commands = code, error, []

    def __call__(self, command):
        self.commands.append(command)
        if self.error:
            raise self.error
        return self.code


def fake_home(tmp_path, venv="bin/python"):
    """A made-up Work Assistant folder: the hook file and (unless venv=None) its own Python."""
    home = tmp_path / "work-assistant"
    home.mkdir()
    (home / "work_repos_hooks.py").write_text("# the hooks\n", encoding="utf-8")
    if venv:
        python = home / ".venv" / venv
        python.parent.mkdir(parents=True)
        python.write_text("", encoding="utf-8")
    return home


def load_starter():
    """Import the starter from its file, as Claude runs it: a script, not on the import path."""
    script = PLUGIN / "scripts" / "run_bring_in.py"
    spec = importlib.util.spec_from_file_location("run_bring_in", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def start(tmp_path, argv, home="found", runner=None, venv="bin/python"):
    """Run the starter as if the plugin was copied to Claude Code's cache."""
    runner = runner or Runner()
    claude = tmp_path / "no-claude-folder"
    if home == "found":
        home = fake_home(tmp_path, venv)
        claude = pointer(tmp_path, str(home))
    code = load_starter().main(argv, plugin_root=copied_plugin(tmp_path), claude=claude, run=runner)
    return code, runner, home


def test_the_starter_hands_the_folder_to_the_apps_own_python(tmp_path):
    code, runner, home = start(tmp_path, ["/elsewhere/OLD REPORT"], runner=Runner(code=0))

    assert code == 0
    assert runner.commands == [[str(home / ".venv" / "bin" / "python"), str(home / "bring_in.py"),
                                "/elsewhere/OLD REPORT"]]


def test_the_starter_passes_on_a_stop(tmp_path):
    code, runner, home = start(tmp_path, ["/elsewhere/OLD_REPORT"], runner=Runner(code=1))
    assert code == 1


def test_the_starter_without_the_app_folder_runs_nothing_and_says_what_to_do(tmp_path, capsys):
    code, runner, home = start(tmp_path, ["/elsewhere/OLD_REPORT"], home=None)

    assert code == 1 and runner.commands == []
    said = capsys.readouterr().err
    assert "check_setup.py" in said and "Nothing was moved" in said


def test_the_starter_without_the_apps_python_runs_nothing_and_says_what_to_do(tmp_path, capsys):
    code, runner, home = start(tmp_path, ["/elsewhere/OLD_REPORT"], venv=None)

    assert code == 1 and runner.commands == []
    said = capsys.readouterr().err
    assert ".venv" in said and "INSTALL.md" in said and "Nothing was moved" in said


def test_the_starter_that_cannot_start_python_says_so(tmp_path, capsys):
    code, runner, home = start(tmp_path, ["/elsewhere/OLD_REPORT"], runner=Runner(error=OSError("no such file")))

    assert code == 1
    assert "Nothing was moved" in capsys.readouterr().err


@pytest.mark.parametrize("argv", [[], ["/a", "/b"]])
def test_the_starter_wants_exactly_one_folder(tmp_path, argv, capsys):
    code, runner, home = start(tmp_path, argv)

    assert code == 1 and runner.commands == []
    assert "one folder" in capsys.readouterr().err


# ---------- the skill file, the version and the docs: only the lines other parts depend on ----------

REPO = PLUGIN.parent
SKILL = PLUGIN / "skills" / "bring-in-repo" / "SKILL.md"


def skill():
    meta, body = front_matter(SKILL.read_text(encoding="utf-8"))
    return meta, " ".join(body.split())


def test_the_skill_is_picked_when_the_user_says_bring_in():
    meta, body = skill()
    assert meta["name"] == "bring-in-repo"
    assert '"bring in <folder path>"' in meta["description"]
    assert len(meta["description"]) <= 1024 and "Use when" in meta["description"]
    assert "old notes folder" in meta["description"]        # that one is the second-brain skill's: say so
    assert len(SKILL.read_text(encoding="utf-8").splitlines()) <= 500


def test_the_skill_runs_the_starter_that_is_in_the_plugin():
    meta, body = skill()
    assert '"${CLAUDE_SKILL_DIR}/../../scripts/run_bring_in.py" "<whole path>"' in body
    assert (SKILL.parent / ".." / ".." / "scripts" / "run_bring_in.py").is_file()


def test_the_skill_never_moves_the_folder_another_way_and_touches_no_file_in_it():
    meta, body = skill()
    assert "Never move the folder another way" in body
    assert "Read, write or rename no file in the folder" in body
    assert "Open Claude in that folder" in body


def test_the_stop_for_a_session_standing_in_the_folder_is_in_the_code_not_the_skill():
    """Review 2026-12-09: a path check is code with a test (bring_in.py), so the skill does not say it again."""
    meta, body = skill()
    assert "Open Claude in your work_repos folder" not in body
    assert "Open Claude in your work_repos folder and ask again" in Path(bring_in.__file__).read_text(encoding="utf-8")


def test_every_plugin_script_the_move_file_names_is_there():
    """Review 2026-12-09: the docstring named ticket-flow/scripts/bring_in.py, which does not exist."""
    named = re.findall(r"ticket-flow/scripts/\w+\.py", bring_in.__doc__)
    assert named
    for path in named:
        assert (REPO / path).is_file(), path


def test_both_readmes_say_how_to_bring_in_a_repo():
    for path in (REPO / "README.md", PLUGIN / "README.md"):
        text = " ".join(path.read_text(encoding="utf-8").split())
        assert 'Say "bring in `<folder path>`"' in text, path
        assert "| `bring-in-repo` (skill) |" in text, path


def test_the_skill_shows_the_numbered_list_and_waits_before_any_move():
    """Retro 2026-12-09: a repo whose ticket folder has another name was nearly moved in as a second folder and card.
    His answer 2026-12-12: a numbered list, he picks the number, the script joins."""
    meta, body = skill()
    assert '"${CLAUDE_SKILL_DIR}/../../scripts/run_bring_in.py" --list' in body
    assert '"${CLAUDE_SKILL_DIR}/../../scripts/run_bring_in.py" "<whole path>" --into <number>' in body
    assert "Show its list word for word" in body and "wait for the answer" in body
    assert body.index("Run the starter with `--list`") < body.index("**The move.**")
    assert "none of these" in body.casefold()


def test_both_readmes_say_the_script_joins_when_the_project_already_has_a_folder():
    """His answer 2026-12-12: the README's by-hand join goes; the script does it."""
    plugin = (PLUGIN / "README.md").read_text(encoding="utf-8")
    assert "### The project already has a folder in work_repos" in plugin
    assert "Move-Item" not in plugin and "Copy-Item" not in plugin       # no by-hand join left
    assert "--into <number>" in plugin and "_notes_backup" in plugin and "put back" in plugin
    main = " ".join((REPO / "README.md").read_text(encoding="utf-8").split())
    assert "numbered list" in main and '"none of these"' in main
    assert '"The project already has a folder in work_repos"' in main    # the pointer to those steps


def test_the_project_rules_list_the_new_file():
    assert "- `bring_in.py`:" in (REPO / "CLAUDE.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("venv", ["Scripts/python.exe", "bin/python"])
def test_the_apps_own_python_is_found_on_windows_and_mac(tmp_path, venv):
    """Moved here from run_hook.py with the door (plugin 0.2.12): bring-in is the one starter left that needs it."""
    starter = load_starter()
    python = tmp_path / ".venv" / venv
    python.parent.mkdir(parents=True)
    python.write_text("", encoding="utf-8")
    assert starter.venv_python(tmp_path) == python
    python.unlink()
    assert starter.venv_python(tmp_path) is None


# ---------- milestone 25a: the numbered list and the join ----------
# His answer 2026-12-12: the script prints the work_repos folders as a numbered list, he picks a number, and the
# script joins the repo with that ticket folder: one folder, one card. "None of these" = the plain move above.

@pytest.fixture
def ticket(work_repos):
    """A made-up ticket folder in work_repos that holds only notes, with two names the repo has too."""
    folder = work_repos / "ABC-123"
    (folder / "handoffs").mkdir(parents=True)
    (folder / "handoffs" / "HANDOFF.md").write_text("# Handoff\n", encoding="utf-8")
    (folder / "requirements.md").write_text("# Requirements\n", encoding="utf-8")
    (folder / "CLAUDE.md").write_text("notes rules\n", encoding="utf-8")
    (folder / "dev").mkdir()
    (folder / "dev" / "notes_only.md").write_text("the ticket's\n", encoding="utf-8")
    return folder


REPO_FILES = [".git/HEAD", "dev/scratch.py", "report.py"]
TICKET_FILES = ["CLAUDE.md", "dev/notes_only.md", "handoffs/HANDOFF.md", "requirements.md"]


def with_repo_claude_md(repo):
    (repo / "CLAUDE.md").write_text("repo rules\n", encoding="utf-8")
    return repo


def test_the_list_numbers_the_project_folders_in_work_repos(work_repos):
    for name in ("b-ticket", "A-ticket", "_templates", ".claude", "PROD_SCRIPTS"):
        (work_repos / name).mkdir()
    (work_repos / "PROD_SCRIPTS" / ".work-assistant-completed").write_text("tag\n", encoding="utf-8")
    (work_repos / "loose_file.txt").write_text("not a folder\n", encoding="utf-8")

    assert bring_in.choices(work_repos) == [work_repos / "A-ticket", work_repos / "b-ticket"]
    assert bring_in.numbered_list(work_repos).splitlines()[1:3] == ["1. A-ticket", "2. b-ticket"]
    assert '"none of these"' in bring_in.numbered_list(work_repos)


def test_the_list_of_an_empty_work_repos_says_so(work_repos):
    assert "no project folders" in bring_in.numbered_list(work_repos)


def test_the_join_makes_one_folder_under_the_tickets_name(repo, ticket, work_repos, tmp_path):
    with_repo_claude_md(repo)

    joined = bring_in.join(repo, work_repos, 1)

    assert joined.folder == work_repos / "ABC-123"
    assert [p.name for p in work_repos.iterdir()] == ["ABC-123"]
    assert not repo.exists()
    assert files_in(joined.folder) == sorted(REPO_FILES + ["CLAUDE.md", "handoffs/HANDOFF.md", "requirements.md"])
    assert (joined.folder / "CLAUDE.md").read_text(encoding="utf-8") == "repo rules\n"   # the repo's stays


def test_the_join_keeps_the_whole_notes_folder_as_a_backup_outside_work_repos(repo, ticket, work_repos):
    with_repo_claude_md(repo)

    joined = bring_in.join(repo, work_repos, 1)

    assert joined.backup == work_repos.parent / "ABC-123_notes_backup"
    assert files_in(joined.backup) == TICKET_FILES
    assert (joined.backup / "CLAUDE.md").read_text(encoding="utf-8") == "notes rules\n"


def test_the_join_names_what_stayed_in_the_backup_only(repo, ticket, work_repos):
    """A name both have: the repo's stays, the notes' one stays in the backup. A folder both have counts whole."""
    with_repo_claude_md(repo)

    joined = bring_in.join(repo, work_repos, 1)

    assert joined.kept_in_backup == ["CLAUDE.md", "dev"]
    assert not (joined.folder / "dev" / "notes_only.md").exists()


def test_the_join_counts_a_name_both_have_whatever_its_capitals(repo, ticket, work_repos):
    (repo / "claude.md").write_text("repo rules\n", encoding="utf-8")

    joined = bring_in.join(repo, work_repos, 1)

    assert "CLAUDE.md" in joined.kept_in_backup
    assert sorted(p.name for p in joined.folder.iterdir() if p.name.casefold() == "claude.md") == ["claude.md"]


def test_the_joined_folder_has_one_card_that_reads_the_tickets_handoff(repo, ticket, work_repos):
    joined = bring_in.join(repo, work_repos, 1)

    assert project_note.card_file(joined.folder) == joined.folder / "handoffs" / "HANDOFF.md"


def join_stopped(repo, work_repos, number):
    with pytest.raises(bring_in.Stop) as stop:
        bring_in.join(repo, work_repos, number)
    return str(stop.value)


def everything_as_it_was(repo, ticket, work_repos):
    assert files_in(repo) == REPO_FILES
    assert files_in(ticket) == TICKET_FILES
    assert sorted(p.name for p in work_repos.iterdir()) == ["ABC-123"]
    assert not (work_repos.parent / "ABC-123_notes_backup").exists()


@pytest.mark.parametrize("number", [0, 2, -1])
def test_a_number_not_in_the_list_moves_nothing(number, repo, ticket, work_repos):
    message = join_stopped(repo, work_repos, number)

    assert f"No number {number}" in message and "Nothing was moved" in message
    everything_as_it_was(repo, ticket, work_repos)


def test_the_join_stops_for_the_same_reasons_as_the_move(repo, ticket, work_repos, tmp_path):
    assert "No folder" in join_stopped(tmp_path / "elsewhere" / "NOT_THERE", work_repos, 1)
    assert "already in" in join_stopped(ticket, work_repos, 1)
    everything_as_it_was(repo, ticket, work_repos)


def test_a_backup_already_there_moves_nothing(repo, ticket, work_repos):
    old = work_repos.parent / "ABC-123_notes_backup"
    old.mkdir()

    message = join_stopped(repo, work_repos, 1)

    assert str(old) in message and "Nothing was moved" in message
    old.rmdir()
    everything_as_it_was(repo, ticket, work_repos)


@pytest.mark.parametrize("below", ["", "handoffs"])
def test_a_session_standing_in_the_ticket_folder_moves_nothing(below, repo, ticket, work_repos, monkeypatch):
    monkeypatch.chdir(ticket / below)

    message = join_stopped(repo, work_repos, 1)

    assert "Open Claude in your work_repos folder and ask again" in message and "Nothing was moved" in message
    everything_as_it_was(repo, ticket, work_repos)


def failing_rename(monkeypatch, fail_at, error):
    """os.rename that works until its fail_at-th call (1 = the first), which raises error."""
    rename, calls = bring_in.os.rename, []

    def rename_or_fail(source, target):
        calls.append((source, target))
        if len(calls) == fail_at:
            raise error
        return rename(source, target)

    monkeypatch.setattr(bring_in.os, "rename", rename_or_fail)


def test_a_locked_file_in_the_ticket_folder_moves_nothing(repo, ticket, work_repos, monkeypatch):
    failing_rename(monkeypatch, 1, PermissionError(13, "Permission denied", str(ticket)))

    message = join_stopped(repo, work_repos, 1)

    assert "open in another program" in message and "Nothing was moved" in message
    everything_as_it_was(repo, ticket, work_repos)


def test_a_locked_file_in_the_repo_puts_the_ticket_folder_back(repo, ticket, work_repos, monkeypatch):
    failing_rename(monkeypatch, 2, PermissionError(13, "Permission denied", str(repo)))

    message = join_stopped(repo, work_repos, 1)

    assert "open in another program" in message and "Nothing was moved" in message
    everything_as_it_was(repo, ticket, work_repos)


def test_a_repo_on_another_drive_puts_the_ticket_folder_back(repo, ticket, work_repos, monkeypatch):
    failing_rename(monkeypatch, 2, OSError(errno.EXDEV, "Invalid cross-device link"))

    message = join_stopped(repo, work_repos, 1)

    assert "another drive" in message and "Nothing was moved" in message
    everything_as_it_was(repo, ticket, work_repos)


def test_a_copy_that_fails_halfway_puts_everything_back(repo, ticket, work_repos, monkeypatch):
    copy2, calls = bring_in.shutil.copy2, []

    def copy_or_fail(source, target, **kwargs):
        calls.append(source)
        if len(calls) == 2:
            raise PermissionError(13, "Permission denied", str(source))
        return copy2(source, target, **kwargs)

    monkeypatch.setattr(bring_in.shutil, "copy2", copy_or_fail)

    message = join_stopped(repo, work_repos, 1)

    assert "Nothing was moved" in message and "put back" in message
    assert len(calls) == 2
    everything_as_it_was(repo, ticket, work_repos)


def test_a_put_back_that_fails_says_where_each_folder_is_now(repo, ticket, work_repos, monkeypatch):
    def copy_fails(source, target, **kwargs):
        raise PermissionError(13, "Permission denied", str(source))

    monkeypatch.setattr(bring_in.shutil, "copy2", copy_fails)
    failing_rename(monkeypatch, 3, PermissionError(13, "Permission denied", "the joined folder"))

    message = join_stopped(repo, work_repos, 1)

    assert "could not be put back" in message
    assert str(work_repos / "ABC-123") in message and str(work_repos.parent / "ABC-123_notes_backup") in message
    assert "Nothing was moved" not in message


def test_the_command_lists_the_folders(work_repos, ticket, tmp_path, capsys):
    code = bring_in.main(["--list"], settings_path=settings_file(tmp_path, work_repos))

    assert code == 0
    assert "1. ABC-123" in capsys.readouterr().out


def test_the_command_joins_and_says_the_new_place_the_backup_and_what_stayed_there(repo, ticket, work_repos,
                                                                                   tmp_path, capsys):
    with_repo_claude_md(repo)

    code = bring_in.main([str(repo), "--into", "1"], settings_path=settings_file(tmp_path, work_repos))

    said = capsys.readouterr().out
    assert code == 0
    assert str(work_repos / "ABC-123") in said
    assert str(work_repos.parent / "ABC-123_notes_backup") in said and "Delete" in said
    assert "CLAUDE.md, dev" in said


def test_the_command_says_a_join_stop_in_plain_words_and_returns_1(repo, ticket, work_repos, tmp_path, capsys):
    assert bring_in.main([str(repo), "--into", "7"], settings_path=settings_file(tmp_path, work_repos)) == 1
    assert "No number 7" in capsys.readouterr().err
    everything_as_it_was(repo, ticket, work_repos)


@pytest.mark.parametrize("argv", [["--list", "/a"], [], ["/a", "--into"], ["/a", "--into", "two"]])
def test_the_command_refuses_a_shape_it_does_not_know(argv, tmp_path, work_repos):
    with pytest.raises(SystemExit) as stop:
        bring_in.main(argv, settings_path=settings_file(tmp_path, work_repos))
    assert stop.value.code == 2


@pytest.mark.parametrize("argv", [["--list"], ["/elsewhere/OLD REPORT", "--into", "2"]])
def test_the_starter_hands_the_list_and_the_join_to_the_apps_own_python(argv, tmp_path):
    code, runner, home = start(tmp_path, argv, runner=Runner(code=0))

    assert code == 0
    assert runner.commands == [[str(home / ".venv" / "bin" / "python"), str(home / "bring_in.py"), *argv]]


@pytest.mark.parametrize("argv", [["--list", "/a"], ["/a", "--into"], ["/a", "--into", "two"], ["/a", "/b", "/c"]])
def test_the_starter_refuses_a_shape_it_does_not_know(argv, tmp_path, capsys):
    code, runner, home = start(tmp_path, argv)

    assert code == 1 and runner.commands == []
    assert "one folder" in capsys.readouterr().err
